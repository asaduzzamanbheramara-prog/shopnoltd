-- Consent-based, manually submitted omnichannel leads.
-- No URL fetching, social scraping, or outbound messaging is performed by this schema/API.
SELECT 'CREATE DATABASE social' WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'social') \gexec
\connect social

CREATE TABLE IF NOT EXISTS omnichannel_leads (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tenant_id VARCHAR(64) NOT NULL DEFAULT 'default',
  owner_user_id VARCHAR(255) NOT NULL,
  lead_name VARCHAR(200) NOT NULL,
  contact_email VARCHAR(320),
  contact_phone VARCHAR(64),
  service_category VARCHAR(40) NOT NULL
    CHECK (service_category IN ('interior_design','data_management','software_services','other')),
  source_url TEXT,
  source_platform VARCHAR(40),
  evidence_summary VARCHAR(2000),
  notes VARCHAR(4000),
  source_attested BOOLEAN NOT NULL DEFAULT FALSE,
  contact_permission BOOLEAN NOT NULL DEFAULT FALSE,
  status VARCHAR(24) NOT NULL DEFAULT 'new'
    CHECK (status IN ('new','reviewed','contacted','replied','qualified','quoted','won','lost')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_omnichannel_leads_owner_status_created
  ON omnichannel_leads (tenant_id, owner_user_id, status, created_at DESC);

GRANT SELECT, INSERT, UPDATE ON omnichannel_leads TO shopno;
REVOKE DELETE ON omnichannel_leads FROM shopno;
