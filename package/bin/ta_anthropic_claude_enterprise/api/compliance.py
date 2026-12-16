"""Compliance API resource helpers."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ta_anthropic_claude_enterprise.api.client import AnthropicClient


ORG_DATA_PAGE_SIZE = 500


class ComplianceAPI:
    """Wrapper for Anthropic Compliance API endpoints."""

    def __init__(self, client: AnthropicClient):
        self._client = client

    def list_activities(
        self,
        after_id: str | None = None,
        before_id: str | None = None,
        created_at_gte: str | None = None,
        created_at_lt: str | None = None,
        activity_types: list[str] | None = None,
        exclude_activity_types: list[str] | None = None,
        max_items: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        params: dict[str, Any] = {"limit": 100}
        if activity_types:
            params["activity_types[]"] = activity_types
        if exclude_activity_types:
            params["exclude_activity_types[]"] = exclude_activity_types
        if after_id:
            params["after_id"] = after_id
        if before_id:
            params["before_id"] = before_id
        if created_at_gte:
            params["created_at.gte"] = created_at_gte
        if created_at_lt:
            params["created_at.lt"] = created_at_lt
        return self._client.paginate_compliance(
            "/v1/compliance/activities",
            params=params,
            max_items=max_items,
        )

    def list_users(self) -> Iterator[dict[str, Any]]:
        return self._client.paginate_compliance("/v1/compliance/users")

    def list_organizations(self) -> Iterator[dict[str, Any]]:
        return self._client.paginate_compliance("/v1/compliance/organizations")

    def list_roles(self, org_uuid: str) -> Iterator[dict[str, Any]]:
        return self._client.paginate_compliance(
            f"/v1/compliance/organizations/{org_uuid}/roles",
            params={"limit": ORG_DATA_PAGE_SIZE},
            versioned=True,
        )

    def list_role_permissions(
        self, org_uuid: str, role_id: str
    ) -> Iterator[dict[str, Any]]:
        return self._client.paginate_compliance(
            f"/v1/compliance/organizations/{org_uuid}/roles/{role_id}/permissions",
            params={"limit": ORG_DATA_PAGE_SIZE},
            versioned=True,
        )

    def get_org_settings(self, org_uuid: str) -> dict[str, Any]:
        """Effective settings for a linked child organization (not paginated)."""
        return self._client.compliance_get_versioned(
            f"/v1/compliance/organizations/{org_uuid}/settings"
        )

    def list_groups(self) -> Iterator[dict[str, Any]]:
        return self._client.paginate_compliance("/v1/compliance/groups")

    def get_chat(self, chat_id: str) -> dict[str, Any]:
        return self._client.compliance_get(f"/v1/compliance/chats/{chat_id}")

    def list_chats_for_user(
        self, user_id: str, limit: int = 100
    ) -> list[dict[str, Any]]:
        params = {"user_id": user_id, "limit": limit}
        return list(
            self._client.paginate_compliance(
                "/v1/compliance/chats", params=params, max_items=limit
            )
        )

    def get_file(self, file_id: str) -> dict[str, Any]:
        return self._client.compliance_get(f"/v1/compliance/files/{file_id}")
