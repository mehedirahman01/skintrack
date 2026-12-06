WITH target AS (
    SELECT :'product_id'::integer AS product_id,
           staging.ingredient_name(:'sensitivity') AS standard_name
)
SELECT products.name AS product,
       target.standard_name AS sensitivity,
       CASE
           WHEN target.standard_name IS NULL THEN 'Enter an ingredient to check'
           WHEN products.product_id IS NULL THEN 'Product not found'
           WHEN saved.lookup_id IS NULL THEN 'No saved ingredient list'
           WHEN saved.ingredient_name IS DISTINCT FROM target.standard_name THEN 'No exact label match found'
           ELSE 'Sensitivity match'
       END AS result,
       CASE WHEN saved.ingredient_name = target.standard_name THEN saved.label_term END AS matched_label_term,
       saved.lookup_id,
       saved.source,
       saved.source_url
FROM target
LEFT JOIN raw.products AS products USING (product_id)
LEFT JOIN LATERAL (
    SELECT lookup_id, source, source_url, label_term, ingredient_name
    FROM staging.product_ingredient_terms
    WHERE product_id = products.product_id
    ORDER BY (ingredient_name = target.standard_name) DESC NULLS LAST, position
    LIMIT 1
) AS saved ON true;
