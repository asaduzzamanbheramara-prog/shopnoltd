\connect ads
-- Add explicit visit targets so each currency has transparent, exact per-visit pricing.
ALTER TABLE website_traffic_campaigns ADD COLUMN IF NOT EXISTS requested_visits bigint;
UPDATE website_traffic_campaigns SET requested_visits = budget_minor WHERE requested_visits IS NULL;
ALTER TABLE website_traffic_campaigns ALTER COLUMN requested_visits SET NOT NULL;
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.website_traffic_campaigns'::regclass AND conname='website_traffic_campaigns_visit_pricing_check') THEN
    ALTER TABLE website_traffic_campaigns ADD CONSTRAINT website_traffic_campaigns_visit_pricing_check CHECK (requested_visits > 0 AND requested_visits <= budget_minor AND budget_minor % requested_visits = 0);
  END IF;
END $$;
CREATE INDEX IF NOT EXISTS idx_traffic_orders_status_created ON traffic_orders(status, created_at);
