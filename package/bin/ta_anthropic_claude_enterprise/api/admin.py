"""Admin API inventory helpers (API keys, invites, workspace members)."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from ta_anthropic_claude_enterprise.api.client import AnthropicClient

PAGE_SIZE = 1000


class AdminAPI:
    """Wrapper for read-only Admin API list endpoints."""

    def __init__(self, client: AnthropicClient):
        self._client = client

    def list_api_keys(self) -> Iterator[dict[str, Any]]:
        # Admin keys are only listed when requested explicitly.
        return self._client.paginate_admin(
            "/v1/organizations/api_keys",
            params={
                "limit": PAGE_SIZE,
                "key_types[]": [
                    "user",
                    "service_account",
                    "legacy_workspace",
                    "legacy_admin",
                ],
            },
        )

    def list_invites(self) -> Iterator[dict[str, Any]]:
        return self._client.paginate_admin(
            "/v1/organizations/invites", params={"limit": PAGE_SIZE}
        )

    def list_workspaces(self) -> Iterator[dict[str, Any]]:
        return self._client.paginate_admin(
            "/v1/organizations/workspaces",
            params={"limit": PAGE_SIZE, "include_archived": "true"},
        )

    def list_workspace_members(self, workspace_id: str) -> Iterator[dict[str, Any]]:
        return self._client.paginate_admin(
            f"/v1/organizations/workspaces/{workspace_id}/members",
            params={"limit": PAGE_SIZE},
        )
