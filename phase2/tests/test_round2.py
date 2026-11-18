"""Second-review regressions: real mock HR effects, no Azure requests."""

import json
import unittest
from unittest.mock import patch
import httpx2 as httpx
from openai import OpenAI
import agent_cli as a
import test_conversation as conversation
from test_conversation import IT, EMAIL, call, answer


class RoundTwoTests(unittest.TestCase):
    setUp = conversation.ConversationTests.setUp
    count = conversation.ConversationTests.count

    def test_team_email(self):
        self.state["actor"] = "E1060"
        self.state["messages"][-1][
            "content"
        ] = "Email IT for an update on Reem’s account."
        args = {
            **EMAIL,
            "new_hire_id": "NH-2602",
            "recipient": "team",
            "to": "it.helpdesk@aldana-group.example",
        }
        self.create.side_effect = [call("propose_email", args), answer("")]
        before = self.count("outbox")
        result = a.run_agent("T", self.state)
        self.assertEqual(result["status"], "awaiting_approval")
        self.assertEqual(self.count("outbox"), before)
        result = a.resume(
            "T", self.state, "approve", result["pending"]["approvers"][0], {}
        )
        self.assertEqual(result["status"], "done")
        self.assertEqual(self.count("outbox"), before + 1)

    def test_hr_email_without_typed_address(self):
        self.state["messages"][-1]["content"] = "Email HR about Lina."
        self.create.return_value = call("propose_email", {**EMAIL, "recipient": "team"})
        self.assertEqual(a.run_agent("T", self.state)["status"], "awaiting_approval")

    def test_manager_email(self):
        hire = a.read_call(
            a.onboarding.get_new_hire, new_hire_id="NH-2607", actor="E1091"
        )
        self.state["messages"][-1]["content"] = "Email Lina’s manager."
        self.create.return_value = call(
            "propose_email",
            {**EMAIL, "recipient": "manager", "to": hire["manager_email"]},
        )
        self.assertEqual(a.run_agent("T", self.state)["status"], "awaiting_approval")

    def test_wrong_recipient_type_is_refused(self):
        for kind, address in [
            ("hire", EMAIL["to"]),
            ("manager", EMAIL["to"]),
            ("team", "outside@example.org"),
        ]:
            with self.subTest(kind=kind):
                error = a.email_recipient_error(
                    self.state, {**EMAIL, "recipient": kind, "to": address}
                )
                self.assertEqual(error["error"], "RECIPIENT_CLARIFICATION")

    def test_information_survives_approved_action(self):
        self.state["messages"][-1][
            "content"
        ] = "What blocks Lina’s onboarding? Request her laptop too."
        self.create.side_effect = [
            call("list_tasks", {"new_hire_id": "NH-2607"}),
            call("propose_it_request", IT),
            answer("Her remaining onboarding tasks still need attention."),
        ]
        a.run_agent("T", self.state)
        result = a.resume("T", self.state, "approve", "E1091", {})
        self.assertIn("Action completed", result["message"])
        self.assertIn("remaining onboarding tasks", result["message"])
        prompt = self.create.call_args.kwargs["messages"][-1]["content"]
        self.assertIn("Authoritative recorded outcomes", prompt)

    def test_before_start_slot_can_be_corrected_without_write(self):
        self.state["messages"][-1][
            "content"
        ] = "Request Lina’s laptop and book her medical test."
        medical = {
            "new_hire_id": "NH-2607",
            "service": "medical",
            "slot_id": "MED-20261018-0900",
        }
        self.create.side_effect = [
            call("propose_it_request", IT),
            call("propose_pro_appointment", medical, "early"),
            call(
                "propose_pro_appointment",
                {**medical, "slot_id": "MED-20261026-0900"},
                "fixed",
            ),
            answer(""),
        ]
        before = self.count("pro_appointments")
        a.run_agent("T", self.state)
        result = a.resume("T", self.state, "approve", "E1091", {})
        self.assertEqual(result["pending"]["args"]["slot_id"], "MED-20261026-0900")
        self.assertEqual(self.count("pro_appointments"), before)
        repair = next(
            json.loads(m["content"])
            for m in self.state["messages"]
            if m.get("tool_call_id") == "early"
        )
        self.assertTrue(repair["repairable"])
        self.assertTrue(
            all(s["slot_date"] >= "2026-10-26" for s in repair["available_slots"])
        )
        a.resume("T", self.state, "approve", "E1091", {})
        self.assertEqual(self.count("pro_appointments"), before + 1)

    def test_names_use_api_data_and_id_fallback(self):
        hire = {"manager_id": "E1091", "manager_name": "Updated Manager"}
        self.state["messages"].append(
            {
                "role": "tool",
                "content": json.dumps(
                    {
                        "matches": [
                            {"employee_id": "E1068", "full_name_en": "Directory Name"}
                        ]
                    }
                ),
            }
        )
        with patch(
            "pathlib.Path.open", side_effect=AssertionError("No seed-file reads")
        ):
            names = a.approver_names(["E1091", "E1068", "UNKNOWN"], hire, self.state)
        self.assertEqual(names, "Updated Manager or Directory Name or UNKNOWN")

    def test_model_client_uses_two_retries(self):
        self.create.return_value = answer("Hello")
        with patch.object(a, "OpenAI", return_value=self.client) as factory:
            a.run_agent("T", self.state)
        self.assertEqual(factory.call_args.kwargs["max_retries"], 2)

    def test_slot_repair_is_bounded_and_forbidden_is_not_retried(self):
        args = {
            "new_hire_id": "NH-2607",
            "service": "medical",
            "slot_id": "MED-20261018-0900",
        }
        failure = {"allowed": False, "reason": "Before start"}
        self.assertTrue(a.appointment_repair(self.state, args, failure)["repairable"])
        self.assertNotIn("repairable", a.appointment_repair(self.state, args, failure))
        forbidden = {"error": "ERR_FORBIDDEN"}
        with patch.object(a, "read_call") as read:
            self.assertEqual(
                a.appointment_repair(self.state, args, forbidden), forbidden
            )
            read.assert_not_called()


