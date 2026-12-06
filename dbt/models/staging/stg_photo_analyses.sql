with valid_analyses as (
    select a.analysis_id, a.photo_id, p.taken_on, p.angle, a.model, a.prompt_version,
           a.analysed_at, a.response
    from {{ source('raw', 'photo_analyses') }} as a
    join {{ source('raw', 'photos') }} as p using (photo_id)
    where a.is_valid
      and a.response -> 'photo_usable' = 'true'::jsonb
      and jsonb_typeof(a.response -> 'findings') = 'array'
      and jsonb_array_length(
          case when jsonb_typeof(a.response -> 'findings') = 'array'
               then a.response -> 'findings' else '[]'::jsonb end
      ) > 0
), active_version as (
    select model, prompt_version
    from valid_analyses
    order by analysed_at desc, analysis_id desc
    limit 1
)
select distinct on (photo_id) valid_analyses.*
from valid_analyses
join active_version using (model, prompt_version)
order by photo_id, analysed_at desc, analysis_id desc
