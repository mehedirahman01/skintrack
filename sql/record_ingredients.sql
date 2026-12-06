BEGIN;

-- Resolve the product and lock its row while checking for a saved copy.
-- With ON_ERROR_STOP, \gset stops if the product is missing or the list is blank.
SELECT product_id
FROM raw.products
WHERE product_id = :'product_id'::integer AND btrim(:'ingredients') <> ''
FOR UPDATE
\gset

-- Keep the label text as entered, along with how it was obtained.
INSERT INTO raw.ingredient_lookups (product_id, source, found, ingredients_text)
SELECT :'product_id'::integer, 'manual', true, :'ingredients'
WHERE NOT EXISTS (
    SELECT 1
    FROM raw.ingredient_lookups
    WHERE product_id = :'product_id'::integer AND source = 'manual' AND found
      AND ingredients_text = :'ingredients'
);

SELECT lookup_id, product_id, source, ingredients_text
FROM raw.ingredient_lookups
WHERE product_id = :'product_id'::integer AND source = 'manual' AND found
  AND ingredients_text = :'ingredients'
ORDER BY lookup_id DESC
LIMIT 1;

COMMIT;
