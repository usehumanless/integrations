import unittest
from unittest.mock import patch

from __init__ import sign_in_options

ID = "00000000-0000-4000-8000-000000000001"
SITE = "https://portal.example.org"


class SignIn(unittest.TestCase):
    @patch("requests.get")
    def test_site_boundary(self, get):
        get.return_value.status_code = 200
        get.return_value.json.side_effect = [
            {"sessions": [{"origin": SITE, "extra": "private"}]},
            {"logins": [{"origin": SITE + ".other.org", "username": "private"}]},
        ]
        result = sign_in_options("fixture", ID, SITE + ":443/")
        self.assertEqual(result, {"has_session": True, "has_login": False})
        for call, kind in zip(get.call_args_list, ["sessions", "logins"]):
            self.assertEqual(call.args[0], f"https://api.usehumanless.com/v1/identities/{ID}/{kind}")
            self.assertFalse(call.kwargs["allow_redirects"])

    @patch("requests.get")
    def test_reject_bad_input(self, get):
        for origin in ["http://portal.example.org", SITE + "/path", SITE + "?x", "https://user@portal.example.org"]:
            with self.assertRaises(ValueError):
                sign_in_options("fixture", ID, origin)
        with self.assertRaises(ValueError):
            sign_in_options("fixture", "../", SITE)
        get.assert_not_called()

    @patch("requests.get")
    def test_fail_closed(self, get):
        get.return_value.status_code = 403
        with self.assertRaisesRegex(ValueError, "403"):
            sign_in_options("fixture", ID, SITE)
        get.return_value.status_code = 200
        get.return_value.json.return_value = {"sessions": [{}]}
        with self.assertRaisesRegex(ValueError, "metadata"):
            sign_in_options("fixture", ID, SITE)
