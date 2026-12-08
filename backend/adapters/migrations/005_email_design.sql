BEGIN IMMEDIATE;
ALTER TABLE alert_emails ADD COLUMN facts_json TEXT CHECK (facts_json IS NULL OR json_valid(facts_json));
ALTER TABLE alert_emails ADD COLUMN html_body TEXT;
ALTER TABLE alert_emails ADD COLUMN enrichment_json TEXT CHECK (enrichment_json IS NULL OR json_valid(enrichment_json));
PRAGMA user_version=5;
COMMIT;
