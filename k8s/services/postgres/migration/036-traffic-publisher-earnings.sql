\connect ads
-- Publisher earnings use 1/10,000 of a minor currency unit. This preserves
-- revenue-share fractions (for example 70% of a one-cent visit) without loss.
ALTER TABLE traffic_landing_visits
  ADD COLUMN IF NOT EXISTS country char(2) NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_traffic_landing_visits_country_created
  ON traffic_landing_visits(country, created_at DESC);

ALTER TABLE traffic_orders
  ADD COLUMN IF NOT EXISTS refund_payment_id uuid;
ALTER TABLE traffic_orders DROP CONSTRAINT IF EXISTS traffic_orders_status_check;
ALTER TABLE traffic_orders ADD CONSTRAINT traffic_orders_status_check
  CHECK (status IN ('paying','running','paused','completed','cancelled'));

-- Aggregate consent-free, privacy-minimized inventory supply signals from
-- eligible publisher tag requests. These are supply estimates, never billable visits.
CREATE TABLE IF NOT EXISTS traffic_publisher_supply (
  zone_id uuid NOT NULL REFERENCES ad_zones(id) ON DELETE RESTRICT,
  country char(2) NOT NULL,
  day date NOT NULL,
  request_count bigint NOT NULL DEFAULT 0 CHECK (request_count >= 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (zone_id, country, day)
);
CREATE INDEX IF NOT EXISTS idx_traffic_publisher_supply_country_day
  ON traffic_publisher_supply(country, day);

CREATE TABLE IF NOT EXISTS traffic_publisher_payouts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  publisher_id uuid NOT NULL REFERENCES publishers(id) ON DELETE RESTRICT,
  currency char(3) NOT NULL,
  amount_micros bigint NOT NULL CHECK (amount_micros > 0),
  idempotency_key varchar(128) NOT NULL UNIQUE,
  payment_id uuid,
  status varchar(16) NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','settled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  settled_at timestamptz
);
ALTER TABLE traffic_publisher_payouts
  ADD COLUMN IF NOT EXISTS processing_at timestamptz;
ALTER TABLE traffic_publisher_payouts DROP CONSTRAINT IF EXISTS traffic_publisher_payouts_status_check;
ALTER TABLE traffic_publisher_payouts ADD CONSTRAINT traffic_publisher_payouts_status_check
  CHECK (status IN ('pending','processing','settled'));
CREATE INDEX IF NOT EXISTS idx_traffic_publisher_payouts_owner_status
  ON traffic_publisher_payouts(publisher_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS traffic_publisher_earnings (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  campaign_id uuid NOT NULL REFERENCES traffic_orders(campaign_id) ON DELETE RESTRICT,
  zone_id uuid NOT NULL REFERENCES ad_zones(id) ON DELETE RESTRICT,
  publisher_id uuid NOT NULL REFERENCES publishers(id) ON DELETE RESTRICT,
  visitor_hash text NOT NULL,
  day date NOT NULL,
  currency char(3) NOT NULL,
  amount_micros bigint NOT NULL CHECK (amount_micros > 0),
  payout_id uuid REFERENCES traffic_publisher_payouts(id) ON DELETE RESTRICT,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (campaign_id, visitor_hash, day)
);
CREATE INDEX IF NOT EXISTS idx_traffic_publisher_earnings_unpaid
  ON traffic_publisher_earnings(currency, publisher_id, created_at)
  WHERE payout_id IS NULL;
CREATE INDEX IF NOT EXISTS idx_traffic_publisher_earnings_payout
  ON traffic_publisher_earnings(payout_id);

DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT DISTINCT grantee, privilege_type FROM information_schema.role_table_grants
    WHERE table_schema='public' AND table_name='traffic_orders'
      AND privilege_type IN ('SELECT','INSERT','UPDATE') AND grantee <> current_user
  LOOP
    EXECUTE format('GRANT %s ON traffic_publisher_supply, traffic_publisher_payouts, traffic_publisher_earnings TO %s',
      r.privilege_type,
      CASE WHEN r.grantee='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r.grantee) END);
  END LOOP;
END $$;
