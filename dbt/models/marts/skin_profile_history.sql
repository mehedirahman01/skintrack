with daily_estimates as (
    select distinct on (taken_on) taken_on, response ->> 'skin_type_estimate' as skin_type
    from {{ ref('stg_photo_analyses') }}
    where angle = 'front'
      and response ->> 'skin_type_estimate' in ('oily', 'dry', 'combination', 'normal')
    order by taken_on, analysed_at desc, analysis_id desc
), first_observation as (
    select min(taken_on) as first_day from daily_estimates
), automated_events as (
    select 'skin_type' as trait, to_jsonb(estimate.skin_type) as value,
           anchor.taken_on::timestamp at time zone 'UTC' as valid_from,
           case when anchor.taken_on < first_day + 7 then 'ai_baseline' else 'learned' end as trait_source,
           0::bigint as event_id
    from daily_estimates as anchor
    cross join first_observation
    cross join lateral (
        select mode() within group (order by skin_type) as skin_type
        from daily_estimates as history
        where history.taken_on between greatest(
            first_day, anchor.taken_on - case when anchor.taken_on < first_day + 7 then 6 else 29 end
        ) and anchor.taken_on
        having count(*) >= 5
    ) as estimate
), explicit_events as (
    select trait.key as trait, trait.value, event.created_at as valid_from,
           case when event.source = 'user' then 'user_stated' else 'ai_baseline' end as trait_source,
           event.event_id
    from {{ source('raw', 'skin_profile_events') }} as event
    cross join lateral jsonb_each(
        case when jsonb_typeof(event.profile) = 'object' then event.profile else '{}'::jsonb end
    ) as trait
    where event.source = 'user' or trait.key = 'skin_type'
), events as (
    select * from automated_events
    union all
    select * from explicit_events
), eligible as (
    select distinct on (trait, valid_from) events.*
    from events
    where trait_source = 'user_stated' or not exists (
        select 1 from explicit_events as corrections
        where corrections.trait = events.trait
          and corrections.trait_source = 'user_stated'
          and corrections.valid_from <= events.valid_from
    )
    order by trait, valid_from, event_id desc
), change_candidates as (
    select *, lag(value) over by_trait as prior_value, lag(trait_source) over by_trait as prior_source
    from eligible
    window by_trait as (partition by trait order by valid_from)
)
select trait, value, trait_source, valid_from,
       lead(valid_from) over (partition by trait order by valid_from) as valid_to
from change_candidates
where value is distinct from prior_value or trait_source is distinct from prior_source
