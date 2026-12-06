BEGIN;

CREATE SCHEMA IF NOT EXISTS pipeline;

-- Persist intent before submitting a paid request. An ambiguous create is never retried automatically.
CREATE TABLE IF NOT EXISTS pipeline.photo_batches (
    batch_key       UUID PRIMARY KEY,
    remote_id       TEXT UNIQUE,
    photo_ids       UUID[] NOT NULL CHECK (cardinality(photo_ids) > 0),
    model           TEXT NOT NULL,
    prompt_version  TEXT NOT NULL,
    state           TEXT NOT NULL CHECK (state IN ('submitting', 'submitted', 'imported', 'rejected')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    imported_at     TIMESTAMPTZ,
    CHECK (state NOT IN ('submitted', 'imported') OR remote_id IS NOT NULL)
);

CREATE UNIQUE INDEX IF NOT EXISTS photo_batches_one_submission
    ON pipeline.photo_batches ((state)) WHERE state = 'submitting';

ALTER TABLE raw.photo_analyses
    ADD COLUMN IF NOT EXISTS batch_key UUID REFERENCES pipeline.photo_batches (batch_key);

CREATE UNIQUE INDEX IF NOT EXISTS photo_analyses_batch_photo
    ON raw.photo_analyses (batch_key, photo_id) WHERE batch_key IS NOT NULL;

CREATE TABLE IF NOT EXISTS marts.generated_skin_summaries (
    summary_key    TEXT PRIMARY KEY,
    observed_on    DATE NOT NULL,
    model          TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    summary        TEXT,
    input_tokens   INTEGER,
    output_tokens  INTEGER,
    cost_usd       NUMERIC(10, 6),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    generated_at   TIMESTAMPTZ
);

COMMIT;
