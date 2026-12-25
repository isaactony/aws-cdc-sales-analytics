"""Keep the shop busy. Every action is one transaction, as a real shop would write it."""

import time
from collections import Counter
from datetime import UTC, datetime, timedelta

import numpy as np
import psycopg

from generator import config as c
from generator.backfill import FIRST, LAST, _pick

# How often each action happens. Purges and erasures are the deletes.
WEIGHTS = {
    "new_order": 34,
    "settle_payment": 26,
    "ship_order": 11,
    "deliver_order": 10,
    "new_customer": 4,
    "move_house": 4,
    "restock": 3,
    "refund_item": 2,
    "change_price": 2,
    "purge_abandoned_order": 3,
    "erase_customer": 1,
}


class Shop:
    def __init__(self, conn: psycopg.Connection, seed: int):
        self.conn = conn
        self.rng = np.random.default_rng(seed)
        self.writes: Counter = Counter()

    def _sql(self, table: str, operation: str, query: str, params=()):
        cursor = self.conn.execute(query, params)
        self.writes[table, operation] += cursor.rowcount
        return cursor

    def _choose(self, query: str, params=()):
        """Pick one of the first 200 matching rows."""
        rows = self.conn.execute(query + " limit 200", params).fetchall()
        return rows[int(self.rng.integers(len(rows)))] if rows else None

    # Each action returns False when there is nothing to act on

    def new_customer(self) -> bool:
        first, last = self.rng.choice(FIRST), self.rng.choice(LAST)
        tag = self.conn.execute("select nextval(pg_get_serial_sequence('shop.customers', 'customer_id'))")
        n = tag.fetchone()[0]
        row = (n, f"{first} {last}", f"{first}.{last}.{n}@example.com".lower(), f"+254700{n:06d}")
        self._sql(
            "customers",
            "insert",
            "insert into customers values (%s, %s, %s, %s, %s, %s, now(), now())",
            (*row, _pick(self.rng, c.REGIONS), _pick(self.rng, c.CHANNELS)),
        )
        return True

    def new_order(self) -> bool:
        rng = self.rng
        customer = self._choose(
            "select customer_id, region from customers"
            " where customer_id >= (select (max(customer_id) * %s::float8)::bigint from customers) order by 1",
            (float(rng.random()),),
        )
        size = min(5, 1 + int(rng.poisson(0.95)))
        stocked = self.conn.execute(
            "select product_id, unit_price::int, unit_cost from products join inventory using (product_id)"
            " where quantity_on_hand >= 3 and is_active order by 1"
        ).fetchall()
        if customer is None or len(stocked) < size:
            return False
        chosen = sorted(int(i) for i in rng.choice(len(stocked), size, replace=False))
        promo = 0.10 if rng.random() < 0.22 else 0.0
        lines = []
        for product_id, price, cost in (stocked[i] for i in chosen):
            quantity = 1 + int(rng.random() < 0.16)
            off = int(price * quantity * promo)
            lines.append((product_id, quantity, price, cost, off, price * quantity - off))
        subtotal = sum(line[1] * line[2] for line in lines)
        discount = sum(line[4] for line in lines)
        fee = c.REGIONS[customer[1]][3]
        order_id = self._sql(
            "orders",
            "insert",
            "insert into orders (customer_id, order_ts, sales_channel, status, subtotal, discount_amount,"
            " delivery_fee, total_amount, updated_at)"
            " values (%s, now(), %s, 'pending', %s, %s, %s, %s, now()) returning order_id",
            (customer[0], _pick(rng, c.SALES_CHANNELS), subtotal, discount, fee, subtotal - discount + fee),
        ).fetchone()[0]
        for line in lines:
            self._sql(
                "order_items",
                "insert",
                "insert into order_items (order_id, product_id, quantity, unit_price, unit_cost, discount_amount,"
                " line_total, updated_at) values (%s, %s, %s, %s, %s, %s, %s, now())",
                (order_id, *line),
            )
            # Stock is held as soon as the order is placed
            self._sql(
                "inventory",
                "update",
                "update inventory set quantity_on_hand = quantity_on_hand - %s, updated_at = now(),"
                " stockout_since = case when quantity_on_hand = %s then now() end where product_id = %s",
                (line[1], line[1], line[0]),
            )
        return True

    def _return_stock(self, order_id: int) -> None:
        self._sql(
            "inventory",
            "update",
            "update inventory i set quantity_on_hand = quantity_on_hand + oi.quantity, stockout_since = null,"
            " updated_at = now() from order_items oi where oi.product_id = i.product_id and oi.order_id = %s",
            (order_id,),
        )

    def settle_payment(self) -> bool:
        order = self._choose(
            "select o.order_id, o.total_amount, cu.region, count(p.payment_id) from orders o"
            " join customers cu using (customer_id) left join payments p using (order_id)"
            " where o.status = 'pending' group by 1, 2, 3 order by 1"
        )
        if order is None:
            return False
        order_id, total, region, tries = order
        method = _pick(self.rng, c.METHODS)
        failed = self.rng.random() < c.METHODS[method][1]
        reason = str(self.rng.choice(c.FAILURE_REASONS[method])) if failed else None
        self._sql(
            "payments",
            "insert",
            "insert into payments (order_id, attempt_no, method, status, failure_reason, amount, created_at,"
            " updated_at) values (%s, %s, %s, %s, %s, %s, now(), now())",
            (order_id, tries + 1, method, "failed" if failed else "succeeded", reason, total),
        )
        if not failed:
            self._set_status(order_id, "paid")
            promised = datetime.now(UTC) + timedelta(days=c.REGIONS[region][1])
            self._sql(
                "deliveries",
                "insert",
                "insert into deliveries (order_id, region, carrier, status, promised_at, updated_at)"
                " values (%s, %s, %s, 'preparing', %s, now())",
                (order_id, region, _pick(self.rng, c.CARRIERS), promised),
            )
        elif tries + 1 == 3:
            self._set_status(order_id, "cancelled", "payment_failed")
            self._return_stock(order_id)
        return True

    def _set_status(self, order_id: int, status: str, reason: str | None = None) -> None:
        self._sql(
            "orders",
            "update",
            "update orders set status = %s, cancel_reason = %s, updated_at = now() where order_id = %s",
            (status, reason, order_id),
        )

    def ship_order(self) -> bool:
        order = self._choose("select order_id from orders where status = 'paid' order by 1")
        if order is None:
            return False
        self._set_status(order[0], "shipped")
        self._sql(
            "deliveries",
            "update",
            "update deliveries set status = 'in_transit', shipped_at = now(), updated_at = now() where order_id = %s",
            order,
        )
        return True

    def deliver_order(self) -> bool:
        order = self._choose(
            "select order_id from orders join deliveries d using (order_id)"
            " where orders.status = 'shipped' and d.shipped_at <= now() order by 1"
        )
        if order is None:
            return False
        self._set_status(order[0], "delivered")
        self._sql(
            "deliveries",
            "update",
            "update deliveries set status = 'delivered', delivered_at = now(), updated_at = now() where order_id = %s",
            order,
        )
        return True

    def refund_item(self) -> bool:
        item = self._choose(
            "select oi.order_item_id, oi.order_id, oi.line_total from orders o join order_items oi using (order_id)"
            " left join refunds r using (order_item_id) where o.status = 'delivered' and r.refund_id is null"
            " and o.order_id > (select max(order_id) - 3000 from orders) order by 1 desc"
        )
        if item is None:
            return False
        reason = str(self.rng.choice(["damaged", "wrong_item", "changed_mind", "late_delivery"]))
        self._sql(
            "refunds",
            "insert",
            "insert into refunds (order_item_id, order_id, amount, reason, created_at, updated_at)"
            " values (%s, %s, %s, %s, now(), now())",
            (*item, reason),
        )
        return True

    def move_house(self) -> bool:
        highest = self.conn.execute("select max(customer_id) from customers").fetchone()[0]
        customer = self._choose(
            "select customer_id, region from customers where customer_id >= %s order by 1",
            (int(self.rng.integers(1, highest + 1)),),
        )
        others = {k: v for k, v in c.REGIONS.items() if k != customer[1]}
        self._sql(
            "customers",
            "update",
            "update customers set region = %s, updated_at = now() where customer_id = %s",
            (_pick(self.rng, others), customer[0]),
        )
        return True

    def change_price(self) -> bool:
        product = self._choose("select product_id, unit_price::float8, unit_cost::float8 from products order by 1")
        price = max(int(product[2]) + 5, int(product[1] * float(self.rng.choice([0.92, 0.95, 1.04, 1.08]))))
        if price == product[1]:
            price += 1
        self._sql(
            "products",
            "update",
            "update products set unit_price = %s, updated_at = now() where product_id = %s",
            (price, product[0]),
        )
        return True

    def restock(self) -> bool:
        product = self._choose(
            "select product_id from inventory where quantity_on_hand <= reorder_level order by quantity_on_hand, 1"
        )
        if product is None:
            return False
        self._sql(
            "inventory",
            "update",
            "update inventory set quantity_on_hand = quantity_on_hand + greatest(20, reorder_level * 3),"
            " stockout_since = null, last_restocked_at = now(), updated_at = now() where product_id = %s",
            product,
        )
        return True

    def purge_abandoned_order(self) -> bool:
        """The shop clears unpaid baskets. This is where most deletes come from."""
        order = self._choose("select order_id from orders where status = 'pending' order by 1")
        if order is None:
            return False
        self._return_stock(order[0])
        for table in ("payments", "order_items", "orders"):
            self._sql(table, "delete", f"delete from {table} where order_id = %s", order)
        return True

    def erase_customer(self) -> bool:
        """A data protection request from somebody who never ordered."""
        customer = self._choose(
            "select customer_id from customers cu"
            " where not exists (select 1 from orders o where o.customer_id = cu.customer_id) order by 1"
        )
        if customer is None:
            return False
        self._sql("customers", "delete", "delete from customers where customer_id = %s", customer)
        return True


