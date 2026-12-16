"""Pure response builder for the authenticated connections overview."""


def build_connections_overview(providers, connections, capabilities):
    """Build a summary from already user-scoped downstream results."""
    provider_items = providers if isinstance(providers, list) else []
    connection_items = connections if isinstance(connections, list) else []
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
