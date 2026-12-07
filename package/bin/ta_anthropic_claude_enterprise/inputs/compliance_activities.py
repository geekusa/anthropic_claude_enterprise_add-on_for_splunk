"""Compliance Activity Feed input handler."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from solnlib import log
from splunklib import modularinput as smi
from ta_anthropic_claude_enterprise.account import build_client_from_account
from ta_anthropic_claude_enterprise.api.compliance import ComplianceAPI
from ta_anthropic_claude_enterprise.checkpoint import CheckpointStore
from ta_anthropic_claude_enterprise.constants import SOURCETYPE_COMPLIANCE_ACTIVITY
from ta_anthropic_claude_enterprise.events import (
    is_read_event,
    normalize_activity,
    select_new_activities,
)
from ta_anthropic_claude_enterprise.input_utils import (
    configure_logger,
    logger_for_input,
    parse_bool,
    parse_int,
    write_json_event,
)

OVERLAP_MINUTES = 30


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
            count = _collect_activities(
                logger=logger,
                session_key=session_key,
                input_key=input_name,
                input_item=input_item,
                event_writer=event_writer,
            )
            log.events_ingested(
                logger,
                input_name,
                SOURCETYPE_COMPLIANCE_ACTIVITY,
                count,
                input_item.get("index"),
                account=input_item.get("account"),
            )
            log.modular_input_end(logger, normalized_input_name)
        except Exception as exc:  # noqa: BLE001
            log.log_exception(
                logger,
                exc,
                "compliance_activities_error",
                msg_before="Failed to collect compliance activities: ",
            )


def _collect_activities(
    logger,
    session_key: str,
    input_key: str,
    input_item: dict[str, Any],
    event_writer: smi.EventWriter,
) -> int:
    account_name = input_item.get("account")
    client = build_client_from_account(session_key, account_name)
    compliance = ComplianceAPI(client)
    checkpoint = CheckpointStore(session_key)
    state = checkpoint.get(input_key)

    max_events = parse_int(input_item.get("max_events_per_cycle"), 1000)
    backfill_days = min(parse_int(input_item.get("backfill_days"), 7), 180)

    # Checkpoint: newest created_at emitted plus the IDs already emitted inside
    # the overlap window (events can become queryable up to ~1 minute late, so
    # each cycle re-reads a short overlap and de-duplicates by ID).
    last_created_at = state.get("last_created_at")
    seen_ids: dict[str, str] = dict(state.get("seen_ids") or {})
    now = datetime.now(timezone.utc)
    if last_created_at:
        start = _parse_ts(last_created_at) - timedelta(minutes=OVERLAP_MINUTES)
    else:
        start = now - timedelta(days=backfill_days)
    created_at_gte = start.strftime("%Y-%m-%dT%H:%M:%SZ")

    fetched = list(compliance.list_activities(created_at_gte=created_at_gte))
    fresh = select_new_activities(fetched, seen_ids)
    exclude_reads = parse_bool(input_item.get("exclude_read_events"), False)
    excluded_types = {
        t.strip()
        for t in str(input_item.get("exclude_activity_types") or "").split(",")
        if t.strip()
    }
    # Oldest-first and capped: anything beyond the cap is picked up next cycle
    # because the checkpoint only advances to the last event actually emitted.
    batch = fresh[:max_events] if max_events > 0 else fresh

    count = 0
    for activity in batch:
        seen_ids[activity["id"]] = activity.get("created_at") or ""
        if activity.get("created_at") and (
            not last_created_at or activity["created_at"] > last_created_at
        ):
            last_created_at = activity["created_at"]
        event_type = activity.get("type")
        if event_type in excluded_types or (
            exclude_reads and is_read_event(event_type)
        ):
            continue  # skipped, but still checkpointed so it is not refetched
        normalized = normalize_activity(activity)
        write_json_event(
            event_writer=event_writer,
            payload=normalized,
            index=input_item.get("index"),
            sourcetype=SOURCETYPE_COMPLIANCE_ACTIVITY,
            source=f"anthropic:compliance:activities:{account_name}",
            event_time=normalized.get("created_at"),
        )
        count += 1

    if batch and last_created_at:
        cutoff = (
            _parse_ts(last_created_at) - timedelta(minutes=OVERLAP_MINUTES * 2)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        seen_ids = {k: v for k, v in seen_ids.items() if v >= cutoff}
        checkpoint.set(
            input_key,
            {"last_created_at": last_created_at, "seen_ids": seen_ids},
        )
        logger.info(
            "Ingested %s compliance activities (%s fetched this cycle, %s pending)",
            count,
            len(batch),
            len(fresh) - len(batch),
        )
    else:
        logger.debug("No new compliance activities")

    return count


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(
        timezone.utc
    )