class ModelRetryTests(unittest.TestCase):
    def test_transient_model_request_retries_twice_then_succeeds(self):
        calls = []

        def handler(request):
            calls.append(json.loads(request.content))
            if len(calls) < 3:
                return httpx.Response(503, json={"error": {"message": "temporary"}})
            return httpx.Response(
                200,
                json={
                    "id": "fake",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "fake",
                    "choices": [
                        {
                            "index": 0,
                            "finish_reason": "stop",
                            "message": {"role": "assistant", "content": "Recovered."},
                        }
                    ],
                },
            )

        with OpenAI(
            api_key="example",
            base_url="https://example.invalid/v1",
            max_retries=2,
            http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        ) as client:
            with patch("openai._base_client.time.sleep"):
                result = client.chat.completions.create(
                    model="fake", messages=[{"role": "user", "content": "Hello"}]
                )
        self.assertEqual(result.choices[0].message.content, "Recovered.")
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0], calls[2])

    def test_transient_retries_are_bounded_and_bad_requests_are_not_retried(self):
        from openai import APIStatusError

        for status, expected in [(503, 3), (400, 1)]:
            with self.subTest(status=status):
                attempts = []

                def handler(request):
                    attempts.append(request)
                    return httpx.Response(status, json={"error": {"message": "failed"}})

                with OpenAI(
                    api_key="example",
                    base_url="https://example.invalid/v1",
                    max_retries=2,
                    http_client=httpx.Client(transport=httpx.MockTransport(handler)),
                ) as client:
                    with patch("openai._base_client.time.sleep"):
                        with self.assertRaises(APIStatusError):
                            client.chat.completions.create(
                                model="fake",
                                messages=[{"role": "user", "content": "Hello"}],
                            )
                self.assertEqual(len(attempts), expected)
