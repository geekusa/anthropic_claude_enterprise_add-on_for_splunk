"""Anthropic Claude Enterprise Splunk Technical Add-on."""

ADDON_NAME = "TA-anthropic_claude_enterprise"
API_BASE_URL = "https://api.anthropic.com"
ADDON_VERSION = "1.2.4"
ANTHROPIC_VERSION = "2023-06-01"
# Compliance org-data endpoints (roles, settings) document this version.
COMPLIANCE_ORG_DATA_VERSION = "2026-10-21"
CHECKPOINT_COLLECTION = "ta_anthropic_claude_enterprise_checkpoints"

"""Sourcetype constants for indexed events."""

SOURCETYPE_COMPLIANCE_ACTIVITY = "anthropic:compliance:activity"
SOURCETYPE_COMPLIANCE_USER = "anthropic:compliance:user"
SOURCETYPE_COMPLIANCE_ORGANIZATION = "anthropic:compliance:organization"
SOURCETYPE_COMPLIANCE_GROUP = "anthropic:compliance:group"
SOURCETYPE_COMPLIANCE_ROLE = "anthropic:compliance:role"
SOURCETYPE_COMPLIANCE_ORG_SETTINGS = "anthropic:compliance:org_settings"
SOURCETYPE_ADMIN_API_KEY = "anthropic:admin:api_key"
SOURCETYPE_ADMIN_INVITE = "anthropic:admin:invite"
SOURCETYPE_ADMIN_WORKSPACE_MEMBER = "anthropic:admin:workspace_member"
SOURCETYPE_COMPLIANCE_CHAT_CONTENT = "anthropic:compliance:chat_content"
SOURCETYPE_COMPLIANCE_FILE_METADATA = "anthropic:compliance:file_metadata"
SOURCETYPE_ANALYTICS_SUMMARY = "anthropic:analytics:summary"
SOURCETYPE_ANALYTICS_USAGE = "anthropic:analytics:usage"
SOURCETYPE_ANALYTICS_COST = "anthropic:analytics:cost"
SOURCETYPE_ANALYTICS_USER_USAGE = "anthropic:analytics:user_usage"
SOURCETYPE_ANALYTICS_USER_COST = "anthropic:analytics:user_cost"
SOURCETYPE_ANALYTICS_USER_ACTIVITY = "anthropic:analytics:user_activity"
SOURCETYPE_ANALYTICS_SPEND_LIMIT = "anthropic:analytics:spend_limit"
SOURCETYPE_ANALYTICS_SPEND_LIMIT_REQUEST = "anthropic:analytics:spend_limit_request"

AUTH_EVENT_TYPES = frozenset(
    {
        "user_signed_in_sso",
        "user_signed_in_google",
        "user_signed_in_apple",
        "user_signed_out",
        "user_signed_in_magic_link",
        "user_signed_in_phone_code",
        # Compliance API activity feed names
        "sso_login_initiated",
        "sso_login_succeeded",
        "sso_login_failed",
        "social_login_succeeded",
        "magic_link_login_initiated",
        "magic_link_login_succeeded",
        "magic_link_login_failed",
        "phone_code_sent",
        "phone_code_verified",
        "user_logged_out",
        "step_up_authentication_succeeded",
        "step_up_authentication_failed",
    }
)

CHANGE_EVENT_TYPES = frozenset(
    {
        "org_sso_toggled",
        "org_sso_add_initiated",
        "org_sso_connection_activated",
        "org_sso_connection_deactivated",
        "org_sso_connection_deleted",
        "org_jit_toggled",
        "org_domain_add_initiated",
        "org_domain_verified",
        "org_data_export_started",
        "org_data_export_completed",
        "project_created",
        "project_deleted",
        "project_renamed",
        "project_visibility_changed",
        "project_document_created",
        "project_document_deleted",
        "org_user_invite_sent",
        "org_user_invite_accepted",
        "org_user_invite_rejected",
        "org_user_invite_deleted",
        "org_user_invite_re_sent",
        "org_user_deleted",
        "user_name_changed",
        "conversation_renamed",
        "conversation_deleted",
    }
)


# Compliance API activity feed type -> event name used by the console's
# "Export audit logs" CSV. Only pairs seen in real data or identical by name
# are listed; unmapped types simply get no ``export_event`` field.
AUDIT_EXPORT_EVENT_MAP = {
    "claude_chat_created": "conversation_created",
    "claude_chat_updated": "conversation_renamed",
    "claude_chat_deleted": "conversation_deleted",
    "claude_file_uploaded": "file_uploaded",
    "claude_project_created": "project_created",
    "claude_project_document_uploaded": "project_document_created",
    "claude_project_file_uploaded": "project_document_created",
    "claude_skill_created": "skill_created",
    "claude_skill_deleted": "skill_deleted",
    "claude_skill_version_created": "skill_updated",
    "claude_skill_served_version_updated": "plugin_head_version_set",
    "rbac_role_assigned": "org_role_assigned",
    "rbac_role_unassigned": "org_role_unassigned",
    "sso_login_succeeded": "user_signed_in_sso",
    # An SSO org's "magic link requested" export row is sso_login_initiated here.
    "sso_login_initiated": "user_requested_magic_link",
    "user_logged_out": "user_signed_out",
    # Validated against the 2026-12-09 export (counts matched the feed).
    "claude_project_document_updated": "project_document_updated",
    "claude_project_document_deleted": "project_document_deleted",
    "claude_plugin_created": "plugin_created",
    "claude_plugin_deleted": "plugin_deleted",
    "rbac_role_deleted": "org_role_deleted",
    "rbac_role_permission_added": "org_role_permission_added",
    "rbac_role_permission_removed": "org_role_permission_removed",
    # Same name in both places, listed so export_event is always populated.
    "extra_usage_spend_limit_created": "extra_usage_spend_limit_created",
    "extra_usage_spend_limit_updated": "extra_usage_spend_limit_updated",
}

# The feed also records read-only access (viewed/listed/accessed), including
# the add-on's own polling (compliance_api_accessed). The audit-log export
# contains none of these.
READ_EVENT_SUFFIXES = ("_viewed", "_listed", "_accessed")

# Looks like a read but is audit-relevant: opening a shared chat snapshot is
# what the export records as role_assignment_granted, so never treat it as noise.
READ_EVENT_EXCEPTIONS = frozenset({"claude_chat_snapshot_viewed"})

# Envelope keys present on every Compliance API activity; everything else is
# type-specific detail and is grouped into ``event_info`` (the export's
# ``event_info`` column equivalent).
ACTIVITY_ENVELOPE_KEYS = frozenset(
    {
        "id",
        "type",
        "actor",
        "created_at",
        "organization_id",
        "organization_uuid",
        "event_info",
        "entity_info",
    }
)

# (feed field, export entity type) in priority order; the first one present
# becomes ``entity_info`` (the export's ``entity_info`` column equivalent).
ENTITY_ID_FIELDS = (
    ("claude_project_document_id", "chat_project_document"),
    ("claude_file_id", "file"),
    ("file_id", "file"),
    ("claude_chat_id", "chat_conversation"),
    ("claude_artifact_id", "artifact"),
    ("skill_id", "skill"),
    ("claude_project_id", "chat_project"),
)
