"""
Creates ONE simulated dataset (Dataset Option 1: simulated data generated in code).

Story: an online shop ("ShopEasy") with users in 10 cities over 30 days.
Because we create the data ourselves, we know the TRUE effects and can check
whether each method finds them.

  1. A/B test   : users were randomly shown checkout page A or B.
                  B raises conversion by 10% (relative).
  2. Observational: users CHOSE to join a loyalty program. Older, richer users and
                  users with more past orders join more often AND spend more, so a
                  simple comparison is biased (confounding).
  3. Policy     : free delivery started in Kochi on day 21 (other cities: no change).
                  It raises Kochi's conversion by 30% (relative).
"""
from pathlib import Path

import numpy as np
import pandas as pd

CITIES = ["Kochi", "Chennai", "Bangalore", "Hyderabad", "Mumbai",
          "Pune", "Delhi", "Kolkata", "Jaipur", "Lucknow"]
DAYS = 30
USERS_PER_CITY_PER_DAY = 400
POLICY_CITY, POLICY_DAY = "Kochi", 21

AB_LIFT = 0.10          # B vs A: +10% conversion
DELIVERY_LIFT = 0.30    # free delivery in Kochi: +30% conversion
LOYALTY_EFFECT = 40     # loyalty program: +Rs 40 revenue per user


def make_data(seed=8):
    rng = np.random.default_rng(seed)
    city_base = dict(zip(CITIES, np.linspace(0.09, 0.13, len(CITIES))))
    day_effect = 1 + 0.15 * np.sin(np.arange(1, DAYS + 1) * 2 * np.pi / 7)  # weekly pattern

    rows = []
    for city in CITIES:
        for day in range(1, DAYS + 1):
            n = USERS_PER_CITY_PER_DAY
            age = rng.integers(18, 66, n)
            past_orders = rng.poisson(3, n)
            income = rng.lognormal(np.log(6), 0.4, n).round(2)   # yearly income in Rs lakhs
            group = rng.choice(["A", "B"], n)

            p = city_base[city] * day_effect[day - 1] * (1 + 0.06 * past_orders)
            p = p * np.where(group == "B", 1 + AB_LIFT, 1)
            if city == POLICY_CITY and day >= POLICY_DAY:
                p = p * (1 + DELIVERY_LIFT)
            converted = rng.binomial(1, np.clip(p, 0, 1))

            join_prob = 1 / (1 + np.exp(-(-2 + 0.04 * (age - 40) + 0.5 * past_orders + 0.15 * (income - 6))))
            loyalty = rng.binomial(1, join_prob)
            spend = 300 + 4 * age + 60 * past_orders + 15 * income + rng.normal(0, 50, n)
            revenue = converted * spend + LOYALTY_EFFECT * loyalty

            rows.append(pd.DataFrame({
                "city": city, "day": day, "group": group, "age": age,
                "past_orders": past_orders, "income_lakhs": income, "loyalty_member": loyalty,
                "converted": converted, "revenue": revenue.round(2),
                "pages_viewed": rng.poisson(5, n),            # no real effect
                "time_on_site": rng.normal(180, 60, n).round(1),  # no real effect
            }))
    df = pd.concat(rows, ignore_index=True)
    df.insert(0, "user_id", np.arange(1, len(df) + 1))
    return df


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "data" / "shop_data.csv"
    df = make_data()
    df.to_csv(out, index=False)
    print(f"Saved {len(df):,} rows to {out}")
