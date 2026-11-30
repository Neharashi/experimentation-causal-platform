"""Steps 2-5: power calculator, classic tests, multiple testing, sequential and Bayesian A/B."""
import numpy as np
import pymc as pm
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize


def fmt_p(p):
    return "p < 0.0001" if p < 0.0001 else f"p = {p:.4f}"


def split_ab(df, metric):
    """Return the metric values for group A and group B."""
    a = df.loc[df["group"] == "A", metric].to_numpy(float)
    b = df.loc[df["group"] == "B", metric].to_numpy(float)
    return a, b


# ---------- Step 2: power and sample size ----------
def sample_size(baseline, mde, alpha=0.05, power=0.8):
    """Users needed per group to detect a relative lift `mde` on conversion rate `baseline`."""
    target = baseline * (1 + mde)
    effect = abs(proportion_effectsize(target, baseline))
    n = int(np.ceil(NormalIndPower().solve_power(effect_size=effect, alpha=alpha, power=power)))
    curve = [{"users_per_group": int(m), "power": round(NormalIndPower().power(effect, m, alpha), 3)}
             for m in np.linspace(n * 0.1, n * 2, 20)]
    return {
        "title": "Sample size calculator",
        "conclusion": (f"To detect a change from {baseline:.1%} to {target:.1%} with {power:.0%} power "
                       f"at a {alpha:.0%} significance level, you need {n:,} users in each group "
                       f"({2 * n:,} in total)."),
        "numbers": {"users_per_group": n, "total_users": 2 * n},
        "chart": {"type": "line", "x": "users_per_group", "series": ["power"], "data": curve},
    }


# ---------- Step 3: t-test, chi-square, multiple testing ----------
def ttest(df, metric="revenue", alpha=0.05):
    a, b = split_ab(df, metric)
    t, p = stats.ttest_ind(b, a, equal_var=False)
    diff = b.mean() - a.mean()
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    low, high = diff - 1.96 * se, diff + 1.96 * se
    verdict = "statistically significant" if p < alpha else "NOT statistically significant"
    return {
        "title": f"Welch t-test on {metric}",
        "conclusion": (f"Average {metric} is {b.mean():.2f} for B vs {a.mean():.2f} for A "
                       f"(difference {diff:.2f}, 95% CI {low:.2f} to {high:.2f}). "
                       f"The difference is {verdict} ({fmt_p(p)})."),
        "numbers": {"mean_A": a.mean(), "mean_B": b.mean(), "difference": diff, "p_value": p},
        "chart": {"type": "bar", "x": "group", "series": [metric],
                  "data": [{"group": "A", metric: a.mean()}, {"group": "B", metric: b.mean()}]},
    }


def chi_square(df, metric="converted", alpha=0.05):
    a, b = split_ab(df, metric)
    table = [[a.sum(), len(a) - a.sum()], [b.sum(), len(b) - b.sum()]]
    chi2, p, _, _ = stats.chi2_contingency(table, correction=False)
    lift = b.mean() / a.mean() - 1
    verdict = "statistically significant" if p < alpha else "NOT statistically significant"
    return {
        "title": f"Chi-square test on {metric}",
        "conclusion": (f"Conversion rate is {b.mean():.2%} for B vs {a.mean():.2%} for A, "
                       f"a relative lift of {lift:.1%}. This is {verdict} ({fmt_p(p)})."),
        "numbers": {"rate_A": a.mean(), "rate_B": b.mean(), "relative_lift": lift, "p_value": p},
        "chart": {"type": "bar", "x": "group", "series": ["conversion_rate"],
                  "data": [{"group": "A", "conversion_rate": a.mean()},
                           {"group": "B", "conversion_rate": b.mean()}]},
    }


