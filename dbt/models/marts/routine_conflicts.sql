with routine_ingredients as (
    select logs.log_date, logs.time_of_day, logs.product_id, products.name as product_name,
           ingredients.ingredient_name, ingredients.lookup_id
    from {{ source('raw', 'routine_logs') }} as logs
    join {{ source('raw', 'products') }} as products using (product_id)
    join {{ ref('stg_product_ingredients') }} as ingredients using (product_id)
)
select first.log_date, first.time_of_day,
       first.product_id as first_product_id, first.product_name as first_product_name,
       first.ingredient_name as first_ingredient, first.lookup_id as first_lookup_id,
       second.product_id as second_product_id, second.product_name as second_product_name,
       second.ingredient_name as second_ingredient, second.lookup_id as second_lookup_id,
       rules.note, rules.source_url
from {{ ref('ingredient_conflicts') }} as rules
join routine_ingredients as first on first.ingredient_name = rules.first_ingredient
join routine_ingredients as second
    on second.ingredient_name = rules.second_ingredient
    and second.log_date = first.log_date and second.time_of_day = first.time_of_day
    and second.product_id <> first.product_id
where rules.scope = 'same_session'
