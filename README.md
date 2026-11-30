# Experimentation & Causal Inference Platform

A beginner-friendly internal tool that helps teams **design A/B tests, analyze them correctly, and estimate
cause and effect when experiments are not possible**.

**Tech stack:** FastAPI · statsmodels · PyMC · DoWhy · EconML · React

## Dataset

This project uses **one dataset: Option 1, simulated A/B data generated in code** (`backend/generate_data.py`).
Simulated data is the most reliable choice here because we *know the true effects* and can check whether
every method finds them. It also covers all project steps in one file.

`data/shop_data.csv` describes an online shop with 120,000 users in 10 cities over 30 days:

| What happened | Used for | True effect |
|---|---|---|
| Users were **randomly** shown checkout page A or B | t-test, chi-square, multiple testing, sequential, Bayesian | B: +10% conversion |
| Users **chose** to join a loyalty program (older, richer, frequent buyers join more) | Propensity score matching, Double ML | +Rs 40 revenue per user |
| **Free delivery** started in Kochi on day 21 | Difference-in-differences, synthetic control | +30% conversion in Kochi (≈ +3.3 points) |

Columns: `user_id, city, day, group, age, past_orders, income_lakhs, loyalty_member, converted, revenue,
pages_viewed, time_on_site`. `pages_viewed` and `time_on_site` have no real effect (used to show multiple-testing correction).

## Project steps → where they are

| Step | File | Function |
|---|---|---|
| 2. Power & sample-size calculator (FastAPI) | `backend/stats_methods.py` | `sample_size` |
| 3. Simulated data, t-test, chi-square, Bonferroni & Benjamini-Hochberg | `backend/generate_data.py`, `backend/stats_methods.py` | `make_data`, `ttest`, `chi_square`, `multiple_testing` |
| 4. Sequential testing (safe peeking, mSPRT) | `backend/stats_methods.py` | `sequential` |
| 5. Bayesian A/B with PyMC (probability B beats A) | `backend/stats_methods.py` | `bayesian` |
| 6. Propensity score matching (DoWhy + EconML), difference-in-differences, synthetic control | `backend/causal_methods.py` | `propensity_matching`, `difference_in_differences`, `synthetic_control` |
| 7. React front end: upload, pick method, plain-English conclusion + chart | `frontend/src/App.jsx` | `App` |

## Architecture

```mermaid
flowchart LR
    U[User] --> R[React app<br/>upload · pick method · see chart]
    R -- HTTP / JSON --> F[FastAPI<br/>main.py]
    F --> S[stats_methods.py<br/>statsmodels · scipy · PyMC]
    F --> C[causal_methods.py<br/>DoWhy · EconML · statsmodels]
    G[generate_data.py] --> D[(data/shop_data.csv)]
    D -- upload --> R
```

Every method returns the same shape, so the front end can show any of them:
`{ "title": ..., "conclusion": "plain-English text", "numbers": {...}, "chart": {...} }`

## API

Interactive docs: **http://localhost:8000/docs** (run the backend first).

| Method | Endpoint | What it does |
|---|---|---|
| POST | `/power` | Sample size. Body: `{"baseline": 0.12, "mde": 0.10, "alpha": 0.05, "power": 0.8}` |
| POST | `/upload` | Upload `shop_data.csv` (form field `file`) |
| GET | `/methods` | List of available methods |
| GET | `/analyze/{method}` | Run a method: `ttest`, `chi_square`, `multiple_testing`, `sequential`, `bayesian`, `propensity_matching`, `difference_in_differences`, `synthetic_control` |

## Results (accuracy check against the true effects)

| Method | Estimate | True value |
|---|---|---|
| Chi-square: conversion lift B vs A | +9.5% (p < 0.0001) | +10% |
| T-test: revenue B vs A | +Rs 9.45 (p < 0.0001) | positive |
| Multiple testing (BH) | converted, revenue significant; pages_viewed, time_on_site not | same |
| Sequential test (mSPRT) | safe to stop on day 6 of 30 | real effect exists |
| Bayesian (PyMC) | P(B > A) = 100%, lift 9.5% | +10% |
| Loyalty: naive difference | Rs 61 (biased) | Rs 40 |
| Loyalty: propensity matching (DoWhy) | Rs 36 | Rs 40 |
| Loyalty: double ML (EconML) | Rs 38 | Rs 40 |
| Free delivery: difference-in-differences | +3.1 points (p = 0.002) | ≈ +3.3 points |
| Free delivery: synthetic control | +2.0 points | ≈ +3.3 points |

Tests: `pytest -v` in `backend/` → **8 passed**.

## How to run

You need **Python 3.13** and **Node.js 18+**.

**1. Backend** (terminal 1)
```cmd
cd backend
py -3.13 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python generate_data.py
uvicorn main:app --reload
```

**2. Frontend** (terminal 2)
```cmd
cd frontend
npm install
npm run dev
```

**3.** Open **http://localhost:5173**, upload `data/shop_data.csv`, pick a method, click **Run analysis**.

**Run the tests**
```cmd
cd backend
venv\Scripts\activate
pytest -v
```