def run(conn: psycopg.Connection, seed: int, rate: float, events: int, quiet: bool = False) -> Shop:
    if rate <= 0:
        raise ValueError("rate must be above zero")
    shop = Shop(conn, seed)
    actions: Counter = Counter()
    # Do everything once first, so even a short run shows every kind of change
    first = ["new_customer", "new_order", "new_order", "new_order", "settle_payment", *WEIGHTS]
    started = time.monotonic()
    done = tries = 0
    try:
        while done < events:
            action = first.pop(0) if first else _pick(shop.rng, WEIGHTS)
            with conn.transaction():
                worked = getattr(shop, action)()
            tries += 1
            if not worked:
                if tries > events * 20:
                    raise RuntimeError("Nothing left to do. Has the backfill run?")
                continue
            actions[action] += 1
            done += 1
            if not quiet and done % 50 == 0:
                print(f"{datetime.now(UTC):%H:%M:%S}  {done:>6,} transactions, {shop.writes.total():,} row changes")
            time.sleep(max(0.0, started + done / rate - time.monotonic()))
    except KeyboardInterrupt:
        print("Stopped")
    if not quiet:
        print(f"\n{done:,} transactions in {time.monotonic() - started:.0f}s")
        print(f"{'table':<13}{'insert':>8}{'update':>8}{'delete':>8}")
        for table in sorted({t for t, _ in shop.writes}):
            print(f"{table:<13}" + "".join(f"{shop.writes[table, o]:>8,}" for o in ("insert", "update", "delete")))
    return shop
