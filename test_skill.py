"""Local test for the Claude Alexa skill.

Sends simulated Alexa request JSON through the skill handlers
without needing a real Lambda or Alexa device.

The Claude API call is mocked so the test runs without an API key.
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lambda"))

from unittest.mock import patch, MagicMock
from lambda_function import sb


def build_request(request_type, intent_name=None, slots=None):
    req = {
        "version": "1.0",
        "session": {
            "new": intent_name is None,
            "sessionId": "amzn1.echo-api.session.test",
            "application": {"applicationId": "amzn1.ask.skill.test"},
            "attributes": {},
            "user": {"userId": "amzn1.ask.account.test"},
        },
        "context": {
            "System": {
                "application": {"applicationId": "amzn1.ask.skill.test"},
                "user": {"userId": "amzn1.ask.account.test"},
                "device": {
                    "deviceId": "amzn1.ask.device.test",
                    "supportedInterfaces": {},
                },
            }
        },
        "request": {"type": request_type, "requestId": "amzn1.echo-api.request.test"},
    }
    if intent_name:
        req["request"]["intent"] = {"name": intent_name, "confirmationStatus": "NONE"}
        if slots:
            req["request"]["intent"]["slots"] = {
                k: {"name": k, "value": v, "confirmationStatus": "NONE"}
                for k, v in slots.items()
            }
    return req


def invoke(request_json):
    handler = sb.lambda_handler()
    return handler(request_json, None)


def mock_claude_response(text="Das ist eine Testantwort von Claude."):
    block = MagicMock()
    block.type = "text"
    block.text = text
    response = MagicMock()
    response.stop_reason = "end_turn"
    response.content = [block]
    return response


def main():
    print("=== Test 1: LaunchRequest ===")
    resp = invoke(build_request("LaunchRequest"))
    output = resp["response"]["outputSpeech"]["ssml"]
    print(f"Antwort: {output}")
    assert "Claude" in output or "Hallo" in output
    print("OK\n")

    print("=== Test 2: FrageIntent (mit Mock) ===")
    with patch("lambda_function.get_claude_client") as mock_client:
        mock_api = MagicMock()
        mock_api.beta.messages.create.return_value = mock_claude_response()
        mock_client.return_value = mock_api

        req = build_request("IntentRequest", "FrageIntent", {"frage": "Was ist Python?"})
        req["session"]["new"] = False
        req["session"]["attributes"] = {"history": []}
        resp = invoke(req)
        output = resp["response"]["outputSpeech"]["ssml"]
        print(f"Antwort: {output}")
        assert "Testantwort" in output
        print("OK\n")

    print("=== Test 3: Multi-Turn (mit Mock) ===")
    with patch("lambda_function.get_claude_client") as mock_client:
        mock_api = MagicMock()
        mock_api.beta.messages.create.return_value = mock_claude_response(
            "Berlin ist die Hauptstadt."
        )
        mock_client.return_value = mock_api

        history = [
            {"role": "user", "content": "Was ist Python?"},
            {"role": "assistant", "content": "Eine Programmiersprache."},
        ]
        req = build_request(
            "IntentRequest", "FrageIntent", {"frage": "Und was ist die Hauptstadt von Deutschland?"}
        )
        req["session"]["new"] = False
        req["session"]["attributes"] = {"history": history}
        resp = invoke(req)
        output = resp["response"]["outputSpeech"]["ssml"]
        print(f"Antwort: {output}")
        assert "Berlin" in output

        call_args = mock_api.beta.messages.create.call_args
        sent_messages = call_args.kwargs.get("messages", call_args[1].get("messages", []))
        print(f"Gesendete Nachrichten: {len(sent_messages)} (inkl. History)")
        assert len(sent_messages) == 3  # 2 history + 1 new
        print("OK\n")

    print("=== Test 4: HelpIntent ===")
    req = build_request("IntentRequest", "AMAZON.HelpIntent")
    resp = invoke(req)
    output = resp["response"]["outputSpeech"]["ssml"]
    print(f"Antwort: {output}")
    print("OK\n")

    print("=== Test 5: StopIntent ===")
    req = build_request("IntentRequest", "AMAZON.StopIntent")
    resp = invoke(req)
    output = resp["response"]["outputSpeech"]["ssml"]
    print(f"Antwort: {output}")
    assert "Tschüss" in output
    print("OK\n")

    print("Alle Tests bestanden!")


if __name__ == "__main__":
    main()
