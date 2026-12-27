"""Price a size so it clears the target profit after Etsy fees. Money is in cents."""
import math


def fees(price, f, ads=False):
    rate = f["transaction_rate"] + f["processing_rate"] + (f["offsite_ads_rate"] if ads else 0)
    return round(price * rate) + f["processing_fixed"] + f["listing_fee"]


def profit(price, cost, shipping, f, ads=False):
    """Profit when shipping is built into the price ("free shipping")."""
    return price - fees(price, f, ads) - cost - shipping


def price_for(cost, shipping, f, target_margin, min_ads_profit=0):
    """Lowest price ending in .99 that hits the margin and doesn't lose money on an ad sale."""
    dollars = max(1, math.ceil((cost + shipping) / 100))
    while dollars < 1000:
        price = dollars * 100 - 1
        if (profit(price, cost, shipping, f) >= target_margin * price
                and profit(price, cost, shipping, f, ads=True) >= min_ads_profit):
            return price
        dollars += 1
    raise ValueError("No sensible price reaches that margin")
