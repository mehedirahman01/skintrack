select analysis.photo_id, analysis.analysis_id, analysis.taken_on, analysis.angle,
       analysis.model, analysis.prompt_version, finding ->> 'condition' as condition,
       case when finding ->> 'score' ~ '^[0-5]$'
            then (finding ->> 'score')::integer end as score,
       finding ->> 'confidence' as confidence,
       finding -> 'areas' as areas,
       finding ->> 'note' as note
from {{ ref('stg_photo_analyses') }} as analysis
cross join lateral jsonb_array_elements(response -> 'findings') as items(finding)
