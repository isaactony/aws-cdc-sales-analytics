"""Every number that shapes the synthetic shop lives here."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

NAIROBI = ZoneInfo("Africa/Nairobi")
SEED = 20261225
AS_OF = date(2026, 12, 25)  # fixed so that the same seed always gives the same data
DAYS = 548
CUSTOMERS = 14_000
PRODUCTS = 240
ORDERS = 60_000

# share of customers, promised days, chance of a late delivery, delivery fee in KES
REGIONS = {
    "Nairobi": (0.42, 1, 0.06, 150),
    "Mombasa": (0.14, 2, 0.12, 300),
    "Nakuru": (0.10, 2, 0.10, 250),
    "Kisumu": (0.10, 3, 0.15, 300),
    "Eldoret": (0.08, 3, 0.14, 300),
    "Machakos": (0.07, 2, 0.09, 200),
    "Kakamega": (0.05, 4, 0.20, 350),
    "Garissa": (0.04, 5, 0.32, 450),
}
CHANNELS = {"organic": 0.34, "instagram": 0.24, "google_ads": 0.20, "referral": 0.13, "radio": 0.09}
SALES_CHANNELS = {"app": 0.48, "web": 0.36, "whatsapp": 0.16}
CARRIERS = {"SwiftRiders": 0.45, "Savanna Couriers": 0.35, "CoastLink": 0.20}

# share of products, median price in KES, price spread, cost as a share of price, chance of a refund
CATEGORIES = {
    "Electronics": (0.13, 9500, 0.65, 0.80, 0.035),
    "Phones & Accessories": (0.15, 2800, 0.90, 0.74, 0.030),
    "Home & Kitchen": (0.17, 2200, 0.60, 0.62, 0.018),
    "Fashion": (0.17, 1700, 0.45, 0.52, 0.055),
    "Beauty": (0.12, 950, 0.45, 0.48, 0.012),
    "Groceries": (0.12, 480, 0.40, 0.84, 0.006),
    "Baby & Kids": (0.08, 1400, 0.50, 0.63, 0.015),
    "Sports & Outdoors": (0.06, 2600, 0.55, 0.60, 0.022),
}

# share of orders, chance that one attempt fails
METHODS = {
    "mpesa": (0.64, 0.06),
    "card": (0.22, 0.13),
    "airtel_money": (0.08, 0.10),
    "bank_transfer": (0.06, 0.05),
}
FAILURE_REASONS = {
    "mpesa": ("insufficient_funds", "wrong_pin", "timeout"),
    "airtel_money": ("insufficient_funds", "wrong_pin", "timeout"),
    "card": ("declined", "3ds_failed", "expired_card"),
    "bank_transfer": ("not_received", "wrong_amount"),
}
RETRY_CHANCE = 0.62

MONTH_FACTOR = (0.86, 0.90, 0.95, 1.00, 0.98, 1.00, 1.00, 1.03, 0.97, 1.02, 1.18, 1.42)
WEEKDAY_FACTOR = (0.92, 0.90, 0.95, 1.00, 1.15, 1.25, 1.00)  # Monday first
HOUR_WEIGHT = (4, 2, 1, 1, 1, 3, 8, 16, 26, 36, 42, 48, 58, 54, 44, 40, 42, 50, 64, 80, 88, 74, 44, 16)


def day_start(day: date) -> datetime:
    """Midnight in Nairobi, as UTC."""
    return datetime.combine(day, time(), NAIROBI).astimezone(UTC)


def is_black_friday(day: date) -> bool:
    return day.month == 11 and day.weekday() == 4 and (day + timedelta(days=7)).month == 12
