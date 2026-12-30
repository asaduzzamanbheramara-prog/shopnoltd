\\connect ads
-- Destination-side verified visits. Publisher click-throughs remain in traffic_visits.
CREATE TABLE IF NOT EXISTS traffic_landing_visits (
  campaign_id uuid NOT NULL REFERENCES traffic_orders(campaign_id) ON DELETE RESTRICT,
  zone_id uuid NOT NULL REFERENCES ad_zones(id) ON DELETE RESTRICT,
  visitor_hash text NOT NULL,
  click_token_hash text NOT NULL UNIQUE,
  day date NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (campaign_id, visitor_hash, day)
);
CREATE INDEX IF NOT EXISTS idx_traffic_landing_visits_campaign_day
  ON traffic_landing_visits(campaign_id, day);

DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT DISTINCT grantee, privilege_type FROM information_schema.role_table_grants
    WHERE table_schema='public' AND table_name='traffic_orders'
      AND privilege_type IN ('SELECT','INSERT','UPDATE') AND grantee <> current_user
  LOOP
    EXECUTE format('GRANT %s ON traffic_landing_visits TO %s',
      r.privilege_type,
      CASE WHEN r.grantee='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r.grantee) END);
  END LOOP;
END $$;