def multiple_testing(df, alpha=0.05):
    metrics = ["converted", "revenue", "pages_viewed", "time_on_site"]
    raw = [stats.ttest_ind(*split_ab(df, m)[::-1], equal_var=False).pvalue for m in metrics]
    bonf = multipletests(raw, alpha=alpha, method="bonferroni")[1]
    bh = multipletests(raw, alpha=alpha, method="fdr_bh")[1]
    rows = [{"metric": m, "raw_p": round(r, 4), "bonferroni_p": round(bo, 4), "bh_p": round(b, 4)}
            for m, r, bo, b in zip(metrics, raw, bonf, bh)]
    winners = [r["metric"] for r in rows if r["bh_p"] < alpha]
    return {
        "title": "Multiple-testing correction (4 metrics)",
        "conclusion": (f"We tested {len(metrics)} metrics at once. After Benjamini-Hochberg correction, "
                       f"significant metrics are: {', '.join(winners) or 'none'}. Bonferroni is stricter "
                       f"and flags {sum(bonf < alpha)} metric(s)."),
        "numbers": {"table": rows},
        "chart": {"type": "bar", "x": "metric", "series": ["raw_p", "bonferroni_p", "bh_p"], "data": rows},
    }


# ---------- Step 4: sequential testing (safe peeking) ----------
def sequential(df, metric="converted", alpha=0.05, tau=0.01):
    """
    mSPRT (Johari et al., 2017): we 'peek' after every day and compute an always-valid
    p-value. Unlike a normal p-value, peeking at it many times keeps false alarms at alpha.
    """
    rows, p_safe, stop_day = [], 1.0, None
    for day in sorted(df["day"].unique()):
        a, b = split_ab(df[df["day"] <= day], metric)
        diff = b.mean() - a.mean()
        v = a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)
        log_lr = 0.5 * np.log(v / (v + tau**2)) + diff**2 * tau**2 / (2 * v * (v + tau**2))
        p_safe = min(p_safe, 1.0, float(np.exp(-log_lr)))
        p_naive = 2 * stats.norm.sf(abs(diff) / np.sqrt(v))
        rows.append({"day": int(day), "always_valid_p": round(p_safe, 5), "naive_p": round(p_naive, 5)})
        if stop_day is None and p_safe < alpha:
            stop_day = int(day)
    if stop_day:
        text = (f"Using always-valid p-values, the test could safely stop on day {stop_day} "
                f"with a significant result. Checking every day did not inflate false positives.")
    else:
        text = "No safe conclusion yet: the always-valid p-value never fell below alpha. Keep running."
    return {"title": f"Sequential test (mSPRT) on {metric}", "conclusion": text,
            "numbers": {"stop_day": stop_day, "final_always_valid_p": p_safe},
            "chart": {"type": "line", "x": "day", "series": ["always_valid_p", "naive_p"], "data": rows}}


# ---------- Step 5: Bayesian A/B with PyMC ----------
def bayesian(df, metric="converted", draws=1000):
    a, b = split_ab(df, metric)
    with pm.Model():
        rate = pm.Beta("rate", alpha=1, beta=1, shape=2)              # prior: any rate equally likely
        pm.Binomial("obs", n=[len(a), len(b)], p=rate, observed=[a.sum(), b.sum()])
        trace = pm.sample(draws, tune=500, chains=2, cores=1, progressbar=False, random_seed=1)
    samples = trace.posterior["rate"].values.reshape(-1, 2)
    rate_a, rate_b = samples[:, 0], samples[:, 1]
    prob_b_better = float((rate_b > rate_a).mean())
    lift = rate_b / rate_a - 1
    low, high = np.percentile(lift, [2.5, 97.5])
    hist, edges = np.histogram(lift, bins=30)
    return {
        "title": "Bayesian A/B test (PyMC)",
        "conclusion": (f"There is a {prob_b_better:.1%} probability that B has a higher conversion rate than A. "
                       f"The expected lift is {lift.mean():.1%} (95% credible interval {low:.1%} to {high:.1%})."),
        "numbers": {"prob_B_better": prob_b_better, "expected_lift": float(lift.mean())},
        "chart": {"type": "bar", "x": "lift", "series": ["count"],
                  "data": [{"lift": f"{(edges[i] + edges[i + 1]) / 2:.1%}", "count": int(c)}
                           for i, c in enumerate(hist)]},
    }
