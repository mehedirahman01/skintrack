select 'photo concern' as grain, photo_id::text as entity, condition
from {{ ref('stg_concern_scores') }}
group by photo_id, condition
having count(*) > 1

union all

select 'product ingredient', product_id::text, ingredient_name
from {{ ref('stg_product_ingredients') }}
group by product_id, ingredient_name
having count(*) > 1
