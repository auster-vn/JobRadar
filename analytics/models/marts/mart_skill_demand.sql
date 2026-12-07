with monthly as (
    select
        skill,
        date_trunc('month', posted_at) as month,
        count(distinct job_id) as job_count
    from {{ ref('int_job_skills') }}
    where is_active and (expires_at is null or expires_at > current_timestamp)
        and posted_at between current_timestamp - interval '90 days' and current_timestamp
    group by skill, date_trunc('month', posted_at)
), with_trend as (
    select
        *,
        sum(job_count) over (partition by skill) as total_90d,
        lag(job_count) over (partition by skill order by month) as previous_count
    from monthly
)

select
    skill,
    month,
    job_count,
    total_90d,
    dense_rank() over (order by total_90d desc) as demand_rank,
    round((job_count - previous_count)::numeric / nullif(previous_count, 0) * 100, 2)
        as mom_growth_pct
from with_trend
where total_90d >= 3
