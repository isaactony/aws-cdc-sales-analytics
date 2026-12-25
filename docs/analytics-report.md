# Analytics report

**Local results.** The shop is invented, and these numbers come from the fixed backfill, 25 June 2025 to 24 December 2026. Anybody who runs `make backfill load dbt report` gets the same ones. They show that the pipeline and the models work. They say nothing about a real market.

Revenue means money charged for paid orders, delivery included. Money is in Kenyan shillings.

## 1. When do people buy, and what?

**Question.** Which hours, days and categories bring in the money?

![Paid orders by hour, Nairobi time](images/report/1.png)

*Paid orders by hour, Nairobi time*

**Finding.** 36.2% of paid orders come between 18:00 and 22:00. Saturday is the busiest day with 123 paid orders on average, and Tuesday the quietest with 89. The average order barely moves between days, from KES 7,818 to KES 8,076. Electronics and Phones & Accessories make up 67.6% of goods sold.

**What to do.** Put support staff, deliveries and stock checks where the orders are, on Friday and Saturday evenings. Aim promotions at quiet days, since they need more orders and not bigger ones.

<details><summary>SQL</summary>

```sql
select category, sum(item_revenue) as item_revenue
from gold.mart_category_sales
group by category
order by item_revenue desc
```

```sql
select order_hour, count(*) as sales, sum(revenue) as revenue
from gold.fct_orders
where is_sale
group by order_hour
order by order_hour
```

```sql
select weekday_number, avg(cast(sales as double)) as sales, sum(revenue) / sum(sales) as average_order
from gold.mart_daily_sales
where is_complete_day
group by weekday_number
order by weekday_number
```

</details>

## 2. Where do we lose people at checkout?

**Question.** How many orders die at payment, by which method, and what are they worth?

![Revenue lost to failed payments, KES, by the method of the last try](images/report/2.png)

*Revenue lost to failed payments, KES, by the method of the last try*

**Finding.** 94.3% of orders placed get paid. Failed payments lost 1,718 orders worth KES 14.1M. Card fails most often, at 12.3% of tries. M-Pesa loses the most money, KES 6.8M, because it carries 63.6% of all tries.

**What to do.** Fix Card first, because each try there is about 2 times as likely to fail. Offer another method straight after a failure.

<details><summary>SQL</summary>

```sql
select
    sum(placed) as placed,
    sum(tried_to_pay) as tried_to_pay,
    sum(paid) as paid,
    sum(delivered) as delivered
from gold.mart_checkout_funnel
```

```sql
select
    method,
    sum(attempts) as attempts,
    cast(sum(failures) as double) / sum(attempts) as failure_rate,
    sum(lost_orders) as lost_orders,
    sum(lost_revenue) as lost_revenue
from gold.mart_payment_failures
group by method
order by lost_revenue desc
```

</details>

## 3. Do customers come back?

**Question.** What share of first-time buyers buy again, and how fast does that fade?

![Share of first-time buyers who bought again in each later month](images/report/3.png)

*Share of first-time buyers who bought again in each later month*

**Finding.** 37.2% of new buyers buy again the month after their first order. By month 6 it is 19.0% and by month 12 10.1%. Over all history 69.6% of 11,476 buyers bought more than once. Buyers from the first month are left out, because some had surely bought before our history starts.

**What to do.** Spend on the second order in the first month, when a customer is most likely to say yes.

<details><summary>SQL</summary>

```sql
select
    count(*) as buyers,
    sum(case when purchases > 1 then 1 else 0 end) as repeat_buyers
from gold.mart_customer_segments
```

```sql
select
    months_since_first,
    cast(sum(active_customers) as double) / sum(cohort_size) as retention
from gold.mart_cohort_retention
where is_true_first_purchase and is_complete_month and months_since_first between 1 and 12
group by months_since_first
order by months_since_first
```

</details>

## 4. Which customers matter most?

**Question.** How do recency, frequency and money split the customer base?

![Net revenue by segment, KES](images/report/4.png)

*Net revenue by segment, KES*

**Finding.** Champions are 16.0% of buyers and 41.5% of net revenue. Another 1,000 big buyers, worth KES 74.0M so far, last ordered 329 days ago on average.

**What to do.** Call or message first. They were worth a lot and have gone quiet. A list of 1,000 people is short enough to work through.

<details><summary>SQL</summary>

```sql
select
    segment,
    count(*) as customers,
    sum(net_revenue) as net_revenue,
    avg(cast(days_since_last_order as double)) as days_since_last_order
from gold.mart_customer_segments
group by segment
order by net_revenue desc
```

</details>

## 5. What do we really earn on each product?

**Question.** Which categories make money once discounts and refunds are taken off?

![Profit as a share of goods sold, after discounts, cost and refunds](images/report/5.png)

