import unittest
from unittest.mock import patch
from inbox import create, delivery

ID = "00000000-0000-4000-8000-000000000001"


class InboxTools(unittest.TestCase):
    @patch("requests.request")
    def test_create(self, request):
        request.return_value.status_code = 201
        request.return_value.json.return_value = dict(identity_id=ID, email="test@example.org", expires_at="2026-01-01T00:00:00Z", secret="private")
        self.assertEqual(set(create("fixture")), {"identity_id", "email", "expires_at"})
        self.assertFalse(request.call_args.kwargs["allow_redirects"])
        self.assertEqual(request.call_args.kwargs["json"]["channels"], ["email"])

    @patch("requests.get")
    def test_receipt(self, get):
        for status, expected in [(408, "timeout"), (202, "approval_pending")]:
            get.return_value.status_code = status
            self.assertEqual(delivery("fixture", ID, 1700000000000), {"status": expected})
        get.return_value.status_code = 200
        get.return_value.json.return_value = dict(channel="email", code="private", received_at="2026-01-01T00:00:00Z")
        self.assertEqual(set(delivery("fixture", ID, 1700000000000)), {"status", "received_at"})
        get.return_value.status_code = 429
        with self.assertRaisesRegex(ValueError, "429"):
            delivery("fixture", ID, 1700000000000)

    @patch("requests.request")
    def test_owner_approval(self, request):
        request.return_value.status_code = 201
        response = dict(identity_id=ID, email="test@example.org", expires_at="2026-01-01T00:00:00Z")
        request.return_value.json.return_value = response
        with self.assertRaises(ValueError):
            create("fixture", require_approval=True)
        response["require_approval"] = True
        self.assertEqual(create("fixture", require_approval=True)["identity_id"], ID)
        self.assertTrue(request.call_args.kwargs["json"]["require_approval"])

    @patch("requests.get")
    def test_classify_without_content(self, get):
        get.return_value.status_code = 200
        for kind in ["otp", "magic_link", "raw"]:
            get.return_value.json.return_value = dict(channel="email", type=kind, url="private", code="private", received_at="2026-01-01T00:00:00Z")
            result = delivery("fixture", ID, 1700000000000)
            self.assertEqual(result["message_type"], kind)
            self.assertNotIn("private", str(result))
