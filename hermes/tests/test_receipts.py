import unittest
from unittest.mock import patch, Mock
from __init__ import delivery, register

ID = "00000000-0000-4000-8000-000000000001"
SINCE = 1700000000000


class Receipts(unittest.TestCase):
    def test_registration(self):
        ctx = Mock()
        register(ctx)
        self.assertEqual({c.kwargs["name"] for c in ctx.register_tool.call_args_list}, {"humanless_email_delivery", "humanless_sign_in_options"})

    @patch("requests.get")
    def test_wait(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = dict(channel="email", received_at="2025-01-01T00:00:00Z", code="sample", raw_snippet="private")
        self.assertEqual(delivery("fixture", ID, SINCE), {"status":"received","received_at":"2025-01-01T00:00:00+00:00"})
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        self.assertEqual(get.call_args.kwargs["params"]["since"], SINCE)
        for status, expected in [(408, "timeout"), (202, "approval_pending")]:
            get.return_value.status_code = status
            self.assertEqual(delivery("fixture", ID, SINCE), {"status":expected})
        for status in [302, 401, 429]:
            get.return_value.status_code = status
            with self.assertRaisesRegex(ValueError, str(status)):
                delivery("fixture", ID, SINCE)

    @patch("requests.get")
    def test_invalid(self, get):
        for args in [("fixture", "../", SINCE), ("fixture", ID, 12), ("", ID, SINCE)]:
            with self.assertRaises(ValueError):
                delivery(*args)
        get.assert_not_called()
