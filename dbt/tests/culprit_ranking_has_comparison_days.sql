select *
from {{ ref('culprit_ranking') }}
where used_days < 3 or comparison_days < 3 or difference <= 0
