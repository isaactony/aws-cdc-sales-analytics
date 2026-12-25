select date_day, metric, actual, expected, is_anomaly
from gold.mart_anomalies
where has_enough_history
order by date_day
