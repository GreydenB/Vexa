"""Exercises the desktop loop without a Windows machine or paid API calls."""

import json
import threading
import unittest
from types import SimpleNamespace

from desktop_agent import DesktopAgent


def tool_call(name, arguments, number):
    return SimpleNamespace(type="function_call", name=name,
                           arguments=json.dumps(arguments), call_id=f"call-{number}")


def response(number, *calls, text=""):
    return SimpleNamespace(id=f"response-{number}", output=list(calls), output_text=text)


class Responses:
    def __init__(self, outcomes):
        self.outcomes = iter(outcomes)
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return next(self.outcomes)


class Controls:
    def __init__(self):
        self.actions = []

    def observe_window(self):
        self.actions.append("observe")
        return "Calculator | 1:1 | Button | One"

    def click_control(self, control_id):
        self.actions.append(("click", control_id))
        return "Activated One. Observe again to verify."

    def inspect_screen(self):
        self.actions.append("screen")
        return "Screen left=0, top=0", "data:image/png;base64,dGVzdA=="

    def read_text(self, control_id):
        self.actions.append(("read", control_id))
        return "Text in Document: a poem"


class DesktopAgentTest(unittest.TestCase):
    def test_observe_act_verify_uses_text_and_previous_response_id(self):
        responses = Responses([
            response(1, tool_call("observe_window", {}, 1)),
            response(2, tool_call("click_control", {"control_id": "1:1"}, 2)),
            response(3, tool_call("observe_window", {}, 3)),
            response(4, text="The calculator shows one."),
        ])
        controls = Controls()
        answer = DesktopAgent(SimpleNamespace(responses=responses), controls).run(
            [{"role": "user", "content": "Press one"}]
        )
        self.assertEqual(answer, "The calculator shows one.")
        self.assertEqual(controls.actions, ["observe", ("click", "1:1"), "observe"])
        self.assertEqual(responses.requests[1]["previous_response_id"], "response-1")
        self.assertEqual(responses.requests[1]["input"][0]["call_id"], "call-1")
        self.assertIn("Calculator", responses.requests[1]["input"][0]["output"])
        self.assertTrue(all(r["parallel_tool_calls"] is False for r in responses.requests))

    def test_screenshot_is_only_sent_when_requested(self):
        responses = Responses([
            response(1, tool_call("inspect_screen", {}, 1)),
            response(2, text="I see a window."),
        ])
        answer = DesktopAgent(SimpleNamespace(responses=responses), Controls()).run(
            [{"role": "user", "content": "What is visible?"}]
        )
        self.assertEqual(answer, "I see a window.")
        second = responses.requests[1]["input"]
        self.assertEqual(second[0]["type"], "function_call_output")
        self.assertEqual(second[1]["content"][1]["type"], "input_image")
        self.assertTrue(second[1]["content"][1]["image_url"].startswith("data:image/"))

    def test_read_text_is_returned_as_text_without_a_screenshot(self):
        responses = Responses([
            response(1, tool_call("read_text", {"control_id": "1:1"}, 1)),
            response(2, text="The poem says a poem."),
        ])
        controls = Controls()
        DesktopAgent(SimpleNamespace(responses=responses), controls).run(
            [{"role": "user", "content": "Read my poem"}]
        )
        self.assertEqual(controls.actions, [("read", "1:1")])
        self.assertIn("a poem", responses.requests[1]["input"][0]["output"])
        self.assertEqual(len(responses.requests[1]["input"]), 1)

    def test_cancel_stops_before_any_api_call(self):
        responses = Responses([])
        cancel = threading.Event()
        cancel.set()
        answer = DesktopAgent(SimpleNamespace(responses=responses), Controls()).run([], cancel)
        self.assertEqual(answer, "Task stopped.")
        self.assertEqual(responses.requests, [])

    def test_step_limit_prevents_unbounded_spending(self):
        responses = Responses([response(1, tool_call("observe_window", {}, 1))])
        answer = DesktopAgent(SimpleNamespace(responses=responses), Controls(), max_steps=1).run(
            [{"role": "user", "content": "inspect"}]
        )
        self.assertIn("stopped after 1 steps", answer)
        self.assertEqual(len(responses.requests), 1)

    def test_manual_action_stops_instead_of_retrying(self):
        responses = Responses([response(1, tool_call("click_control", {"control_id": "1:1"}, 1))])
        controls = Controls()
        controls.click_control = lambda control_id: "Manual action required: please click Send yourself."
        answer = DesktopAgent(SimpleNamespace(responses=responses), controls).run(
            [{"role": "user", "content": "Send the message"}]
        )
        self.assertIn("Manual action required", answer)
        self.assertEqual(len(responses.requests), 1)


if __name__ == "__main__":
    unittest.main()
