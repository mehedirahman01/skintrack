select taken_on as observed_on, angle, condition, model, prompt_version,
       avg(score) as mean_score, count(*) as photo_count
from {{ ref('stg_concern_scores') }}
group by taken_on, angle, condition, model, prompt_version
