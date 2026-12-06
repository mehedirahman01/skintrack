with windows as (
    select anchor.observed_on, anchor.angle, anchor.condition, anchor.model, anchor.prompt_version,
           avg(history.mean_score) filter (where history.observed_on >= anchor.observed_on - 6) as recent_mean,
           avg(history.mean_score) filter (where history.observed_on < anchor.observed_on - 6) as previous_mean,
           count(*) filter (where history.observed_on >= anchor.observed_on - 6) as recent_days,
           count(*) filter (where history.observed_on < anchor.observed_on - 6) as previous_days
    from {{ ref('daily_skin_state') }} as anchor
    join {{ ref('daily_skin_state') }} as history
      on history.angle = anchor.angle and history.condition = anchor.condition
      and history.observed_on between anchor.observed_on - 13 and anchor.observed_on
    group by anchor.observed_on, anchor.angle, anchor.condition, anchor.model, anchor.prompt_version
)
select *,
       case when recent_days >= 2 and previous_days >= 2
            then recent_mean - previous_mean end as score_change,
       case
           when recent_days < 2 or previous_days < 2 then 'insufficient_data'
           when recent_mean - previous_mean >= 0.5 then 'worsened'
           when previous_mean - recent_mean >= 0.5 then 'improved'
           else 'steady'
       end as direction
from windows
