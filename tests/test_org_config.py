import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "package" / "bin"))

from ta_anthropic_claude_enterprise.api.client import AnthropicClient  # noqa: E402
from ta_anthropic_claude_enterprise.snapshot import (  # noqa: E402
    REFRESH_SECONDS,
    ChangeFilter,
    record_key,
)
from ta_anthropic_claude_enterprise.events import (  # noqa: E402
    build_org_settings_record,
    build_role_record,
)


class FakeClient(AnthropicClient):
    """Serves canned pages through the real pagination loops."""

    def __init__(self, pages):
        super().__init__(compliance_api_key="k", analytics_api_key="k")
        self.pages = list(pages)
        self.queries = []

    def _fetch(self, path, params):
        self.queries.append(dict(params or {}))
        return self.pages.pop(0)

    def compliance_get(self, path, params=None, anthropic_version=None):
        return self._fetch(path, params)

    def admin_get(self, path, params=None):
        return self._fetch(path, params)


class TestPagination(unittest.TestCase):
    def test_compliance_follows_next_page_token(self):
        c = FakeClient(
            [
                {"data": [{"id": "a"}], "has_more": True, "next_page": "tok"},
                {"data": [{"id": "b"}], "has_more": False, "next_page": None},
            ]
        )
        got = list(c.paginate_compliance("/x"))
        self.assertEqual([r["id"] for r in got], ["a", "b"])
        self.assertEqual(c.queries[1]["page"], "tok")
        self.assertNotIn("after_id", c.queries[1])

    def test_compliance_still_follows_last_id_cursor(self):
        c = FakeClient(
            [
                {"data": [{"id": "a"}], "has_more": True, "last_id": "a"},
                {"data": [{"id": "b"}], "has_more": False},
            ]
        )
        list(c.paginate_compliance("/x"))
        self.assertEqual(c.queries[1]["after_id"], "a")

    def test_admin_follows_last_id_cursor(self):
        c = FakeClient(
            [
                {"data": [{"id": "k1"}], "has_more": True, "last_id": "k1"},
                {"data": [{"id": "k2"}], "has_more": False, "last_id": "k2"},
            ]
        )
        got = list(c.paginate_admin("/v1/organizations/api_keys"))
        self.assertEqual([r["id"] for r in got], ["k1", "k2"])
        self.assertEqual(c.queries[1]["after_id"], "k1")


class TestSnapshotRecords(unittest.TestCase):
    def test_role_record_embeds_permissions(self):
        r = build_role_record(
            {"id": "rbac_role_1", "name": "Admin"},
            [{"action": "claude_code", "resource_type": "organization"}],
            "org-1",
        )
        self.assertEqual(r["record_type"], "role")
        self.assertEqual(r["organization_uuid"], "org-1")
        self.assertEqual(r["permission_count"], 1)
        self.assertEqual(r["permissions"][0]["action"], "claude_code")

    def test_org_settings_map_and_key_count(self):
        r = build_org_settings_record(
            {
                "type": "effective_organization_settings",
                "settings": [
                    {"name": "sso_enabled", "type": "boolean", "value": True},
                    {"name": "ip_allowlist_ip_ranges", "type": "string_list", "value": ["10.0.0.0/8"]},
                ],
                "api_keys": [{"id": "k"}],
            },
            "org-1",
        )
        self.assertTrue(r["settings_map"]["sso_enabled"])
        self.assertEqual(r["settings_map"]["ip_allowlist_ip_ranges"], ["10.0.0.0/8"])
        self.assertEqual(r["api_key_count"], 1)
        self.assertEqual(r["organization_id"], "org-1")
        self.assertEqual(len(r["settings"]), 2)


class TestChangeFilter(unittest.TestCase):
    ORG = {"record_type": "organization", "uuid": "o1", "name": "Acme"}

    def test_unchanged_record_not_re_emitted_until_refresh(self):
        first = ChangeFilter({}, now=1000)
        self.assertTrue(first.should_emit("st", self.ORG))
        state = first.state()

        second = ChangeFilter(state, now=2000)
        self.assertFalse(second.should_emit("st", self.ORG))

        changed = dict(self.ORG, name="Acme2")
        self.assertTrue(ChangeFilter(state, now=2000).should_emit("st", changed))

        due = ChangeFilter(state, now=1000 + REFRESH_SECONDS)
        self.assertTrue(due.should_emit("st", self.ORG))

    def test_failed_resource_keeps_previous_hashes(self):
        first = ChangeFilter({}, now=1000)
        first.should_emit("a", {"id": "1"})
        first.should_emit("b", {"id": "2"})
        state = first.state()

        run = ChangeFilter(state, now=2000)
        run.should_emit("a", {"id": "1"})  # b failed and was not read
        carried = run.state(carry_sourcetypes=("b",))["hashes"]
        self.assertIn("b|2", carried)
        self.assertFalse(ChangeFilter({"hashes": carried, "last_full_emit_epoch": 1000}, now=3000).should_emit("b", {"id": "2"}))
        self.assertNotIn("b|2", run.state()["hashes"])

    def test_record_key_variants(self):
        self.assertEqual(record_key("w", {"workspace_id": "w1", "user_id": "u1"}), "w|w1:u1")
        self.assertEqual(record_key("r", {"id": "x"}), "r|x")


if __name__ == "__main__":
    unittest.main()
