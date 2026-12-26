\connect ads
CREATE TABLE IF NOT EXISTS traffic_orders (
  campaign_id uuid PRIMARY KEY REFERENCES website_traffic_campaigns(id) ON DELETE RESTRICT,
  visits_target bigint NOT NULL CHECK (visits_target > 0),
  visits_delivered bigint NOT NULL DEFAULT 0 CHECK (visits_delivered >= 0 AND visits_delivered <= visits_target),
  price_minor bigint NOT NULL CHECK (price_minor > 0),
  currency char(3) NOT NULL,
  payment_id text,
  status text NOT NULL DEFAULT 'paying' CHECK (status IN ('paying','running','paused','completed')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS traffic_visits (
  campaign_id uuid NOT NULL REFERENCES traffic_orders(campaign_id),
  zone_id uuid NOT NULL REFERENCES ad_zones(id),
  visitor_hash text NOT NULL,
  day date NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (campaign_id, visitor_hash, day)
);

DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT DISTINCT grantee, privilege_type FROM information_schema.role_table_grants
    WHERE table_schema='public' AND table_name='website_traffic_campaigns'
      AND privilege_type IN ('SELECT','INSERT','UPDATE') AND grantee <> current_user
  LOOP
    EXECUTE format('GRANT %s ON traffic_orders, traffic_visits TO %s', r.privilege_type,
      CASE WHEN r.grantee='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r.grantee) END);
  END LOOP;
END $$;
