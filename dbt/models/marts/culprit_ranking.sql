-- Compare next-day score changes on logged days with and without each product.
-- Missing routine days are excluded from both groups.
with daily_use as (
    select distinct log_date, product_id from {{ source('raw', 'routine_logs') }}
), logged_days as (
    select distinct log_date from daily_use
), next_day_changes as (
    select logged_days.log_date, before.condition, after.mean_score - before.mean_score as change
    from logged_days
    join {{ ref('daily_skin_state') }} as before
        on before.observed_on = logged_days.log_date and before.angle = 'front'
    join {{ ref('daily_skin_state') }} as after
        on after.observed_on = before.observed_on + 1 and after.angle = before.angle
        and after.condition = before.condition
    where logged_days.log_date >= (select max(observed_on) - 60 from {{ ref('daily_skin_state') }})
), comparisons as (
    select products.product_id, products.name as product_name, changes.condition,
           count(*) filter (where used.product_id is not null) as used_days,
           count(*) filter (where used.product_id is null) as comparison_days,
           avg(changes.change) filter (where used.product_id is not null)
               - avg(changes.change) filter (where used.product_id is null) as difference
    from {{ source('raw', 'products') }} as products
    cross join next_day_changes as changes
    left join daily_use as used
        on used.log_date = changes.log_date and used.product_id = products.product_id
    group by products.product_id, products.name, changes.condition
)
select product_id, product_name, condition, used_days, comparison_days, difference,
       row_number() over (partition by condition order by difference desc, product_id) as association_rank
from comparisons
where used_days >= 3 and comparison_days >= 3 and difference > 0
