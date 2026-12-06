with sensitivities as (
    select distinct coalesce(aliases.ingredient_name, lower(trim(item.value))) as ingredient_name
    from {{ ref('skin_profile_history') }} as profile
    cross join lateral jsonb_array_elements_text(
        case when jsonb_typeof(profile.value) = 'array' then profile.value else '[]'::jsonb end
    ) as item(value)
    left join {{ ref('ingredient_aliases') }} as aliases on lower(trim(item.value)) = aliases.alias
    where profile.trait = 'sensitivities' and profile.trait_source = 'user_stated'
      and profile.valid_to is null and profile.valid_from <= now()
), warnings as (
    select ingredient_name, 'reported_sensitivity' as warning_type,
           'Matches a user-reported sensitivity' as note, null::text as evidence_url
    from sensitivities
    union all
    select ingredient_name, evidence_level, note, source_url
    from {{ ref('ingredient_ratings') }}
)
select ingredients.product_id, products.name as product_name, ingredients.ingredient_name,
       ingredients.label_term, ingredients.lookup_id, ingredients.source as ingredient_source,
       warnings.warning_type, warnings.note, warnings.evidence_url
from {{ ref('stg_product_ingredients') }} as ingredients
join {{ source('raw', 'products') }} as products using (product_id)
join warnings using (ingredient_name)
