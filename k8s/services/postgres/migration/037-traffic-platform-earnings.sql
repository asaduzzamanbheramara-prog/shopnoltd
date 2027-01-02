\connect ads
-- Shopnoltd admin revenue ledger: per-verified-visit financial allocation.
-- Amounts are 1/10,000 of a minor
-- currency unit, matching traffic_publisher_earnings precision.
CREATE TABLE IF NOT EXISTS traffic_platform_earnings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  campaign_id uuid NOT NULL,
  zone_id uuid NOT NULL REFERENCES ad_zones(id) ON DELETE RESTRICT,
  publisher_id uuid NOT NULL REFERENCES publishers(id) ON DELETE RESTRICT,
  visitor_hash text NOT NULL,
  day date NOT NULL,
  currency char(3) NOT NULL,
  gross_micros bigint NOT NULL CHECK (gross_micros > 0),
  publisher_micros bigint NOT NULL CHECK (publisher_micros >= 0),
  platform_micros bigint NOT NULL CHECK (platform_micros >= 0),
  publisher_share_bps integer NOT NULL CHECK (publisher_share_bps BETWEEN 0 AND 10000),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (campaign_id, visitor_hash, day),
  FOREIGN KEY (campaign_id, visitor_hash, day)
    REFERENCES traffic_landing_visits(campaign_id, visitor_hash, day) ON DELETE RESTRICT,
  CHECK (gross_micros = publisher_micros + platform_micros)
);
CREATE INDEX IF NOT EXISTS idx_traffic_platform_earnings_currency_created
  ON traffic_platform_earnings(currency, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_traffic_platform_earnings_campaign
  ON traffic_platform_earnings(campaign_id, created_at DESC);

DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT DISTINCT grantee, privilege_type FROM information_schema.role_table_grants
    WHERE table_schema='public' AND table_name='traffic_orders'
      AND privilege_type IN ('SELECT','INSERT','UPDATE') AND grantee <> current_user
  LOOP
    EXECUTE format('GRANT %s ON traffic_platform_earnings TO %s',
      r.privilege_type,
      CASE WHEN r.grantee='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r.grantee) END);
  END LOOP;
END $$;
