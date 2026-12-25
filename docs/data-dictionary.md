# Data dictionary

The source schema is `shop` in Postgres, defined in [`generator/schema.sql`](../generator/schema.sql). Money is KES. Times are stored in UTC, and a business day runs midnight to midnight in Nairobi.

| Table | One row is | Worth knowing |
|---|---|---|
| `customers` | a customer | `region` changes when somebody moves, so it needs history downstream |
| `products` | a product | `unit_price` is today's price |
| `inventory` | the stock of one product | `stockout_since` is set only while there is none left |
| `orders` | an order | `total_amount` = `subtotal` - `discount_amount` + `delivery_fee` |
| `order_items` | one product in an order | `unit_price` and `unit_cost` are from the day of the order |
| `payments` | one attempt to pay | Up to three attempts an order, and at most one succeeds |
| `deliveries` | the delivery of a paid order | Late means `delivered_at` is after `promised_at` |
| `refunds` | the refund of one order item | Always the full line amount |

## Order status

| Status | Meaning |
|---|---|
| `pending` | Placed and not yet paid. Only live mode creates these |
| `paid`, `shipped`, `delivered` | Money received. These count as revenue |
| `cancelled` | `cancel_reason` is `payment_failed` or `out_of_stock`. Never revenue |

## What gets deleted

Live mode deletes unpaid orders with their items and failed payments, and customers who never ordered and ask to be forgotten. The backfill deletes nothing.

## Patterns built into the history

- Growth over 18 months, a December peak, a quiet January, busy Fridays, Saturdays and pay days, and evening rush hours.
- Black Friday is big on purpose and is **not** in the anomalies file. A good detector should cope with it.
- Card payments fail more often than M-Pesa. Late deliveries raise the chance of a refund.
- Popular products run out of stock when a restock is slow.

## Planted anomalies

`make backfill` writes `data/planted_anomalies.json`, which Git ignores. It holds two sales spikes, two sales drops, two refund spikes, an M-Pesa outage, a week of late deliveries in Mombasa and a day with one product at a tenth of its price. Only the scoring script may read it.

## Limits

- The history holds each row's latest state, as a real database would. Old customer regions and past stock levels don't exist before CDC starts.
- Live mode uses real time, so its orders ship within minutes. Don't use live orders to judge delivery times.
- In live mode the seed fixes the choices, not the timestamps.

## Warehouse layers

| Layer | Tables | What a row is |
|---|---|---|
| Bronze | One per source table | One delivered event, duplicates included. Times are microseconds since 1970 |
| Staging | `stg_shop__*` | The same events with typed columns |
| Silver | `int_*_current` | The newest state of each key. Deleted rows stay with `is_deleted` set |
| Silver | `int_customers_history`, `int_products_history` | One version, valid from `valid_from` up to `valid_to` |
| Gold | `dim_*`, `fct_*` | A star schema. Facts join to the version that was valid at the time of the order |
| Gold | `mart_*` | One table per analytics scenario |

## Definitions

- **Revenue** is `total_amount` of paid, shipped and delivered orders, delivery fee included and refunds not yet removed.
- **Net revenue** is revenue less refunds.
- **Item revenue** leaves out delivery fees, so it adds up to less than revenue.
- **Profit** is item revenue less cost of goods and refunds. Refunded goods count as lost.
- **Late** means delivered after the promised time.
- **Days and hours** are Nairobi time. Timestamps are UTC.
- **Lost revenue** from payments is the value of orders cancelled after their last try failed.
- **The 20% what-if** assumes tries fail independently. An order with *n* failed tries is still lost only if all *n* would still fail, so its chance of being saved is 1 − 0.8ⁿ.
