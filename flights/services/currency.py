from decimal import Decimal

import requests

_FALLBACK_RATES_TO_USD = {
    "USD": Decimal("1.0"),
    "INR": Decimal("0.0118"),
    "EUR": Decimal("1.08"),
    "GBP": Decimal("1.27"),
    "AED": Decimal("0.2723"),
    "SGD": Decimal("0.74"),
}


def convert_amount(amount: Decimal | None, from_currency: str, to_currency: str) -> Decimal | None:
    """Convert price amounts into one target currency before sorting."""
    if amount is None:
        return None
    src = (from_currency or "INR").upper()
    dst = (to_currency or "INR").upper()
    if src == dst:
        return amount

    try:
        resp = requests.get(
            f"https://open.er-api.com/v6/latest/{src}",
            timeout=4,
        )
        if resp.ok:
            rate = (resp.json().get("rates") or {}).get(dst)
            if rate:
                return (amount * Decimal(str(rate))).quantize(Decimal("0.01"))
    except Exception:
        pass

    if src in _FALLBACK_RATES_TO_USD and dst in _FALLBACK_RATES_TO_USD:
        usd_val = amount * _FALLBACK_RATES_TO_USD[src]
        return (usd_val / _FALLBACK_RATES_TO_USD[dst]).quantize(Decimal("0.01"))
    return amount
