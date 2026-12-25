select
    months_since_first,
    cast(sum(active_customers) as double) / sum(cohort_size) as retention
from gold.mart_cohort_retention
where is_true_first_purchase and is_complete_month and months_since_first between 1 and 12
group by months_since_first
order by months_since_first
