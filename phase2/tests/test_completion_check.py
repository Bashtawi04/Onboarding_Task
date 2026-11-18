"""Replay the recorded premature-final boundary using a fake model."""
import json
import unittest
from pathlib import Path
from contextlib import closing
import agent_cli as a
import test_conversation as conversation
from test_conversation import call, answer, EMAIL, IT
from peoplehub import core

LATER = {'new_hire_id':'NH-2607','service':'medical','slot_id':'MED-20261026-0900'}

class CompletionCheckTests(unittest.TestCase):
    setUp = conversation.ConversationTests.setUp
    count = conversation.ConversationTests.count

    def recorded_state(self):
        return json.loads((Path(__file__).parent / 'fixtures/unfinished_request.json').read_text(encoding='utf-8'))

    def test_recorded_early_final_continues_with_separate_approvals(self):
        state = self.recorded_state()
        email = {**EMAIL, 'recipient':'hire', 'to':'lina.khoury@aldana-group.example'}
        with closing(core.connect()) as c:
            c.execute("UPDATE new_hires SET work_email=? WHERE new_hire_id='NH-2607'", (email['to'],))
            c.commit()
        before = {t:self.count(t) for t in ['it_requests','pro_appointments','outbox']}
        self.create.side_effect = [answer('Medical and email still needed. If you want, I can continue.'),
            call('propose_pro_appointment', LATER, 'medical'),
            call('propose_email', email, 'email'), answer('')]
        r=a.run_agent('T',state)
        self.assertEqual(r['status'],'awaiting_approval')
        self.assertEqual(self.count('pro_appointments'),before['pro_appointments'])
        state=json.loads(a.state_path('T').read_text())
        self.assertTrue(state['completion_checked'])
        self.assertEqual(a.resume('T',state,'approve','E1091',{})['pending']['tool'],'send_email')
        self.assertEqual(self.count('outbox'),before['outbox'])
        self.assertEqual(a.resume('T',state,'approve','E1068',{})['status'],'done')
        self.assertEqual(self.count('it_requests'),before['it_requests'])
        self.assertEqual(self.count('pro_appointments'),before['pro_appointments']+1)
        self.assertEqual(self.count('outbox'),before['outbox']+1)

    def test_check_is_bounded_and_can_report_a_real_blocker(self):
        state=self.recorded_state()
        self.create.side_effect=[answer('Still needed.'),answer('Please specify the requested appointment date.')]
        result=a.run_agent('T',state)
        self.assertEqual(result['status'],'done')
        self.assertIn('specify',result['message'])
        self.assertEqual(self.create.call_count,2)
        self.assertFalse(a.needs_completion_check(state))

    def test_check_survives_model_failure_without_replaying_write(self):
        state=self.recorded_state()
        self.create.side_effect=[answer('Continue?'),RuntimeError('offline')]
        self.assertEqual(a.run_agent('T',state)['status'],'error')
        state=json.loads(a.state_path('T').read_text())
        self.assertTrue(state['continuation_due'])
        self.assertTrue(state['completion_checked'])
        self.create.side_effect=[call('propose_pro_appointment',LATER)]
        self.assertEqual(a.resume('T',state,'approve','E1091',{})['status'],'awaiting_approval')

    def test_check_does_not_bypass_resolved_action_guard(self):
        state=self.recorded_state()
        before=self.count('it_requests')
        self.create.side_effect=[answer('Continue?'),call('propose_it_request',IT),answer('Already resolved.')]
        self.assertEqual(a.run_agent('T',state)['status'],'done')
        self.assertEqual(self.count('it_requests'),before)
        self.assertIsNone(state['pending'])
        self.assertTrue(any('ALREADY_RESOLVED' in m.get('content','') for m in state['messages'] if m.get('role')=='tool'))

    def test_readonly_and_immediate_receipts_do_not_trigger_check(self):
        state=self.recorded_state()
        state['resolved']=[]
        self.assertFalse(a.needs_completion_check(state))
        state=self.recorded_state()
        state['messages']=state['messages'][:-4] # remove post-decision date/slot reads
        self.assertFalse(a.needs_completion_check(state))
