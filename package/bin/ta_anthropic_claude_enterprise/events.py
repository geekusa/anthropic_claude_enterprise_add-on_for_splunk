"""Event normalization for Splunk indexing."""

from __future__ import annotations

from typing import Any

from ta_anthropic_claude_enterprise.constants import (
    ACTIVITY_ENVELOPE_KEYS,
    ENTITY_ID_FIELDS,
    AUDIT_EXPORT_EVENT_MAP,
    AUTH_EVENT_TYPES,
    CHANGE_EVENT_TYPES,
    READ_EVENT_EXCEPTIONS,
    READ_EVENT_SUFFIXES,
)


def is_read_event(event_type: str | None) -> bool:
    return (
        bool(event_type)
        and event_type not in READ_EVENT_EXCEPTIONS
        and str(event_type).endswith(READ_EVENT_SUFFIXES)
    )


def normalize_activity(activity: dict[str, Any]) -> dict[str, Any]:
    """Flatten Compliance Activity feed records for Splunk search."""
    actor = activity.get("actor") or {}
    if not isinstance(actor, dict):
        actor = {}
    event_type = activity.get("type") or activity.get("event")
    actor_email = _extract_email(actor)
    # Start from the complete raw record so type-specific fields (file/chat/
    # project IDs, invitee_email, updated_fields, previous_* values, ...) are
    # never dropped; the derived/flattened fields below are layered on top.
    normalized = dict(activity)
    normalized.update({
        "activity_id": activity.get("id"),
        "created_at": activity.get("created_at"),
        "event_type": event_type,
        "type": event_type,
        "organization_id": activity.get("organization_id"),
        "organization_uuid": activity.get("organization_uuid"),
        "actor_type": actor.get("type"),
        "actor_user_id": actor.get("user_id"),
        "actor_email": actor_email,
        "actor_ip_address": actor.get("ip_address"),
        "actor_user_agent": actor.get("user_agent"),
        "file_id": activity.get("file_id") or activity.get("claude_file_id"),
        "is_authentication_event": event_type in AUTH_EVENT_TYPES,
        "is_change_event": event_type in CHANGE_EVENT_TYPES,
        "is_read_event": is_read_event(event_type),
        "export_event": AUDIT_EXPORT_EVENT_MAP.get(event_type),
        "vendor": "anthropic",
        "product": "claude_enterprise",
        "source_type_category": "compliance_activity",
    })
    # actor.type is one of user_actor, api_actor, admin_api_key_actor,
    # unauthenticated_user_actor, anthropic_actor, system_actor,
    # scim_directory_sync_actor.
    for src_key, dest_key in (
        ("api_key_id", "actor_api_key_id"),
        ("admin_api_key_id", "actor_admin_api_key_id"),
        ("unauthenticated_email_address", "actor_unauthenticated_email"),
        ("service", "actor_service"),
        ("directory_id", "actor_directory_id"),
        ("idp_connection_type", "actor_idp_connection_type"),
        ("workos_event_id", "actor_workos_event_id"),
    ):
        if actor.get(src_key):
            normalized[dest_key] = actor.get(src_key)
    entity_info = activity.get("entity_info") or activity.get("entityInfo")
    entity_field = None
    if not entity_info:
        for field, entity_type in ENTITY_ID_FIELDS:
            if activity.get(field):
                entity_field = field
                entity_info = {"type": entity_type, "id": activity[field]}
                break
    event_info = activity.get("event_info") or activity.get("eventInfo")
    if not event_info:
        # The feed returns type-specific fields at the top level; group them
        # so they line up with the export's event_info column. The entity ID
        # lives in entity_info, as in the export.
        event_info = {
            k: v
            for k, v in activity.items()
            if k not in ACTIVITY_ENVELOPE_KEYS and k != entity_field and v is not None
        }
    if event_info:
        normalized["event_info"] = event_info
    if entity_info:
        normalized["entity_info"] = entity_info
        entity_email = (
            _extract_email(entity_info) if isinstance(entity_info, dict) else None
        )
        if entity_email:
            normalized["entity_email"] = entity_email
            if not normalized.get("actor_email"):
                normalized["actor_email"] = entity_email
    target_email = activity.get("email_address") or activity.get("email")
    if target_email and not normalized.get("actor_email"):
        normalized["actor_email"] = target_email
        normalized["target_email"] = target_email
    return normalized


