-- Raw layer: data exactly as it arrived. Rows are only added, never edited,
-- so dbt can always rebuild the cleaned layers from here.
-- Design notes: docs/03_data_model.md

-- One row per uploaded selfie. The image itself lives in object storage.
CREATE TABLE IF NOT EXISTS raw.photos (
    photo_id     UUID PRIMARY KEY,
    taken_on     DATE        NOT NULL,
    angle        TEXT        NOT NULL DEFAULT 'front'
                 CHECK (angle IN ('front', 'left', 'right')),
    object_key   TEXT        NOT NULL UNIQUE,  -- e.g. photos/date=2026-12-06/<photo_id>.jpg
    file_bytes   INTEGER,
    sha256       TEXT UNIQUE,                  -- fingerprint of the file: same photo = same hash
    original_filename TEXT,
    uploaded_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Everything the AI said about a photo, exactly as it said it.
-- A new prompt or model gives a new row, so old and new analyses can be compared.
CREATE TABLE IF NOT EXISTS raw.photo_analyses (
    analysis_id     BIGSERIAL   PRIMARY KEY,
    photo_id        UUID        NOT NULL REFERENCES raw.photos (photo_id),
    prompt_version  TEXT        NOT NULL,      -- e.g. 'v1'
    model           TEXT        NOT NULL,
    response        JSONB,                     -- {"texture": {"score": 3, "note": "..."}, ...}
    is_valid        BOOLEAN     NOT NULL,      -- did the answer match the fixed format?
    error           TEXT,                      -- why not, if it didn't
    input_tokens    INTEGER,
    output_tokens   INTEGER,
    cost_usd        NUMERIC(10, 6),
    analysed_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Skin profile changes as events: an AI suggestion, or my correction of it.
-- dbt turns these into a versioned profile (valid_from / valid_to), day 4.
CREATE TABLE IF NOT EXISTS raw.skin_profile_events (
    event_id        BIGSERIAL   PRIMARY KEY,
    source          TEXT        NOT NULL CHECK (source IN ('ai', 'user')),
    profile         JSONB       NOT NULL,      -- {"skin_type": "combination", "concerns": [...], ...}
    based_on_photos UUID[],                    -- which photos the AI looked at
    prompt_version  TEXT,                      -- AI events only
    model           TEXT,                      -- AI events only
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- My answers to the AI's few quick questions.
CREATE TABLE IF NOT EXISTS raw.profile_answers (
    answer_id     BIGSERIAL   PRIMARY KEY,
    question_key  TEXT        NOT NULL,        -- e.g. 'recent_breakouts'
    question      TEXT        NOT NULL,        -- the wording I was shown
    answer        TEXT        NOT NULL,
    answered_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Products I use. The ingredients live in raw.ingredient_lookups.
CREATE TABLE IF NOT EXISTS raw.products (
    product_id   SERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    brand        TEXT,
    barcode      TEXT,
    added_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (name, brand)
);

-- Every attempt to find a product's ingredient list, and where it came from.
-- dbt picks the most trustworthy successful one per product.
CREATE TABLE IF NOT EXISTS raw.ingredient_lookups (
    lookup_id         BIGSERIAL   PRIMARY KEY,
    product_id        INTEGER     NOT NULL REFERENCES raw.products (product_id),
    source            TEXT        NOT NULL
                      CHECK (source IN ('open_beauty_facts', 'web_search', 'label_photo', 'manual')),
    found             BOOLEAN     NOT NULL,
    ingredients_text  TEXT,                    -- the list as found, e.g. 'Aqua, Glycerin, ...'
    source_url        TEXT,                    -- web results
    label_object_key  TEXT,                    -- label photos, stored in object storage
    confidence        TEXT        CHECK (confidence IN ('high', 'medium', 'low')),
    raw_response      JSONB,                   -- full API or AI answer, for debugging
    looked_up_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Which products I used, on which day, morning or evening.
-- Morning vs evening matters for clash rules (e.g. vitamin C AM, retinol PM is fine).
CREATE TABLE IF NOT EXISTS raw.routine_logs (
    log_date     DATE        NOT NULL,
    time_of_day  TEXT        NOT NULL CHECK (time_of_day IN ('am', 'pm')),
    product_id   INTEGER     NOT NULL REFERENCES raw.products (product_id),
    logged_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (log_date, time_of_day, product_id)
);

-- Written by the day 1 hello-world DAG to prove the pipeline works end to end.
CREATE TABLE IF NOT EXISTS raw.pipeline_heartbeats (
    run_id      TEXT PRIMARY KEY,
    object_key  TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
