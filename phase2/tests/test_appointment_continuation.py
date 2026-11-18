"""Regression tests for the premature final replies seen in the live R2-01 traces."""
import json
import os
import unittest
from contextlib import closing
from unittest.mock import patch

import agent_cli as a
import test_conversation as conversation
from test_conversation import IT, EMAIL, call, answer
from peoplehub import core

EARLY = {"new_hire_id": "NH-2607", "service": "medical", "slot_id": "MED-20261018-0900"}
LATER = {**EARLY, "slot_id": "MED-20261026-0900"}


class AppointmentContinuationTests(unittest.TestCase):
    setUp = conversation.ConversationTests.setUp
    count = conversation.ConversationTests.count

    def test_early_final_replies_cannot_complete_an_unresolved_repair(self):
        # The two observed outcomes: offer to continue, or skip to the email.
        for reply in [answer("If you want, I can prepare the medical test."),
                      call("propose_email", EMAIL, "skipped-medical")]:
            with self.subTest(reply=reply):
                self.state.pop("required_appointment_repair", None)
                self.state["appointment_repairs"] = []
                self.create.side_effect = [call("propose_pro_appointment", EARLY), reply]
                before = self.count("pro_appointments"), self.count("outbox")
                result = a.run_agent("T", self.state)
                self.assertEqual(result["status"], "error")
                self.assertIn("unresolved", result["message"])
                self.assertEqual((self.count("pro_appointments"), self.count("outbox")), before)
                self.assertEqual(self.create.call_args.kwargs["tool_choice"]["function"]["name"],
                                 "propose_pro_appointment")

    def test_combined_request_corrects_slot_then_continues_to_email(self):
        email = {**EMAIL, "recipient": "hire", "to": "lina.khoury@aldana-group.example"}
        with closing(core.connect()) as c:
            c.execute("UPDATE new_hires SET work_email=? WHERE new_hire_id='NH-2607'", (email["to"],))
            c.commit()
        self.state["messages"][-1]["content"] = "Request Lina's laptop, book her medical test, and send her a welcome email."
        before = {t: self.count(t) for t in ['it_requests', 'pro_appointments', 'outbox']}
        self.create.side_effect = [call("propose_it_request", IT),
                                  call("propose_pro_appointment", EARLY, "bad"),
                                  call("propose_pro_appointment", LATER, "fixed"),
                                  call("propose_email", email, "email"), answer("")]
        a.run_agent("T", self.state)
        result = a.resume("T", self.state, "approve", "E1091", {})
        self.assertEqual(result["pending"]["args"], LATER)
        self.assertEqual(self.count('pro_appointments'), before['pro_appointments'])
        request = self.create.call_args.kwargs
        properties = request['tools'][0]['function']['parameters']['properties']
        self.assertEqual(properties['new_hire_id']['enum'], ['NH-2607'])
        self.assertNotIn(EARLY['slot_id'], properties['slot_id']['enum'])
        self.state = json.loads(a.state_path("T").read_text())
        result = a.resume("T", self.state, "approve", "E1091", {})
        self.assertEqual(result['pending']['tool'], 'send_email')
        self.assertNotIn('tool_choice', self.create.call_args.kwargs)
        self.assertEqual(self.count('outbox'), before['outbox'])
        a.resume("T", self.state, "approve", "E1068", {})
        for table, count in before.items():
            self.assertEqual(self.count(table), count + 1)

    def test_correction_cannot_switch_hire_or_service(self):
        for change in [{'new_hire_id': 'NH-2605'}, {'service': 'qid'}, {'slot_id': EARLY['slot_id']}]:
            with self.subTest(change=change):
                self.state['appointment_repairs'] = []
                self.state.pop('required_appointment_repair', None)
                self.create.side_effect = [call('propose_pro_appointment', EARLY),
                                          call('propose_pro_appointment', {**LATER, **change}, 'wrong')]
                before = self.count('pro_appointments')
                self.assertEqual(a.run_agent('T', self.state)['status'], 'error')
                self.assertEqual(self.count('pro_appointments'), before)

    def test_model_failure_retains_required_correction_across_process_state(self):
        self.create.side_effect = [call('propose_pro_appointment', EARLY), RuntimeError('offline')]
        self.assertEqual(a.run_agent('T', self.state)['status'], 'error')
        state = json.loads(a.state_path('T').read_text())
        self.assertTrue(state['continuation_due'])
        self.assertIn('required_appointment_repair', state)
        self.create.side_effect = [call('propose_pro_appointment', LATER, 'recovered')]
        self.assertEqual(a.resume('T', state, 'approve', 'E1091', {})['status'], 'awaiting_approval')

    def test_no_later_slots_does_not_force_an_impossible_proposal(self):
        with closing(core.connect()) as c:
            c.execute("UPDATE pro_slots SET status='booked' WHERE slot_date >= '2026-10-26'")
            c.commit()
        failure = {'allowed': False, 'reason': 'Before start date'}
        result = a.appointment_repair(self.state, EARLY, failure)
        self.assertNotIn('repairable', result)
        self.assertNotIn('required_appointment_repair', self.state)
