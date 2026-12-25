"""Build 18 months of shop history in memory. The same seed always gives the same rows."""

import hashlib
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

import numpy as np

from generator import config as c

COLUMNS = {
    "customers": "customer_id full_name email phone region marketing_channel created_at updated_at",
    "products": "product_id sku product_name category unit_price unit_cost is_active created_at updated_at",
    "inventory": "product_id quantity_on_hand reorder_level stockout_since last_restocked_at updated_at",
    "orders": "order_id customer_id order_ts sales_channel status cancel_reason subtotal discount_amount "
    "delivery_fee total_amount updated_at",
    "order_items": "order_item_id order_id product_id quantity unit_price unit_cost discount_amount "
    "line_total updated_at",
    "payments": "payment_id order_id attempt_no method status failure_reason amount created_at updated_at",
    "deliveries": "delivery_id order_id region carrier status promised_at shipped_at delivered_at updated_at",
    "refunds": "refund_id order_item_id order_id amount reason created_at updated_at",
}
COLUMNS = {table: columns.split() for table, columns in COLUMNS.items()}

FIRST = "Achieng Akinyi Amina Barasa Chebet Fatuma Grace Hassan Jane Juma Kamau Kevin Kiprono".split()
FIRST += "Lilian Mercy Mohamed Mutiso Mwangi Naliaka Njeri Omondi Otieno Peter Rehema Wafula Wanjiku Zawadi".split()
LAST = "Abdi Cheruiyot Gitau Kariuki Kilonzo Kimani Kiptoo Korir Maina Makena Moraa Muthoni".split()
LAST += "Mutua Mwende Ndungu Njoroge Nyambura Ochieng Odhiambo Okoth Ouma Rotich Simiyu Wairimu Wekesa".split()
ADJECTIVES = "Classic Compact Daily Deluxe Family Fresh Kali".split()
ADJECTIVES += "Pro Safari Simba Smart Swift Ultra Urban".split()
NOUNS = {
    "Electronics": ["Speaker", "Television", "Radio", "Blender", "Iron", "Monitor"],
    "Phones & Accessories": ["Smartphone", "Charger", "Earphones", "Powerbank", "Case", "Cable"],
    "Home & Kitchen": ["Sufuria", "Kettle", "Lamp", "Bedsheet", "Flask", "Curtain"],
    "Fashion": ["Sneakers", "Dress", "Jacket", "Jeans", "Kitenge", "Handbag"],
    "Beauty": ["Lotion", "Perfume", "Shampoo", "Lipstick", "Serum", "Oil"],
    "Groceries": ["Rice", "Tea", "Coffee", "Honey", "Flour", "Beans"],
    "Baby & Kids": ["Diapers", "Toy", "Bottle", "Blanket", "Schoolbag", "Romper"],
    "Sports & Outdoors": ["Football", "Tent", "Dumbbell", "Jersey", "Bicycle-Helmet", "Mat"],
}


def _pick(rng, weights: dict, size=None):
    names = list(weights)
    p = np.array([v[0] if isinstance(v, tuple) else v for v in weights.values()], float)
    picked = rng.choice(len(names), size=size, p=p / p.sum())
    return names[picked] if size is None else [names[i] for i in picked]


def plan_anomalies(rng, start: date, days: int, popular_products: list[int]) -> list[dict]:
    """Choose the days that will misbehave. Nothing downstream may read this except the scoring script."""
    kinds = ["sales_spike", "sales_spike", "sales_drop", "sales_drop", "refund_spike", "refund_spike"]
    kinds += ["payment_outage", "delivery_disruption", "price_glitch"]
    # Leave the first 60 days as a baseline, and keep clear of the end and of Black Friday week
    free = [
        i
        for i in range(60, days - 21)
        if not any(c.is_black_friday(start + timedelta(days=i + j)) for j in range(-7, 8))
    ]
    chosen: list[int] = []
    for i in rng.permutation(free):
        if all(abs(int(i) - j) >= 14 for j in chosen):
            chosen.append(int(i))
        if len(chosen) == len(kinds):
            break
    if len(chosen) < len(kinds):
        raise ValueError("The history is too short to hold every planted anomaly")
    planted = []
    for n, (kind, i) in enumerate(zip(kinds, chosen, strict=True), 1):
        day = start + timedelta(days=i)
        a = {"id": n, "kind": kind, "start_date": day, "end_date": day, "metric": "orders", "effect": {}}
        if kind == "sales_spike":
            a["effect"] = {"orders_multiplier": round(float(rng.uniform(2.2, 3.0)), 2)}
        elif kind == "sales_drop":
            a["effect"] = {"orders_multiplier": round(float(rng.uniform(0.15, 0.35)), 2)}
        elif kind == "refund_spike":
            product = popular_products[int(rng.integers(3, 12))]
            a |= {"metric": "refunds", "effect": {"product_id": product, "extra_refunds": 45}}
        elif kind == "payment_outage":
            hours = {"method": "mpesa", "from_hour": 17, "to_hour": 23, "failure_rate": 0.9}
            a |= {"metric": "payment_failures", "effect": hours}
        elif kind == "delivery_disruption":
            a |= {"end_date": day + timedelta(days=6), "metric": "late_deliveries"}
            a["effect"] = {"region": "Mombasa", "late_rate": 0.85}
        else:
            product = popular_products[int(rng.integers(0, 3))]
            a |= {"metric": "unit_price", "effect": {"product_id": product, "price_multiplier": 0.1}}
        planted.append(a)
    return sorted(planted, key=lambda a: a["start_date"])


