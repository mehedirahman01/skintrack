-- Load only into a separate demonstration database. No image objects are needed.
BEGIN;

DO $$
BEGIN
    IF current_database() !~ '^skintrack_day4_[a-z0-9_]+$' THEN
        RAISE EXCEPTION 'Use a separate skintrack_day4_* database for synthetic history';
    END IF;
END
$$;

-- A previous complete load can be reused without duplicating raw rows.
SELECT pg_advisory_xact_lock(hashtext('skintrack.synthetic_fixture')::bigint);
SELECT EXISTS (
    SELECT 1 FROM raw.photos WHERE photo_id = md5('day4-demo-0')::uuid
) AS fixture_loaded \gset
\if :fixture_loaded
    \echo Reusing the saved synthetic history.
    ROLLBACK;
    \quit
\endif

INSERT INTO raw.products (brand, name)
VALUES ('Day 4 Demo', 'Daily Cleanser'), ('Day 4 Demo', 'Demo Serum'),
       ('Day 4 Demo', 'Example BPO'), ('Day 4 Demo', 'Example Retinoid');

INSERT INTO raw.ingredient_lookups (product_id, source, found, ingredients_text)
SELECT product_id, 'manual', true,
       CASE name
           WHEN 'Daily Cleanser' THEN 'Aqua, Glycerin'
           WHEN 'Demo Serum' THEN 'Nicotinamide, Isopropyl Myristate'
           WHEN 'Example BPO' THEN 'Benzoyl Peroxide'
           ELSE 'Tretinoin'
       END
FROM raw.products WHERE brand = 'Day 4 Demo';

INSERT INTO raw.routine_logs (log_date, time_of_day, product_id)
SELECT date '2026-01-01' + day_number, 'am', product_id
FROM generate_series(0, 59) AS days(day_number)
CROSS JOIN raw.products
WHERE brand = 'Day 4 Demo'
  AND (name = 'Daily Cleanser' OR (name = 'Demo Serum' AND day_number % 2 = 0));

-- An invented same-session example exercises the compatibility review model.
INSERT INTO raw.routine_logs (log_date, time_of_day, product_id)
SELECT date '2026-03-01', 'pm', product_id FROM raw.products
WHERE brand = 'Day 4 Demo' AND name IN ('Example BPO', 'Example Retinoid');

INSERT INTO raw.photos (photo_id, taken_on, object_key)
SELECT md5('day4-demo-' || day_number)::uuid,
       date '2026-01-01' + day_number, 'synthetic/no-image/' || day_number
FROM generate_series(0, 59) AS days(day_number);

INSERT INTO raw.photo_analyses
    (photo_id, prompt_version, model, response, is_valid, analysed_at)
SELECT md5('day4-demo-' || day_number)::uuid, 'v1', 'synthetic-demo',
       jsonb_build_object(
           'photo_usable', true,
           'skin_type_estimate', case when day_number < 30 then 'combination' else 'oily' end,
           'findings', jsonb_build_array(
               jsonb_build_object('condition', 'oiliness', 'score',
                   1 + day_number % 2 + case when day_number >= 53 then 1 else 0 end,
                   'confidence', 'medium', 'areas', '["nose"]'::jsonb, 'note', 'Synthetic observation'),
               jsonb_build_object('condition', 'uneven_texture', 'score', 2,
                   'confidence', 'medium', 'areas', '["left_cheek"]'::jsonb, 'note', 'Synthetic observation')
           )
       ),
       true, (date '2026-01-01' + day_number)::timestamp at time zone 'UTC'
FROM generate_series(0, 59) AS days(day_number);

INSERT INTO raw.skin_profile_events (source, profile, created_at)
VALUES ('user', '{"sensitivities":["glycerol"]}', '2026-01-13T10:00:00Z'),
       ('user', '{"skin_type":"normal"}', '2026-02-25T10:00:00Z');

COMMIT;