*Profit as a share of goods sold, after discounts, cost and refunds*

**Finding.** Goods earn KES 97.0M, a margin of 22.3%. Discounts cost KES 13.4M and refunds KES 16.9M. Beauty keeps 47.6% and Groceries only 12.4%. 1 product lost money overall.

**What to do.** Stop blanket discounts on groceries and electronics, where there is little margin to give away. Refunds are counted as a full loss of the goods, so check how many come back fit to sell.

<details><summary>SQL</summary>

```sql
select
    category,
    sum(item_revenue) as item_revenue,
    sum(discounts) as discounts,
    sum(refunds) as refunds,
    sum(profit) as profit,
    cast(sum(profit) as double) / cast(sum(item_revenue) as double) as margin,
    sum(case when profit < 0 then 1 else 0 end) as losing_products
from gold.mart_product_profit
group by category
order by margin desc
```

</details>

## 6. What is about to run out?

**Question.** Which products are out of stock or close to it, and what does that cost?

![Estimated sales lost since each product ran out, KES](images/report/6.png)

*Estimated sales lost since each product ran out, KES*

**Finding.** 11 products are out of stock and 20 more will run out within a week. The empty shelves have cost about KES 361.4K so far, a low estimate because the sales pace includes the empty days. 1,661 orders worth KES 16.5M have been cancelled for lack of stock over the whole period.

**What to do.** Reorder Compact Blender 129 and Fresh Kitenge 138 today. They make up 66.2% of the loss.

<details><summary>SQL</summary>

```sql
select count(*) as orders, sum(total_amount) as value
from gold.fct_orders
where cancel_reason = 'out_of_stock'
```

```sql
select
    product_name,
    risk,
    quantity_on_hand,
    days_out_of_stock,
    daily_units,
    days_of_cover,
    daily_revenue,
    estimated_lost_sales
from gold.mart_stockout_risk
where risk in ('Out of stock', 'Under a week')
order by estimated_lost_sales desc, daily_revenue desc
```

</details>

## 7. Do late deliveries cost us refunds?

**Question.** Where are deliveries late, and are late orders refunded more often?

![Share of deliveries after the promised time](images/report/7.png)

*Share of deliveries after the promised time*

**Finding.** 30.9% of deliveries to Garissa are late, against 6.2% in Nairobi. Late orders are refunded 18.0% of the time and on-time ones 4.9%. This is a link, not proof of a cause. In this invented shop the generator built it in.

**What to do.** Promise a later date in Garissa until the carriers improve. A promise we keep costs less than a refund.

<details><summary>SQL</summary>

```sql
select
    cast(sum(late_and_refunded) as double) / sum(late) as late_refunded,
    cast(sum(on_time_and_refunded) as double) / (sum(delivered) - sum(late)) as on_time_refunded,
    sum(late) as late
from gold.mart_delivery_performance
```

```sql
select
    region,
    sum(delivered) as delivered,
    cast(sum(late) as double) / sum(delivered) as late_rate
from gold.mart_delivery_performance
group by region
order by late_rate desc
```

</details>

## 8. Which days were not normal?

**Question.** Can we spot odd days in orders, refunds and payment failures using only the days before them?

![Orders placed a day, with flagged days marked](images/report/8.png)

*Orders placed a day, with flagged days marked*

**Finding.** The detector found 7 of the 7 planted anomalies it looks for, with 0 false alarms over 505 days. It doesn't look for delivery disruption or price glitch. Its rules were improved after seeing its mistakes on this same data, so expect it to do worse on new data. Black Friday is left out through the calendar.

**What to do.** Send these alerts to a person each morning. Add a price check at the source, which would stop a wrong price before anybody buys at it.

<details><summary>SQL</summary>

```sql
select date_day, metric, actual, expected, is_anomaly
from gold.mart_anomalies
where has_enough_history
order by date_day
```

</details>

## 9. What if payments failed 20% less often?

**Question.** How much revenue would a 20% cut in the failure rate bring back?

![Estimated revenue saved, KES](images/report/9.png)

*Estimated revenue saved, KES*

**Finding.** About 362 orders worth KES 3.0M, which is 21.1% of what failures cost us. It is a little over 20% because some customers failed more than once, and any one of those tries could have worked. It assumes tries fail independently, which is generous. A card with no money on it will fail again.

**What to do.** Use KES 3.0M over 18 months as the ceiling when judging the price of a payment fix. M-Pesa and Card hold 86.1% of it.

<details><summary>SQL</summary>

```sql
-- The method behind each number is in mart_payment_failures
select
    method,
    sum(lost_revenue) as lost_revenue,
    sum(orders_saved_by_cut) as orders_saved,
    sum(revenue_saved_by_cut) as revenue_saved
from gold.mart_payment_failures
group by method
order by revenue_saved desc
```

</details>
