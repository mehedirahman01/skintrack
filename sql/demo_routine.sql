BEGIN;

-- Save the example product once, even if you run this script again.
INSERT INTO raw.products (brand, name)
VALUES ('SkinTrack Demo', 'Gentle Cleanser')
ON CONFLICT (name, brand) DO NOTHING;

-- Look up the generated ID and use it to record today's morning use.
INSERT INTO raw.routine_logs (log_date, time_of_day, product_id)
SELECT CURRENT_DATE, 'am', product_id
FROM raw.products
WHERE brand = 'SkinTrack Demo' AND name = 'Gentle Cleanser'
ON CONFLICT (log_date, time_of_day, product_id) DO NOTHING;

-- Join the routine log to the product to show what was used and when.
SELECT products.brand, products.name, logs.log_date, logs.time_of_day
FROM raw.routine_logs AS logs
JOIN raw.products AS products USING (product_id)
WHERE products.brand = 'SkinTrack Demo' AND products.name = 'Gentle Cleanser'
  AND logs.log_date = CURRENT_DATE AND logs.time_of_day = 'am';

COMMIT;
