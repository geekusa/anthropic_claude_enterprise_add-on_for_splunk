
# Changelog
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/) and this project adheres to [Semantic Versioning](http://semver.org/).

## [Unreleased]

### Fixed
- Pagination: Compliance org-data endpoints use `next_page`/`page` tokens and Admin API list endpoints use `has_more`/`last_id`; the collectors only followed the other style, so lists longer than one page could be truncated. `ComplianceAPI.list_roles` used a path that does not exist.
- Compliance input helpers (`compliance_activities`, `compliance_directory`, `compliance_content`) imported the analytics collector, so every input ran analytics only. Each now imports its own module.
- Compliance Activity Feed collector relied on `after_id`/`order=asc`, but the API returns newest-first and `after_id` pages toward older records, so new events could be missed. It now checkpoints on `created_at` with a 30-minute overlap (ingest lag was observed up to ~18 minutes) and de-duplicates by activity ID.

### Added
- Directory and Organization Configuration inputs now index a record only when it is new or changed (plus a full refresh every 24 hours) instead of re-indexing identical snapshots on every run.
- New input **Organization Configuration Snapshot** (`compliance_org_config`) with sourcetypes `anthropic:compliance:role` (roles + permissions), `anthropic:compliance:org_settings` (effective org settings; linked child orgs only), `anthropic:admin:api_key`, `anthropic:admin:invite` and `anthropic:admin:workspace_member`.
- `export_event` mappings for project document update/delete, plugin create/delete, `rbac_role_*` and `extra_usage_spend_limit_*` events, validated against the 2026-12-09 audit export.
- Documentation of which audit-export data the add-on cannot collect (see "Comparison with the console audit log export").
- `export_event` field mapping feed activity types to the console audit-log export event names (e.g. `claude_chat_created` -> `conversation_created`), and an `is_read_event` flag.
- `claude_chat_snapshot_viewed` is excluded from the read-only filter (the export logs it as `role_assignment_granted`); `export_event` mapping corrected/extended from a real audit-export comparison.
- Compliance Activity input options "Exclude read-only events" and "Exclude activity types" to drop `*_viewed`/`*_listed`/`*_accessed` noise (including the add-on's own `compliance_api_accessed`).

- Activity events now include `event_info` (type-specific fields such as `role`, `skill_name`, `auth_method`) and `entity_info` (`type` + `id`) so they line up with the export's `event_info`/`entity_info` columns.

### Fixed (continued)
- `claude_chat_created` was incorrectly flagged `is_authentication_event`; the flag now covers real sign-in/out feed types (`sso_login_*`, `magic_link_*`, `user_logged_out`, ...). `action`/`authentication_method` now recognize these feed names.

### Changed
- Activity events now keep every field returned by the API (previously only ~10 were kept) and flatten all actor types (admin API key, unauthenticated, system, SCIM).

## [1.0.0] - 2026-10-29

### Added
- Initial release of the Anthropic Claude Enterprise Add-on for Splunk.
