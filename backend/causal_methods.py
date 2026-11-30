"""Step 6: observational methods - propensity score matching, difference-in-differences, synthetic control."""
import logging
import warnings

import numpy as np
import statsmodels.formula.api as smf
from scipy.optimize import minimize

warnings.filterwarnings("ignore")
logging.getLogger("dowhy").setLevel(logging.ERROR)

POLICY_CITY, POLICY_DAY = "Kochi", 21


def propensity_matching(df):
    """Effect of the loyalty program on revenue, adjusting for age, past orders and income."""
    from dowhy import CausalModel
    from econml.dml import LinearDML
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor

    confounders = ["age", "past_orders", "income_lakhs"]
    data = df[["loyalty_member", "revenue", *confounders]].copy()
    data["loyalty_member"] = data["loyalty_member"].astype(bool)
    naive = data.loc[data.loyalty_member, "revenue"].mean() - data.loc[~data.loyalty_member, "revenue"].mean()

    # DoWhy: state the causal assumptions, then estimate with propensity score matching
    model = CausalModel(data=data, treatment="loyalty_member", outcome="revenue",
                        common_causes=confounders)
    estimand = model.identify_effect(proceed_when_unidentifiable=True)
    psm = model.estimate_effect(estimand, method_name="backdoor.propensity_score_matching",
                                target_units="att").value

    # EconML: double machine learning as a second opinion
    dml = LinearDML(model_y=RandomForestRegressor(n_estimators=50, min_samples_leaf=50, random_state=0),
                    model_t=RandomForestClassifier(n_estimators=50, min_samples_leaf=50, random_state=0),
                    discrete_treatment=True, random_state=0)
    dml.fit(data["revenue"], data["loyalty_member"].astype(int), X=None, W=data[confounders])
    dml_effect = float(dml.ate())

    return {
        "title": "Propensity score matching (DoWhy) + Double ML (EconML)",
        "conclusion": (f"A simple comparison says loyalty members spend Rs {naive:.0f} more, but members are "
                       f"older, richer and order more often. After matching on these, the estimated "
                       f"effect of the loyalty program is Rs {psm:.0f} per user (DoWhy). EconML's double ML "
                       f"gives Rs {dml_effect:.0f}. The naive number was inflated by confounding."),
        "numbers": {"naive_difference": naive, "psm_effect": psm, "dml_effect": dml_effect},
        "chart": {"type": "bar", "x": "method", "series": ["effect"],
                  "data": [{"method": "Naive", "effect": naive}, {"method": "PSM (DoWhy)", "effect": psm},
                           {"method": "DML (EconML)", "effect": dml_effect}]},
    }


def city_daily(df):
    """Conversion rate per city per day."""
    return df.groupby(["city", "day"], as_index=False)["converted"].mean()


def difference_in_differences(df):
    """Free delivery in Kochi from day 21: compare Kochi's change with other cities' change."""
    d = city_daily(df)
    d["treated"] = (d["city"] == POLICY_CITY).astype(int)
    d["post"] = (d["day"] >= POLICY_DAY).astype(int)
    model = smf.ols("converted ~ treated + post + treated:post", data=d).fit(cov_type="HC1")
    effect, p = model.params["treated:post"], model.pvalues["treated:post"]
    low, high = model.conf_int().loc["treated:post"]

    trend = d.assign(group=np.where(d.treated == 1, "Kochi", "Other cities")) \
             .groupby(["day", "group"])["converted"].mean().unstack().reset_index()
    return {
        "title": "Difference-in-differences: free delivery in Kochi",
        "conclusion": (f"After day {POLICY_DAY}, Kochi's conversion rate rose by {effect:.2%} points more than "
                       f"in the other cities (95% CI {low:.2%} to {high:.2%}, p = {p:.4f}). "
                       f"This is the estimated effect of free delivery."),
        "numbers": {"effect": effect, "p_value": p},
        "chart": {"type": "line", "x": "day", "series": ["Kochi", "Other cities"],
                  "data": trend.round(4).to_dict(orient="records")},
    }


def synthetic_control(df):
    """Build a 'synthetic Kochi' from a weighted mix of other cities that matches Kochi before day 21."""
    wide = city_daily(df).pivot(index="day", columns="city", values="converted")
    donors = [c for c in wide.columns if c != POLICY_CITY]
    pre = wide.index < POLICY_DAY
    y, X = wide[POLICY_CITY].to_numpy(), wide[donors].to_numpy()

    # weights >= 0 that add up to 1, chosen so the mix tracks Kochi before the policy
    loss = lambda w: np.sum((y[pre] - X[pre] @ w) ** 2)
    w = minimize(loss, np.full(len(donors), 1 / len(donors)), bounds=[(0, 1)] * len(donors),
                 constraints={"type": "eq", "fun": lambda w: w.sum() - 1}).x
    synthetic = X @ w
    effect = float((y[~pre] - synthetic[~pre]).mean())
    top = sorted(zip(donors, w), key=lambda t: -t[1])[:3]

    return {
        "title": "Synthetic control: free delivery in Kochi",
        "conclusion": (f"A synthetic Kochi built mostly from {', '.join(f'{c} ({x:.0%})' for c, x in top)} "
                       f"tracks real Kochi before day {POLICY_DAY}. After free delivery started, real Kochi's "
                       f"conversion rate was on average {effect:.2%} points higher than its synthetic version."),
        "numbers": {"effect": effect, "weights": {c: round(float(x), 3) for c, x in zip(donors, w)}},
        "chart": {"type": "line", "x": "day", "series": ["Kochi (actual)", "Synthetic Kochi"],
                  "data": [{"day": int(d), "Kochi (actual)": round(a, 4), "Synthetic Kochi": round(s, 4)}
                           for d, a, s in zip(wide.index, y, synthetic)]},
    }
