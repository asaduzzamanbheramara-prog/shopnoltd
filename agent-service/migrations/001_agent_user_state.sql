-- Shopnoltd Agent durable per-user state.
-- Apply ONLY after confirming the authoritative production Neon database.
-- This table is separate from public.shopnoltd_api_state and does not alter existing data.
CREATE TABLE IF NOT EXISTS public.agent_user_state (
    user_id text NOT NULL,
    state_kind text NOT NULL CHECK (state_kind IN ('history', 'browser_config')),
    payload jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, state_kind)
);

CREATE INDEX IF NOT EXISTS agent_user_state_updated_at_idx
    ON public.agent_user_state (updated_at);
