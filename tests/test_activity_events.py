import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "package" / "bin"))

from ta_anthropic_claude_enterprise.events import (  # noqa: E402
    normalize_activity,
    select_new_activities,
)


class TestActivityEvents(unittest.TestCase):
    def test_raw_fields_preserved(self):
        a = {
            "id": "a1",
            "created_at": "2026-11-30T10:00:00Z",
            "type": "claude_file_uploaded",
            "claude_file_id": "file_1",
            "invitee_email": "x@example.com",
            "actor": {"type": "admin_api_key_actor", "admin_api_key_id": "k1"},
        }
        n = normalize_activity(a)
        self.assertEqual(n["claude_file_id"], "file_1")
        self.assertEqual(n["file_id"], "file_1")
        self.assertEqual(n["invitee_email"], "x@example.com")
        self.assertEqual(n["actor_admin_api_key_id"], "k1")
        self.assertEqual(n["event_type"], "claude_file_uploaded")

    def test_select_new_sorts_oldest_first_and_dedupes(self):
        feed = [  # API order: newest first
            {"id": "c", "created_at": "2026-11-30T10:02:00Z"},
            {"id": "b", "created_at": "2026-11-30T10:01:00Z"},
            {"id": "a", "created_at": "2026-11-30T10:00:00Z"},
        ]
        out = select_new_activities(feed, {"a": "2026-11-30T10:00:00Z"})
        self.assertEqual([x["id"] for x in out], ["b", "c"])


if __name__ == "__main__":
    unittest.main()


class TestExportParity(unittest.TestCase):
    def test_export_event_and_flags(self):
        n = normalize_activity(
            {"id": "a", "created_at": "2026-12-02T21:58:40Z", "type": "claude_chat_created",
             "actor": {"type": "user_actor", "email_address": "u@example.com"}}
        )
        self.assertEqual(n["export_event"], "conversation_created")
        self.assertFalse(n["is_authentication_event"])  # was wrongly True
        self.assertFalse(n["is_read_event"])

    def test_read_and_auth(self):
        v = normalize_activity({"id": "b", "type": "claude_file_viewed", "actor": {}})
        self.assertTrue(v["is_read_event"])
        s = normalize_activity({"id": "c", "type": "sso_login_succeeded", "actor": {}})
        self.assertTrue(s["is_authentication_event"])
        self.assertEqual(s["export_event"], "user_signed_in_sso")


class TestEventInfo(unittest.TestCase):
    def test_event_info_and_entity_info(self):
        n = normalize_activity(
            {"id": "a", "type": "role_assignment_granted", "actor": {},
             "organization_id": "o", "role": "chat_project:owner",
             "resource_id": "r1", "resource_type": "chat_project"}
        )
        self.assertEqual(
            n["event_info"],
            {"role": "chat_project:owner", "resource_id": "r1",
             "resource_type": "chat_project"},
        )
        self.assertNotIn("entity_info", n)

    def test_entity_from_chat_id(self):
        n = normalize_activity(
            {"id": "b", "type": "claude_chat_created", "actor": {},
             "claude_chat_id": "claude_chat_1"}
        )
        self.assertEqual(n["entity_info"], {"type": "chat_conversation", "id": "claude_chat_1"})
        self.assertNotIn("event_info", n)  # entity ID is not repeated in event_info


class TestReadFilter(unittest.TestCase):
    def test_snapshot_view_is_not_noise(self):
        n = normalize_activity({"id": "s", "type": "claude_chat_snapshot_viewed", "actor": {}})
        self.assertFalse(n["is_read_event"])

    def test_sso_initiated_maps_to_magic_link(self):
        n = normalize_activity({"id": "m", "type": "sso_login_initiated", "actor": {}})
        self.assertEqual(n["export_event"], "user_requested_magic_link")
