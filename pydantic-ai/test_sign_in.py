import os
import unittest
from unittest.mock import patch
from pydantic_ai.models.test import TestModel
from sign_in import build_agent, make_sign_in_check

ID = "00000000-0000-4000-8000-000000000001"
SITE = "https://portal.example.org"


class Options(unittest.TestCase):
    @patch.dict(os.environ, HUMANLESS_IDENTITY_ID=ID, PORTAL_ORIGIN=SITE)
    def test_agent_schema_has_no_model_supplied_target(self):
        model = TestModel(call_tools=[])
        agent = build_agent(model)
        agent.run_sync("go")
        tool = model.last_model_request_parameters.function_tools[0]
        self.assertEqual(tool.name, "check_sign_in")
        self.assertEqual(tool.parameters_json_schema["properties"], {})

    @patch("sign_in.Humanless")
    def test_only_exact_origin_and_no_secrets(self, sdk):
        client = sdk.return_value.__enter__.return_value
        client.list_sessions.return_value = [{"origin": SITE, "extra": "private"}]
        client.list_logins.return_value = [{"origin": SITE + ".other.org", "username": "private"}]
        result = make_sign_in_check(ID, SITE + ":443/")()
        self.assertEqual(result, {"status": "checked", "has_session": True, "has_login": False})
        client.list_sessions.assert_called_once_with(ID)
        client.list_logins.assert_called_once_with(ID)

    @patch("sign_in.Humanless")
    def test_errors_are_not_reported_as_empty_inventory(self, sdk):
        sdk.side_effect = ValueError("private")
        self.assertEqual(make_sign_in_check(ID, SITE)(), {"status": "unavailable"})

    def test_invalid_config(self):
        for origin in ["http://app.example.org", SITE + "/path", "https://user@example.org"]:
            with self.assertRaises(ValueError):
                make_sign_in_check(ID, origin)