def build(
    seed=c.SEED, as_of=c.AS_OF, days=c.DAYS, n_customers=c.CUSTOMERS, n_products=c.PRODUCTS, n_orders=c.ORDERS
) -> tuple[dict[str, list[tuple]], list[dict]]:
    """Return every table as rows ready to load, and the list of planted anomalies."""
    rng = np.random.default_rng(seed)
    first_day = as_of - timedelta(days=days)
    end = c.day_start(as_of)

    # ---- products -------------------------------------------------------------------------------
    category = _pick(rng, c.CATEGORIES, n_products)
    popularity = rng.permutation(1 / np.arange(1, n_products + 1) ** 0.75)
    popularity /= popularity.sum()
    price, cost, old_price, changed = [], [], [], []
    for cat in category:
        _, median, spread, cost_share, _ = c.CATEGORIES[cat]
        now = max(50, int(round(median * rng.lognormal(0, spread) / 10) * 10))
        price.append(now)
        cost.append(max(20, int(now * cost_share * rng.uniform(0.9, 1.1))))
        # Three in ten products had a price rise at some point
        rise = rng.random() < 0.3
        changed.append(int(rng.integers(days // 4, days * 3 // 4)) if rise else -1)
        old_price.append(max(cost[-1] + 5, int(now / rng.uniform(1.05, 1.15))) if rise else now)
    opened = c.day_start(first_day - timedelta(days=30))
    products = []
    for i, cat in enumerate(category):
        name = f"{rng.choice(ADJECTIVES)} {rng.choice(NOUNS[cat])} {i + 1:03d}"
        updated = c.day_start(first_day + timedelta(days=changed[i])) if changed[i] >= 0 else opened
        sku = f"{cat[:3].upper()}-{i + 1:04d}"
        products.append((i + 1, sku, name, cat, price[i], cost[i], True, opened, updated))
    ranked = [int(i) + 1 for i in np.argsort(-popularity)]
    anomalies = plan_anomalies(rng, first_day, days, ranked)
    planted = {
        a["start_date"] + timedelta(days=d): a
        for a in anomalies
        for d in range((a["end_date"] - a["start_date"]).days + 1)
    }

    # ---- customers ------------------------------------------------------------------------------
    # A fifth of customers were there before the history starts, the rest join along the way
    joined = np.sort(np.where(rng.random(n_customers) < 0.2, 0, days * rng.beta(1.15, 1.0, n_customers)).astype(int))
    appetite = rng.lognormal(0, 1.0, n_customers)
    lifetime = rng.exponential(260, n_customers) + 5
    region = _pick(rng, c.REGIONS, n_customers)
    channel = _pick(rng, c.CHANNELS, n_customers)
    customers = []
    for i in range(n_customers):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        # They join before the shop's quiet hours end, so the first order can be the same day
        at = c.day_start(first_day + timedelta(days=int(joined[i])))
        at -= timedelta(seconds=int(rng.integers(60, 86_000)))
        email = f"{first}.{last}.{i + 1}@example.com".lower()
        phone = f"+254700{i + 1:06d}"
        customers.append((i + 1, f"{first} {last}", email, phone, region[i], channel[i], at, at))
    starts_on = defaultdict(list)
    for i, d in enumerate(joined):
        starts_on[int(d)].append(i)

    # ---- how many orders each day should have ---------------------------------------------------
    calendar = [first_day + timedelta(days=i) for i in range(days)]
    demand = np.array(
        [
            (0.75 + 0.55 * i / days)
            * c.MONTH_FACTOR[d.month - 1]
            * c.WEEKDAY_FACTOR[d.weekday()]
            * (1.12 if d.day >= 25 or d.day <= 3 else 1)
            * (1.9 if c.is_black_friday(d) else 1)
            for i, d in enumerate(calendar)
        ]
    ) * rng.lognormal(0, 0.06, days)
    demand *= n_orders / demand.sum()

    # ---- stock ----------------------------------------------------------------------------------
    units_a_day = popularity * n_orders / days * 2.4
    reorder = np.maximum(3, np.ceil(units_a_day * 9)).astype(int)
    stock = np.maximum(8, np.ceil(units_a_day * rng.uniform(15, 35, n_products))).astype(int)
    empty_since: list[datetime | None] = [None] * n_products
    restocked: list[datetime | None] = [None] * n_products
    stock_touched = [opened] * n_products
    arrivals = defaultdict(list)
    on_the_way = np.zeros(n_products, bool)

    orders, items, payments, deliveries = [], [], [], []
    refund_risk = []  # one entry per delivered item, used after the main loop
    seconds = np.array(c.HOUR_WEIGHT, float)
    seconds /= seconds.sum()

    def later(at: datetime) -> datetime | None:
        """Hide anything that has not happened yet at the end of the history."""
        return at if at < end else None

    for d, day in enumerate(calendar):
        anomaly = planted.get(day, {"kind": None, "effect": {}})
        effect = anomaly["effect"]
        midnight = c.day_start(day)
        for i in arrivals.pop(d, ()):
            stock[i] += max(10, int(units_a_day[i] * demand[d] * days / n_orders * 28))
            empty_since[i], on_the_way[i] = None, False
            restocked[i] = stock_touched[i] = midnight + timedelta(hours=6)

        # Who orders today: some of today's new customers, then regulars
        wanted = int(rng.poisson(demand[d] * effect.get("orders_multiplier", 1)))
        fresh = [i for i in starts_on[d] if rng.random() < 0.55][:wanted] if d else []
        active = (joined <= d) & (joined + lifetime > d)
        weight = appetite * active
        regulars = rng.choice(n_customers, wanted - len(fresh), p=weight / weight.sum())
        buyers = rng.permutation(np.concatenate([np.array(fresh, int), regulars.astype(int)]))
        hours = rng.choice(24, wanted, p=seconds)
        offsets = np.sort(hours * 3600 + rng.integers(0, 3600, wanted))

        for buyer, offset in zip(buyers, offsets, strict=True):
            at = midnight + timedelta(seconds=int(offset))
            size = min(5, 1 + int(rng.poisson(0.95)))
            basket = [int(i) for i in rng.choice(n_products, size, replace=False, p=popularity)]
            quantity = [1 + int(rng.random() < 0.16) + int(rng.random() < 0.05) for _ in basket]
            cancel = None
            short = [n for n, i in enumerate(basket) if stock[i] < quantity[n]]
            if short:
                # Some people still order and we have to cancel. The rest leave the item out or go away
                if rng.random() < 0.35:
                    cancel = "out_of_stock"
                else:
                    keep = [n for n in range(len(basket)) if n not in short]
                    basket, quantity = [basket[n] for n in keep], [quantity[n] for n in keep]
                    if not basket:
                        continue

            order_id = len(orders) + 1
            home = region[buyer]
            _, promise_days, late_chance, fee = c.REGIONS[home]
            promo = float(rng.choice([0.05, 0.10, 0.15, 0.20])) if rng.random() < 0.22 else 0.0
            if c.is_black_friday(day):
                promo = 0.25
            lines = []
            for i, q in zip(basket, quantity, strict=True):
                unit = old_price[i] if 0 <= d < changed[i] else price[i]
                if effect.get("product_id") == i + 1 and "price_multiplier" in effect:
                    unit = max(1, int(unit * effect["price_multiplier"]))
                off = int(unit * q * promo)
                lines.append((i, q, unit, off, unit * q - off))
            subtotal = sum(q * unit for _, q, unit, _, _ in lines)
            discount = sum(line[3] for line in lines)
            total = subtotal - discount + fee

            # Payment, with up to three tries
            touched = at
            paid_at = None
            if cancel is None:
                method = _pick(rng, c.METHODS)
                for attempt in range(1, 4):
                    touched += timedelta(seconds=int(rng.integers(20, 240)))
                    fail_chance = c.METHODS[method][1]
                    hour = touched.astimezone(c.NAIROBI).hour
                    if (
                        effect.get("method") == method
                        and effect["from_hour"] <= hour < effect["to_hour"]
                        and touched.astimezone(c.NAIROBI).date() == day
                    ):
                        fail_chance = effect["failure_rate"]
                    failed = rng.random() < fail_chance
                    reason = str(rng.choice(c.FAILURE_REASONS[method])) if failed else None
                    state = "failed" if failed else "succeeded"
                    payments.append([order_id, attempt, method, state, reason, total, touched, touched])
                    if not failed:
                        paid_at = touched
                        break
                    if rng.random() > c.RETRY_CHANCE:
                        break
                    if rng.random() < 0.3:
                        method = _pick(rng, c.METHODS)
                if paid_at is None:
                    cancel = "payment_failed"

            status = "cancelled"
            delivered = None
            if cancel is None:
                for i, q, *_ in lines:
                    stock[i] -= q
                    stock_touched[i] = paid_at
                    if stock[i] == 0:
                        empty_since[i] = paid_at
                    if stock[i] <= reorder[i] and not on_the_way[i]:
                        on_the_way[i] = True
                        slow = rng.random() < 0.12
                        wait = int(rng.integers(14, 28)) if slow else int(rng.integers(3, 8))
                        arrivals[d + wait].append(i)

                if effect.get("region") == home:
                    late_chance = effect["late_rate"]
                promised = paid_at + timedelta(days=promise_days)
                shipped = paid_at + timedelta(hours=float(rng.uniform(1, 14)))
                late = rng.random() < late_chance
                if late:
                    delivered = promised + timedelta(days=0.05 + float(rng.exponential(1.7)))
                else:
                    delivered = shipped + (promised - shipped) * float(rng.uniform(0.25, 0.97))
                late_days = max(0.0, (delivered - promised).total_seconds() / 86_400)
                shipped, delivered = later(shipped), later(delivered)
                status = "delivered" if delivered else "shipped" if shipped else "paid"
                state = {"delivered": "delivered", "shipped": "in_transit", "paid": "preparing"}[status]
                touched = delivered or shipped or paid_at
                carrier = _pick(rng, c.CARRIERS)
                deliveries.append([order_id, home, carrier, state, promised, shipped, delivered, touched])

            orders.append(
                (
                    *(order_id, int(buyer) + 1, at, _pick(rng, c.SALES_CHANNELS), status, cancel),
                    *(subtotal, discount, fee, total, touched),
                )
            )
            for i, q, unit, off, line_total in lines:
                item_id = len(items) + 1
                items.append((item_id, order_id, i + 1, q, unit, cost[i], off, line_total, at))
                if delivered:
                    refund_risk.append((item_id, order_id, i, line_total, delivered, late_days))

    # ---- refunds --------------------------------------------------------------------------------
    refunds = []
    refunded = set()
    for item_id, order_id, i, amount, delivered, late_days in refund_risk:
        base = c.CATEGORIES[category[i]][4]
        because_late = min(0.16, 0.05 * late_days)
        if rng.random() < base + because_late:
            at = delivered + timedelta(days=float(rng.gamma(2, 1.6)), minutes=30)
            if at < end:
                late = rng.random() < because_late / (base + because_late)
                reason = "late_delivery" if late else str(rng.choice(["damaged", "wrong_item", "changed_mind"]))
                refunds.append([item_id, order_id, amount, reason, at, at])
                refunded.add(item_id)
    for a in anomalies:
        if a["kind"] != "refund_spike":
            continue
        # A bad batch: buyers of one product all get their money back on the same day
        noon = c.day_start(a["start_date"]) + timedelta(hours=9)
        batch = [r for r in refund_risk if r[2] + 1 == a["effect"]["product_id"] and r[0] not in refunded]
        batch = [r for r in batch if r[4] < noon][-a["effect"]["extra_refunds"] :]
        a["effect"]["extra_refunds"] = len(batch)
        for item_id, order_id, _, amount, *_ in batch:
            at = noon + timedelta(seconds=int(rng.integers(0, 9 * 3600)))
            refunds.append([item_id, order_id, amount, "defective_batch", at, at])
            refunded.add(item_id)

    def numbered(rows: list[list], when: int) -> list[tuple]:
        return [(n, *row) for n, row in enumerate(sorted(rows, key=lambda r: (r[when], r[0])), 1)]

    inventory = [
        (i + 1, int(stock[i]), int(reorder[i]), empty_since[i], restocked[i], stock_touched[i])
        for i in range(n_products)
    ]
    tables = {
        "customers": customers,
        "products": products,
        "inventory": inventory,
        "orders": orders,
        "order_items": items,
        "payments": numbered(payments, 6),
        "deliveries": numbered(deliveries, 4),
        "refunds": numbered(refunds, 4),
    }
    return tables, anomalies


def checksum(tables: dict[str, list[tuple]]) -> str:
    """One fingerprint for the whole data set. Money and times are normalised so a database copy matches."""
    digest = hashlib.sha256()
    for table in COLUMNS:
        for row in tables[table]:
            digest.update("|".join(_text(value) for value in row).encode())
            digest.update(b"\n")
    return digest.hexdigest()


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat(timespec="microseconds")
    if isinstance(value, str):
        return value
    return f"{value:.2f}"
