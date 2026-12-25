select weekday_number, avg(cast(sales as double)) as sales, sum(revenue) / sum(sales) as average_order
from gold.mart_daily_sales
where is_complete_day
group by weekday_number
order by weekday_number
