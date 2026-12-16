# Anthropic Claude Enterprise Add-on for Splunk

The Anthropic Claude Enterprise Add-on ingests audit, usage, cost, and
spend-limit data from an Anthropic Claude Enterprise organization into
Splunk.

It is a UCC-based modular-input add-on
written in Python 3, using Splunk KV Store for checkpointing (search-head
cluster safe) and Splunk's encrypted credential store for API keys.

## Features

- Data collection from an Anthropic Claude Enterprise organization through 19 [sourcetypes](#sourcetypes) and 5 [inputs](#usage), *Compliance Activity Feed*, *Compliance Directory Sync*, *Organization Configuration Snapshot*, *Analytics Reports* and *Compliance Content Export*.

- **CIM normalization** — the activity feed maps to the **Authentication** and
  **Change** data models (`user`, `src`, `action`, `object`, `change_type`,
  `vendor_product`, ...), with tagged eventtypes for both.

:point_right: Basically the add-on:
- polls Anthropic's enterprise APIs on a schedule you choose,
- indexes the results as JSON events under `anthropic:compliance:*` and `anthropic:analytics:*` sourcetypes.

### Sourcetypes

| Sourcetype | Description |
|---|---|
| `anthropic:compliance:activity` | Audit/activity feed events |
| `anthropic:compliance:user` | Directory user snapshots |
| `anthropic:compliance:organization` | Directory organization snapshots |
| `anthropic:compliance:group` | Directory group/workspace snapshots |
| `anthropic:compliance:role` | RBAC role snapshots with their permissions embedded (`permissions{}`) |
| `anthropic:compliance:org_settings` | Effective organization settings snapshot (`settings_map.<name>`) and compliance API keys |
| `anthropic:admin:api_key` | Admin API key inventory (status, scope, creator; never the secret) |
| `anthropic:admin:invite` | Organization invites (pending/accepted/expired) |
| `anthropic:admin:workspace_member` | Workspace membership |
| `anthropic:compliance:chat_content` | On-demand chat content export |
| `anthropic:compliance:file_metadata` | On-demand file metadata export |
| `anthropic:analytics:summary` | Daily adoption summaries |
| `anthropic:analytics:usage` | Token usage by product/model |
| `anthropic:analytics:cost` | Cost by product/model |
| `anthropic:analytics:user_usage` | Per-user token usage |
| `anthropic:analytics:user_cost` | Per-user cost |
| `anthropic:analytics:user_activity` | Per-user product activity metrics |
| `anthropic:analytics:spend_limit` | Effective spend-limit snapshots |
| `anthropic:analytics:spend_limit_request` | Spend-limit increase requests |

### Comparison with the console audit log export

The Compliance Activity Feed is the add-on's source for audit data. It covers
every event type found in the console's **Export audit logs** CSV in
side-by-side comparisons (Dec 2026), but the two are not identical.

**`export_event` field.** The export uses legacy event names
(`conversation_created`); the feed uses different names (`claude_chat_created`).
The add-on keeps the feed name in `event_type` and adds `export_event`
with the matching export name for the types it knows (see
`AUDIT_EXPORT_EVENT_MAP` in `constants.py`). It is set when the event is
indexed, so events indexed before a mapping was added have no `export_event`.
Types with no known export equivalent have no `export_event`. Matching was
validated by comparing counts per event type and hour, not by record ID.

**What the add-on cannot collect from the export**

| Export data | Status |
|---|---|
| `device_id`, `client_platform` columns | Not returned by the Compliance API |
| Actor display name | Only the actor's ID/email is in the feed. Join `actor_user_id` to `anthropic:compliance:user` for names |
| `filename` and `title` on uploads, documents and artifacts | Anthropic returns these as null/omitted in the feed since 2026-09-24. Use the Compliance Content Export input (`claude_file_id`) for file metadata |
| Plugin, skill, chat and project names on most events | Not in the feed; only IDs |
| Exact timestamps | Feed timestamps are typically 0.1-3 s later than the export's for the same action |
| `project_renamed`, `success_specialist_insight_dismissed` | Seen in the export but not published by the feed |
| Events older than 180 days or before the API was enabled | The feed has no backfill before enablement |
| `role_assignment_granted` for chat snapshots | The export logs these as role grants; the feed records `claude_chat_snapshot_viewed` |

**Differences in the other direction.** The feed has more events than the
export: view/list/access events (`claude_file_viewed`, `compliance_api_accessed`,
...), API-key actors, and additional role/settings changes. Use the
*Exclude read-only events* input option to drop the `*_viewed`, `*_listed` and
`*_accessed` noise. `event_info` and `entity_info` are synthesized from the
feed's type-specific fields, so their key names can differ from the export's.

### API Endpoints

Data sources polled from `https://api.anthropic.com`:

| API | Data |
|---|---|
| Compliance API | Activity (audit) feed, directory (users, organizations, groups), on-demand chat/file content export |
| Enterprise Analytics API | Adoption summaries, token usage report, cost report, per-user usage/cost, per-user activity metrics |
| Compliance API (org data) | RBAC roles and permissions, effective organization settings |
| Admin API | API keys, invites, workspace members, effective spend limits, pending spend-limit increase requests; directory fallback (users, organization, workspaces) |

## Getting Started
### Requirements

- **Splunk** Enterprise or Splunk Cloud Platform 9.x/10.x.
- **A Claude Enterprise organization.**
- **An enterprise API key** created by a Claude Enterprise **admin** in the
  Anthropic Console. Scopes are selected at key creation; grant the ones
  for the inputs you plan to use:

  | Scope | Used by |
  |---|---|
  | `read:compliance_activities` | Compliance Activity Feed input |
  | `read:compliance_user_data`, `read:compliance_org_data` | Compliance Directory Sync, Content Export inputs |
  | `read:analytics` | Analytics Reports input |
  | `read:spend_limits` | Spend-limit panels and reports |
  | `read:members`, `read:rbac_groups` | Admin API directory fallback |

  A single key carrying all read scopes is the simplest setup: enter it as
  the **Compliance API key** and leave the Analytics key field blank (the
  compliance key is reused automatically). Separate keys per concern also
  work.

### Installation

Where to install:

| Tier | Install? | Why |
|---|---|---|
| Search Head | Yes for Splunk Cloud | Runs the data collection inputs. |
| Heavy Forwarder | Yes for Splunk Enterprise | Runs the data collection inputs. |
| Indexers | No | No installation required. |
| Universal Forwarder | No | Not supported. |

Download the add-on package from the [latest GitHub release](https://github.com/splunk-platform-apps/anthropic_compliance_app_for_splunk/releases) or [Splunkbase](https://splunkbase.splunk.com/app/10229), then follow the installation instructions below.

#### Steps for `Splunk Enterprise`
- Follow the instructions [here](https://docs.splunk.com/Documentation/AddOns/released/Overview/Singleserverinstall) to install the Add-on in a **single-instance** Splunk Enterprise deployment.

- Follow the instructions [here](https://docs.splunk.com/Documentation/AddOns/released/Overview/Distributedinstall) to install the Add-on in a **distributed** Splunk Enterprise deployment.

#### Steps for `Splunk Cloud Platform`
- Follow the instructions [here](https://docs.splunk.com/Documentation/AddOns/released/Overview/SplunkCloudinstall) to install the Add-on in Splunk Cloud Platform.


### Configuration

Splunk Admins are requested to:

1. **(Recommended) Create a dedicated index on the Search head** to collect your events, e.g. `claude`.

    1. **Scope the search macro in the Search Head** — if you used a dedicated index, change the `claude_index` macro from the default `index=*` to e.g. `index=claude` via **Settings → Advanced search → Search macros**. Every dashboard and saved search reads through this macro.

2. **Add an account on the Heavy Forwarder** — open the add-on, go to
   **Configuration → Account → Add**, name it (e.g. `claude`), and paste
   your Compliance API key(s). Keys are stored encrypted and never logged.

### Usage

1. **Create inputs on the Heavy Forwarder** under **Inputs → Create New Input**:

   | Input | What it collects | Suggested interval |
   |---|---|---|
   | Compliance Activity Feed | The audit trail: chats, files, artifacts, invites, admin changes, access failures | 300–3600 s |
   | Compliance Directory Sync | Users, organization, groups snapshots. Tries the Compliance directory API, then falls back to the Admin API (`read:members`) automatically | 43200–86400 s |
   | Organization Configuration Snapshot | Point-in-time configuration the feed only records as changes: RBAC roles + permissions, effective org settings, Admin API key/invite/workspace-member inventory. Each part has a checkbox; unavailable endpoints are skipped with a warning in the add-on log | 86400 s |
   | Analytics Reports | Adoption summaries, usage/cost by product & model, per-user usage/cost/activity, spend limits | 86400 s |
   | Compliance Content Export | On-demand chat/file content for eDiscovery-style workflows (see [Privacy](#privacy--data-handling) below) | on demand |

   Set the **Index** on each input to your dedicated index.

### Organization Configuration Snapshot notes

- **Keys.** Roles and settings need a *Compliance Access Key*
  (`sk-ant-api01-...`) with `read:compliance_org_data`; Console Admin keys
  get 403 there. API keys, invites and workspace members need an *Admin* key
  (`sk-ant-admin01-...` or the Enterprise Admin key from claude.ai); put it in
  the account's Analytics key slot, or the Compliance slot if it works for
  both. The add-on tries both slots for Admin API calls.
- **Org settings.** Anthropic's docs say only linked child organizations are
  valid targets (404 otherwise), but a single-organization tenant was
  confirmed to return its own settings. If your org returns 404 the part is
  skipped with a warning.
- **API keys and workspace members need the `api:admin` scope.** A key without
  it logs `Missing required scope: api:admin` and that part is skipped;
  invites worked with the same keys. Anthropic documents only members,
  invites and org info for Claude Enterprise Admin keys, so API keys and
  workspaces may be unavailable on Enterprise organizations regardless.
- Snapshot inputs (this one and *Compliance Directory Sync*) only index a
  record when it is new or changed, plus a full refresh every 24 hours, so
  unchanged users/groups/roles are not re-indexed on every run. Use
  `| stats latest(_time) ... by id` or `dedup id` for current state. Deletions
  are not indexed; a record that stops appearing in the 24-hour refresh is gone.

## Troubleshooting

- **Add-on logs**:
  `index=_internal source=*anthropic_claude* (ERROR OR WARNING)`

- **401/403 errors** — the key in use is missing a scope or was pasted
  incorrectly. Note the Analytics key field *overrides* the compliance key
  when set; clear it if it holds an old key. The analytics client tries
  both `x-api-key` and bearer authentication before giving up, and the
  error message names the missing scope.

- **Force an immediate collection** — disable and re-enable the input on
  the Inputs page.

- **Checkpoints** live in the KV Store collection
  `ta_anthropic_claude_enterprise_checkpoints`. To re-backfill a report
  window, create a new input under a different name (fresh checkpoint).

## Privacy & Data Handling

The **Compliance Content Export** input can collect end-user conversation
content. Enable it only if your organization's policy allows, and restrict
access to the target index with role-based access controls. API keys are
stored encrypted in Splunk's credential store and are never written to
logs.

## Versions Supported

Tested against Splunk Enterprise 9.3 and 10.0 (automated install tests).

## References

- [Anthropic Console](https://console.anthropic.com/) — create enterprise API keys
- [Anthropic API documentation](https://docs.anthropic.com/)
- [Splunk Add-on UCC Framework](https://splunk.github.io/addonfactory-ucc-generator/)
- [Splunk Common Information Model](https://docs.splunk.com/Documentation/CIM/latest/User/Overview)

## Contributing

See the [CONTRIBUTING.md](https://github.com/splunk-platform-apps/.github/blob/main/.github/CONTRIBUTING.md) file for details.
