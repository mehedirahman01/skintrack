with ordered as (
    select *, lead(valid_from) over (partition by trait order by valid_from) as next_start
    from {{ ref('skin_profile_history') }}
)
select *
from ordered
where valid_to is distinct from next_start
   or valid_to <= valid_from
   or (trait = 'sensitivities' and trait_source <> 'user_stated')
