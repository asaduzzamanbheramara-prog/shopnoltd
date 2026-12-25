-- Website traffic promotion requests. This file runs in its own psql process.
\\connect ads

-- Website traffic promotion requests. This is campaign intake only; no paid traffic
-- is delivered until publisher supply, consent, fraud, event-ledger and billing gates pass.
CREATE TABLE IF NOT EXISTS website_traffic_campaigns (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  advertiser_id uuid NOT NULL REFERENCES advertisers(id) ON DELETE RESTRICT,
  owner_user_id text NOT NULL,
  name text NOT NULL CHECK (length(name) BETWEEN 2 AND 160),
  destination_url text NOT NULL CHECK (destination_url LIKE 'https://%'),
  description text NOT NULL DEFAULT '',
  objective text NOT NULL DEFAULT 'website_visits' CHECK (objective IN ('website_visits','lead_generation','product_awareness')),
  requested_channels text[] NOT NULL DEFAULT '{}',
  target_countries text[] NOT NULL DEFAULT '{}',
  budget_minor bigint NOT NULL CHECK (budget_minor >= 1000),
  currency char(3) NOT NULL DEFAULT 'USD',
  status text NOT NULL DEFAULT 'pending_review' CHECK (status IN ('pending_review','approved_for_planning','awaiting_supply','paused','rejected')),
  admin_note text,
  reviewed_by text,
  reviewed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_website_traffic_campaigns_owner
  ON website_traffic_campaigns(owner_user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_website_traffic_campaigns_status
  ON website_traffic_campaigns(status, created_at DESC);
