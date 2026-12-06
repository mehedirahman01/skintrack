WITH requested AS (
    SELECT :'log_date'::date AS log_date, :'time_of_day' AS time_of_day,
           staging.ingredient_name(:'first_ingredient') AS first_name,
           staging.ingredient_name(:'second_ingredient') AS second_name
), routine AS (
    SELECT logs.product_id, products.name AS product_name,
           terms.lookup_id, terms.ingredient_name, terms.position
    FROM requested
    JOIN raw.routine_logs AS logs USING (log_date, time_of_day)
    JOIN raw.products AS products USING (product_id)
    JOIN staging.product_ingredient_terms AS terms USING (product_id)
), matched AS (
    SELECT DISTINCT ON (routine.ingredient_name, routine.product_id)
           routine.ingredient_name, routine.product_name, routine.lookup_id
    FROM routine CROSS JOIN requested
    WHERE routine.ingredient_name IN (requested.first_name, requested.second_name)
    ORDER BY routine.ingredient_name, routine.product_id, routine.position
)
SELECT requested.log_date, requested.time_of_day,
       CASE
           WHEN requested.time_of_day NOT IN ('am', 'pm') THEN 'Choose am or pm'
           WHEN requested.first_name IS NULL OR requested.second_name IS NULL
             OR requested.first_name = requested.second_name THEN 'Enter two distinct ingredients'
           WHEN NOT EXISTS (SELECT 1 FROM routine) THEN 'No products logged for this session'
           WHEN evidence.first_products IS NOT NULL AND evidence.second_products IS NOT NULL
               THEN 'Both ingredients found'
           WHEN EXISTS (SELECT 1 FROM routine WHERE lookup_id IS NULL)
               THEN 'Pair not found; some products have no saved ingredient list'
           ELSE 'Pair not found in saved lists'
       END AS result,
       evidence.first_products,
       evidence.second_products
FROM requested
CROSS JOIN LATERAL (
    SELECT string_agg(product_name || ' (lookup ' || lookup_id || ')', ', ' ORDER BY product_name)
               FILTER (WHERE ingredient_name = requested.first_name) AS first_products,
           string_agg(product_name || ' (lookup ' || lookup_id || ')', ', ' ORDER BY product_name)
               FILTER (WHERE ingredient_name = requested.second_name) AS second_products
    FROM matched
) AS evidence;
