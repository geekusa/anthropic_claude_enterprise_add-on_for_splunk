"""Organization configuration snapshot input.

Periodically snapshots *current* configuration that the activity feed only
records as changes: RBAC roles and their permissions, effective organization
settings, and Admin API inventory (API keys, invites, workspace members).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

from solnlib import log
from splunklib import modularinput as smi
from ta_anthropic_claude_enterprise.account import build_client_from_account
from ta_anthropic_claude_enterprise.api.admin import AdminAPI
from ta_anthropic_claude_enterprise.api.client import AnthropicAPIError
from ta_anthropic_claude_enterprise.api.compliance import ComplianceAPI
from ta_anthropic_claude_enterprise.checkpoint import CheckpointStore
from ta_anthropic_claude_enterprise.constants import (
    SOURCETYPE_ADMIN_API_KEY,
    SOURCETYPE_ADMIN_INVITE,
    SOURCETYPE_ADMIN_WORKSPACE_MEMBER,
    SOURCETYPE_COMPLIANCE_ORG_SETTINGS,
    SOURCETYPE_COMPLIANCE_ROLE,
)
from ta_anthropic_claude_enterprise.events import (
    build_org_settings_record,
    build_role_record,
    wrap_directory_record,
)
from ta_anthropic_claude_enterprise.snapshot import ChangeFilter
from ta_anthropic_claude_enterprise.input_utils import (
    configure_logger,
    logger_for_input,
    parse_bool,
    write_json_event,
)


def validate_input(definition: smi.ValidationDefinition) -> None:
    return


def stream_events(inputs: smi.InputDefinition, event_writer: smi.EventWriter) -> None:
    for input_name, input_item in inputs.inputs.items():
        normalized_input_name = input_name.split("/")[-1]
        logger = logger_for_input(normalized_input_name)
        session_key = inputs.metadata["session_key"]
        configure_logger(logger, session_key)
        log.modular_input_start(logger, normalized_input_name)

        try:
            counts = collect_snapshot(
                logger=logger,
                session_key=session_key,
                input_key=input_name,
                input_item=input_item,
                event_writer=event_writer,
            )
            for sourcetype, count in counts.items():
                log.events_ingested(
                    logger,
                    input_name,
                    sourcetype,
                    count,
                    input_item.get("index"),
                    account=input_item.get("account"),
                )
            logger.info("Org configuration snapshot complete: %s", counts)
            log.modular_input_end(logger, normalized_input_name)
        except Exception as exc:  # noqa: BLE001
            log.log_exception(
                logger,
                exc,
                "compliance_org_config_error",
                msg_before="Failed to collect org configuration: ",
            )


def collect_snapshot(
    logger,
    session_key: str,
    input_key: str,
    input_item: dict[str, Any],
    event_writer: smi.EventWriter,
) -> dict[str, int]:
    account_name = input_item.get("account")
    client = build_client_from_account(session_key, account_name)
    compliance = ComplianceAPI(client)
    admin = AdminAPI(client)
    index = input_item.get("index")
    source_prefix = f"anthropic:org_config:{account_name}"
    counts: dict[str, int] = {}
    checkpoints = CheckpointStore(session_key)
    changes = ChangeFilter(checkpoints.get(input_key))
    failed: list[str] = []

    def emit(sourcetype: str, payload: dict[str, Any], resource: str) -> None:
        if not changes.should_emit(sourcetype, payload):
            return
        write_json_event(
            event_writer=event_writer,
            payload=payload,
            index=index,
            sourcetype=sourcetype,
            source=f"{source_prefix}:{resource}",
        )
        counts[sourcetype] = counts.get(sourcetype, 0) + 1

    collect_roles = parse_bool(input_item.get("collect_roles"), True)
    collect_settings = parse_bool(input_item.get("collect_org_settings"), True)
    collect_admin = parse_bool(input_item.get("collect_admin_inventory"), True)

    def run(label: str, sourcetype: str, fn: Callable[[], None]) -> None:
        if not _guarded(logger, label, fn):
            failed.append(sourcetype)

    if collect_roles or collect_settings:
        org_uuids = _org_uuids(compliance, logger)
        if not org_uuids:
            failed.extend([SOURCETYPE_COMPLIANCE_ROLE, SOURCETYPE_COMPLIANCE_ORG_SETTINGS])
        for org_uuid in org_uuids:
            if collect_roles:
                run(
                    "roles",
                    SOURCETYPE_COMPLIANCE_ROLE,
                    lambda o=org_uuid: _emit_roles(compliance, o, emit),
                )
            if collect_settings:
                run(
                    "org settings",
                    SOURCETYPE_COMPLIANCE_ORG_SETTINGS,
                    lambda o=org_uuid: _emit_settings(compliance, o, emit),
                )

    if collect_admin:
        run(
            "API keys",
            SOURCETYPE_ADMIN_API_KEY,
            lambda: _emit_many(
                admin.list_api_keys(), SOURCETYPE_ADMIN_API_KEY, "api_key", emit
            ),
        )
        run(
            "invites",
            SOURCETYPE_ADMIN_INVITE,
            lambda: _emit_many(
                admin.list_invites(), SOURCETYPE_ADMIN_INVITE, "invite", emit
            ),
        )
        run(
            "workspace members",
            SOURCETYPE_ADMIN_WORKSPACE_MEMBER,
            lambda: _emit_workspace_members(admin, emit),
        )

    checkpoints.set(input_key, changes.state(carry_sourcetypes=tuple(failed)))
    return counts


def _guarded(logger, label: str, fn: Callable[[], None]) -> bool:
    """Run one resource collector; a failure skips only that resource.

    Returns True when the resource was collected.
    """
    try:
        fn()
        return True
    except AnthropicAPIError as exc:
        logger.warning(
            "Skipping %s: API returned %s (%s). The key may lack the needed "
            "scope, or this endpoint is not available for the organization.",
            label,
            exc.status_code,
            exc,
        )
        return False


def _org_uuids(compliance: ComplianceAPI, logger) -> list[str]:
    try:
        return [
            org["uuid"] for org in compliance.list_organizations() if org.get("uuid")
        ]
    except AnthropicAPIError as exc:
        logger.warning("Cannot list organizations for roles/settings: %s", exc)
        return []


def _emit_roles(compliance: ComplianceAPI, org_uuid: str, emit) -> None:
    for role in compliance.list_roles(org_uuid):
        permissions = list(compliance.list_role_permissions(org_uuid, role["id"]))
        emit(
            SOURCETYPE_COMPLIANCE_ROLE,
            build_role_record(role, permissions, org_uuid),
            "roles",
        )


def _emit_settings(compliance: ComplianceAPI, org_uuid: str, emit) -> None:
    # Only linked child organizations are valid targets; the parent org (or an
    # org outside the key's hierarchy) returns 404, which _guarded logs.
    settings = compliance.get_org_settings(org_uuid)
    emit(
        SOURCETYPE_COMPLIANCE_ORG_SETTINGS,
        build_org_settings_record(settings, org_uuid),
        "org_settings",
    )


def _emit_many(
    records: Iterator[dict[str, Any]], sourcetype: str, record_type: str, emit
) -> None:
    for record in records:
        emit(sourcetype, wrap_directory_record(record, record_type), record_type)


def _emit_workspace_members(admin: AdminAPI, emit) -> None:
    for workspace in admin.list_workspaces():
        workspace_id = workspace.get("id")
        if not workspace_id:
            continue
        for member in admin.list_workspace_members(workspace_id):
            extra = {"workspace_name": workspace.get("name")}
            emit(
                SOURCETYPE_ADMIN_WORKSPACE_MEMBER,
                wrap_directory_record(member, "workspace_member", extra),
                "workspace_member",
            )
