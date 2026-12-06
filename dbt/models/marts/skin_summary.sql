-- Text-generation input for the latest observed day, with no numerical severity scores.
with latest as (
    select max(observed_on) as observed_on from {{ ref('daily_skin_state') }}
), visible as (
    select angle, condition
    from {{ ref('daily_skin_state') }}
    join latest using (observed_on)
    where mean_score > 0
), candidates as (
    select distinct visible.condition, evidence.ingredient_name, evidence.note, evidence.source_url
    from visible
    join {{ ref('concern_ingredients') }} as evidence using (condition)
    where not exists (
        select 1
        from {{ ref('skin_profile_history') }} as profile
        cross join lateral jsonb_array_elements_text(
            case when jsonb_typeof(profile.value) = 'array' then profile.value else '[]'::jsonb end
        ) as item(value)
        left join {{ ref('ingredient_aliases') }} as aliases on lower(trim(item.value)) = aliases.alias
        where profile.trait = 'sensitivities' and profile.trait_source = 'user_stated'
          and profile.valid_to is null and profile.valid_from <= now()
          and coalesce(aliases.ingredient_name, lower(trim(item.value))) = evidence.ingredient_name
    )
)
select latest.observed_on,
       coalesce((select jsonb_agg(to_jsonb(visible) order by angle, condition) from visible), '[]'::jsonb)
           as visible_concerns,
       coalesce((select jsonb_agg(jsonb_build_object(
           'angle', angle, 'condition', condition, 'direction', direction,
           'recent_days', recent_days, 'previous_days', previous_days
       ) order by angle, condition)
       from {{ ref('concern_changes') }} as changes where changes.observed_on = latest.observed_on), '[]'::jsonb)
           as recent_changes,
       coalesce((select jsonb_agg(jsonb_build_object(
           'condition', condition, 'product', product_name, 'used_days', used_days, 'comparison_days', comparison_days
       ) order by condition)
       from {{ ref('culprit_ranking') }} where association_rank = 1), '[]'::jsonb) as product_associations,
       coalesce((select jsonb_agg(to_jsonb(candidates) order by condition, ingredient_name)
       from candidates), '[]'::jsonb) as ingredient_candidates,
       coalesce((select jsonb_agg(to_jsonb(warnings) order by product_id, ingredient_name, warning_type)
       from {{ ref('product_warnings') }} as warnings), '[]'::jsonb) as product_warnings,
       coalesce((select jsonb_agg(to_jsonb(conflicts) order by time_of_day, first_product_id, second_product_id)
       from {{ ref('routine_conflicts') }} as conflicts where conflicts.log_date = latest.observed_on), '[]'::jsonb)
           as routine_conflicts
from latest
where latest.observed_on is not null
