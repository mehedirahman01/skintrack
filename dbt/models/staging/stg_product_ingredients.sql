with standardized as (
    select terms.product_id, terms.lookup_id, terms.source, terms.source_url,
           terms.label_term, terms.position,
           coalesce(aliases.ingredient_name, terms.ingredient_name) as ingredient_name
    from {{ source('day3', 'product_ingredient_terms') }} as terms
    left join {{ ref('ingredient_aliases') }} as aliases
        on lower(trim(terms.label_term)) = aliases.alias
    where terms.ingredient_name is not null
)
select distinct on (product_id, ingredient_name)
       product_id, ingredient_name, label_term, lookup_id, source, source_url
from standardized
order by product_id, ingredient_name, position
