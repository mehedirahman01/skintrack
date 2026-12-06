BEGIN;

CREATE OR REPLACE FUNCTION staging.ingredient_name(label_term TEXT)
RETURNS TEXT
LANGUAGE SQL IMMUTABLE STRICT
AS $$
    SELECT CASE normalized
        WHEN 'aqua' THEN 'water'
        WHEN 'glycerol' THEN 'glycerin'
        ELSE normalized
    END
    FROM (
        SELECT NULLIF(lower(btrim(regexp_replace(label_term, '[[:space:]]+', ' ', 'g'))), '') AS normalized
    ) AS cleaned;
$$;

CREATE OR REPLACE VIEW staging.product_ingredient_terms AS
SELECT products.product_id, saved.lookup_id, saved.source, saved.source_url,
       btrim(parts.label_term) AS label_term,
       staging.ingredient_name(parts.label_term) AS ingredient_name,
       parts.position, saved.ingredients_text
FROM raw.products AS products
LEFT JOIN LATERAL (
    SELECT lookup_id, source, source_url, ingredients_text
    FROM raw.ingredient_lookups
    WHERE product_id = products.product_id AND found AND btrim(ingredients_text) <> ''
      AND (
          source IN ('manual', 'label_photo', 'web_search')
          OR (
              source = 'open_beauty_facts'
              AND source_url = 'https://world.openbeautyfacts.org/api/v2/product/'
                               || products.barcode || '.json'
          )
      )
    ORDER BY CASE source
        WHEN 'manual' THEN 1
        WHEN 'label_photo' THEN 2
        WHEN 'open_beauty_facts' THEN 3
        ELSE 4
    END, lookup_id DESC
    LIMIT 1
) AS saved ON true
LEFT JOIN LATERAL regexp_split_to_table(saved.ingredients_text, '[,;]')
    WITH ORDINALITY AS parts(label_term, position) ON true;

COMMIT;