def _extract_email(record: dict[str, Any]) -> str | None:
    """Return the first non-empty email-like field from a nested API object."""
    for key in ("email_address", "email", "invited_email", "invitee_email"):
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def wrap_directory_record(
    record: dict[str, Any],
    record_type: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Wrap directory sync records with common metadata."""
    payload = {
        "record_type": record_type,
        "vendor": "anthropic",
        "product": "claude_enterprise",
        "source_type_category": f"compliance_{record_type}",
    }
    payload.update(record)
    if extra:
        payload.update(extra)
    return payload


def build_role_record(
    role: dict[str, Any], permissions: list[dict[str, Any]], org_uuid: str
) -> dict[str, Any]:
    """One snapshot event per role, with its permissions embedded."""
    record = dict(role)
    record["organization_uuid"] = org_uuid
    record["permissions"] = permissions
    record["permission_count"] = len(permissions)
    return wrap_directory_record(record, "role")


def build_org_settings_record(settings: dict[str, Any], org_uuid: str) -> dict[str, Any]:
    """One snapshot event per organization.

    ``settings`` stays as the raw name/type/value list; ``settings_map`` is
    the same data keyed by setting name so SPL can use ``settings_map.<name>``.
    """
    record = dict(settings)
    record.setdefault("organization_id", org_uuid)
    rows = record.get("settings")
    if isinstance(rows, list):
        record["settings_map"] = {
            row["name"]: row.get("value")
            for row in rows
            if isinstance(row, dict) and row.get("name")
        }
    keys = record.get("api_keys")
    if isinstance(keys, list):
        record["api_key_count"] = len(keys)
    return wrap_directory_record(record, "org_settings")


def wrap_analytics_record(
    record: dict[str, Any],
    report_type: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Wrap analytics API payloads with report metadata."""
    payload = {
        "report_type": report_type,
        "vendor": "anthropic",
        "product": "claude_enterprise",
        "source_type_category": f"analytics_{report_type}",
    }
    payload.update(record)
    _flatten_actor_fields(payload)
    _normalize_cost_fields(payload, report_type)
    if extra:
        payload.update(extra)
    return payload


def wrap_spend_limit_record(
    record: dict[str, Any],
    record_type: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize spend limit API rows."""
    payload = {
        "record_type": record_type,
        "vendor": "anthropic",
        "product": "claude_enterprise",
        "source_type_category": f"analytics_{record_type}",
    }
    payload.update(record)
    _flatten_actor_fields(payload)
    _normalize_spend_limit_amounts(payload)
    source = record.get("source") or {}
    if isinstance(source, dict):
        payload["limit_source_type"] = source.get("type")
        payload["limit_source_seat_tier"] = source.get("seat_tier")
        payload["limit_source_rbac_group_id"] = source.get("rbac_group_id")
    if record_type == "spend_limit_request":
        spend_summary = record.get("spend_summary") or {}
        if isinstance(spend_summary, dict):
            payload["request_spend_limit_cents"] = spend_summary.get("amount")
            payload["request_period_spend_cents"] = spend_summary.get(
                "period_to_date_spend"
            )
            _apply_cents_to_usd(
                payload, "request_spend_limit_cents", "request_spend_limit_usd"
            )
            _apply_cents_to_usd(
                payload, "request_period_spend_cents", "request_period_spend_usd"
            )
    if extra:
        payload.update(extra)
    return payload


def _flatten_actor_fields(record: dict[str, Any]) -> None:
    actor = record.get("actor")
    if not isinstance(actor, dict):
        return
    email = actor.get("email") or actor.get("email_address")
    if email and "email" not in record:
        record["email"] = email
    if email and "actor_email" not in record:
        record["actor_email"] = email
    user_id = actor.get("user_id")
    if user_id and "user_id" not in record:
        record["user_id"] = user_id
    name = actor.get("name")
    if name and "user_name" not in record:
        record["user_name"] = name


def _normalize_cost_fields(record: dict[str, Any], report_type: str) -> None:
    if report_type not in {"user_cost", "cost"}:
        return
    if "total_cost_usd" not in record and record.get("amount") is not None:
        _apply_cents_to_usd(record, "amount", "total_cost_usd")


def _normalize_spend_limit_amounts(record: dict[str, Any]) -> None:
    _apply_cents_to_usd(record, "amount", "spend_limit_usd")
    _apply_cents_to_usd(record, "period_to_date_spend", "period_spend_usd")
    limit_usd = record.get("spend_limit_usd")
    spend_usd = record.get("period_spend_usd")
    if limit_usd is not None and limit_usd > 0 and spend_usd is not None:
        record["utilization_pct"] = round(100.0 * spend_usd / limit_usd, 1)
    elif record.get("amount") == "0":
        record["utilization_pct"] = 100.0


def _apply_cents_to_usd(
    record: dict[str, Any], cents_field: str, usd_field: str
) -> None:
    raw = record.get(cents_field)
    usd = _money_to_usd(raw)
    if usd is not None:
        record[usd_field] = usd


def _money_to_usd(raw: Any) -> float | None:
    """Convert API money amounts to USD.

    Anthropic Analytics/Admin API amounts are cents expressed as decimal
    strings (e.g. "50009.883" cents == 500.09883 USD), so always divide
    by 100. Never guess dollars from the presence of a decimal point.
    """
    if raw in (None, ""):
        return None
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return round(value / 100.0, 6)


def select_new_activities(
    activities: list[dict[str, Any]],
    seen_ids: dict[str, str],
) -> list[dict[str, Any]]:
    """Return unseen activities sorted oldest-first.

    The activity feed is served newest-first and ``after_id`` pages toward
    *older* records, so the collector re-queries by ``created_at`` and
    de-duplicates here instead of relying on cursor direction.
    """
    fresh = [a for a in activities if a.get("id") and a["id"] not in seen_ids]
    fresh.sort(key=lambda a: (a.get("created_at") or "", a.get("id") or ""))
    return fresh
