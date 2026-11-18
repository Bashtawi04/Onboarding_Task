"""Regression for the Azure response observed on 18 November 2026."""
import json
from contextlib import closing
from types import SimpleNamespace
from unittest import TestCase

from openai.types.chat import ChatCompletionMessage

import agent_cli as a
import request_plan
from peoplehub import core
import test_conversation as conversation
from test_conversation import answer
import test_request_plan as plan_tests


class EvidenceTextTests(TestCase):
    def test_only_outer_quote_formatting_is_normalized(self):
        request = "I need his IT account and his laptop sorted."
        for evidence in [
            '"I need his IT account"', "'I need his IT account'",
            '\u201cI need his IT account\u201d', '\u2018I need his IT account\u2019',
            '\u00abI need his IT account\u00bb', '  " I need his IT account "  ',
            'I need his IT account',
        ]:
            with self.subTest(evidence=evidence):
                self.assertEqual(request_plan.match_evidence(evidence, request),
                                 "I need his IT account")

    def test_invented_paraphrased_empty_and_mismatched_quotes_are_rejected(self):
        request = "I need his IT account and his laptop sorted."
        for evidence in [
            '', '  ', '""', '"  "', '"I need his account"',
            '"I need HIS IT account"', '"equipment"',
            '"I need his IT account', 'I need his IT account"',
            '\u201cI need his IT account"', '"I need his IT account" extra',
        ]:
            with self.subTest(evidence=evidence), self.assertRaises(ValueError):
                request_plan.match_evidence(evidence, request)

    def test_literal_quotation_and_apostrophes_are_preserved(self):
        for evidence, request in [
            ('"laptop"', 'Request the "laptop" item.'),
            ("Lina's laptop", "Request Lina's laptop."),
            ('\u201c\u062d\u0627\u0633\u0648\u0628 \u0645\u062d\u0645\u0648\u0644\u201d', '\u0623\u0631\u064a\u062f \u201c\u062d\u0627\u0633\u0648\u0628 \u0645\u062d\u0645\u0648\u0644\u201d'),
        ]:
            with self.subTest(evidence=evidence):
                self.assertEqual(request_plan.match_evidence(evidence, request), evidence)


class QuotedEvidenceFlowTests(TestCase):
    setUp = conversation.ConversationTests.setUp
    count = conversation.ConversationTests.count
    refused_state = plan_tests.RequestPlanTests.refused_state
    setup_review = plan_tests.RequestPlanTests.setup_review

    def model_reply(self, laptop_evidence='"and his laptop sorted"'):
        # Reconstruct the SDK message, including JSON escaping, from the screenshot.
        message = ChatCompletionMessage.model_validate({
            "role": "assistant", "content": None,
            "tool_calls": [{"id": "recorded_intent", "type": "function", "function": {
                "name": "list_requested_it_items", "arguments": json.dumps({
                    "items": [
                        {"kind": "account", "evidence": '"I need his IT account"'},
                        {"kind": "laptop", "evidence": laptop_evidence},
                    ], "needs_clarification": False,
                }),
            }}],
        })
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    def test_observed_response_requires_approval_and_writes_only_laptop_once(self):
        self.setup_review()
        before = self.count("it_requests")
        self.create.side_effect = [self.model_reply(), answer("")]
        result = a.run_agent("Q", self.state)
        self.assertEqual(result["status"], "awaiting_approval")
        self.assertEqual(result["pending"]["args"]["kind"], "laptop")
        self.assertEqual(self.count("it_requests"), before)
        self.state = json.loads(a.state_path("Q").read_text())
        self.assertEqual(self.state["it_request_plans"][0]["items"][1]["evidence"],
                         "and his laptop sorted")
        result = a.resume("Q", self.state, "approve", "E1007", {})
        self.assertEqual(result["status"], "done")
        self.assertIn("contract", result["message"].lower())
        self.assertEqual(self.count("it_requests"), before + 1)
        a.resume("Q", self.state, "approve", "E1007", {})
        self.assertEqual(self.count("it_requests"), before + 1)
        with closing(core.connect()) as connection:
            self.assertEqual(connection.execute(
                "SELECT count(*) FROM it_requests WHERE new_hire_id=? AND kind=?",
                ("NH-2609", "account"),
            ).fetchone()[0], 0)

    def test_invalid_inner_text_still_stops_and_preserves_diagnostic(self):
        self.setup_review()
        before = self.count("it_requests")
        self.create.side_effect = [self.model_reply('"request extra equipment"')]
        self.assertEqual(a.run_agent("Q", self.state)["status"], "error")
        saved = json.loads(a.state_path("Q").read_text())
        self.assertFalse(saved.get("queued_it_requests"))
        self.assertIsNone(saved["pending"])
        self.assertIn("actual request", saved["it_intent_error"]["reason"])
        self.assertIn("extra equipment", saved["it_intent_error"]["tool_calls"][0]["arguments"])
        self.assertEqual(self.count("it_requests"), before)
