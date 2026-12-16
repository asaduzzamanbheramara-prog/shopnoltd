"""Pure response builder for the authenticated connections overview."""


def build_connections_overview(providers, connections, capabilities):
    """Build a summary from already user-scoped downstream results."""
    provider_items = providers if isinstance(providers, list) else []
    raw_connections = connections if isinstance(connections, list) else []
    # Keep this aggregate endpoint deliberately narrower than the legacy
    # account-management API: never echo token references or arbitrary metadata.
    safe_connection_fields = {
        "id", "platform", "account_type", "platform_account_id", "username",
        "display_name", "status", "scopes", "token_expires_at",
        "connected_at", "last_sync_at",
    }
    connection_items = [
        {key: value for key, value in item.items() if key in safe_connection_fields}
        for item in raw_connections
        if isinstance(item, dict)
    ]
    capability_items = capabilities if isinstance(capabilities, list) else []
    return {
        "version": 1,
        "scope": "authenticated_user",
        "providers": provider_items,
        "connections": connection_items,
        "capabilities": capability_items,
        "summary": {
            "provider_count": len(provider_items),
            "configured_provider_count": sum(
                1 for item in provider_items
                if isinstance(item, dict) and item.get("configured")
            ),
            "connected_account_count": sum(
                1 for item in connection_items
                if isinstance(item, dict) and item.get("status") == "connected"
            ),
            "connection_count": len(connection_items),
            "capability_count": len(capability_items),
        },
    }
