-- Day 2: record how many tokens each analysis used and what it cost.
-- Files in sql/init only run on a brand-new database, so changes to an existing
-- database go in numbered migration files like this one, applied once:
--   docker compose exec -T postgres psql -U skintrack -d skintrack < sql/migrations/001_photo_analyses_usage.sql
ALTER TABLE raw.photo_analyses ADD COLUMN IF NOT EXISTS input_tokens  INTEGER;
ALTER TABLE raw.photo_analyses ADD COLUMN IF NOT EXISTS output_tokens INTEGER;
ALTER TABLE raw.photo_analyses ADD COLUMN IF NOT EXISTS cost_usd      NUMERIC(10, 6);

-- Photos are identified by their content, so the same file is never stored twice.
ALTER TABLE raw.photos ADD COLUMN IF NOT EXISTS sha256 TEXT UNIQUE;
ALTER TABLE raw.photos ADD COLUMN IF NOT EXISTS original_filename TEXT;
