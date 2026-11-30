"""FastAPI app: upload the CSV, then call any method. Interactive docs at http://localhost:8000/docs"""
import io

import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import causal_methods
import stats_methods

app = FastAPI(title="Experimentation & Causal Inference Platform")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

REQUIRED_COLUMNS = {"city", "day", "group", "age", "past_orders", "income_lakhs",
                    "loyalty_member", "converted", "revenue", "pages_viewed", "time_on_site"}
data = {"df": None}  # the uploaded dataset is kept in memory

METHODS = {
    "ttest": stats_methods.ttest,
    "chi_square": stats_methods.chi_square,
    "multiple_testing": stats_methods.multiple_testing,
    "sequential": stats_methods.sequential,
    "bayesian": stats_methods.bayesian,
    "propensity_matching": causal_methods.propensity_matching,
    "difference_in_differences": causal_methods.difference_in_differences,
    "synthetic_control": causal_methods.synthetic_control,
}


class PowerInput(BaseModel):
    baseline: float = 0.12   # current conversion rate, e.g. 0.12 = 12%
    mde: float = 0.10        # smallest relative lift you care about, e.g. 0.10 = +10%
    alpha: float = 0.05
    power: float = 0.80


@app.get("/")
def home():
    return {"message": "API is running. Open /docs to try the endpoints."}


@app.post("/power")
def power(inp: PowerInput):
    if not 0 < inp.baseline < 1:
        raise HTTPException(400, "baseline must be between 0 and 1")
    return stats_methods.sample_size(inp.baseline, inp.mde, inp.alpha, inp.power)


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    df = pd.read_csv(io.BytesIO(await file.read()))
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise HTTPException(400, f"CSV is missing columns: {sorted(missing)}")
    data["df"] = df
    return {"rows": len(df), "columns": list(df.columns)}


@app.get("/methods")
def methods():
    return list(METHODS)


@app.get("/analyze/{method}")
def analyze(method: str):
    if data["df"] is None:
        raise HTTPException(400, "Upload data/shop_data.csv first (POST /upload).")
    if method not in METHODS:
        raise HTTPException(404, f"Unknown method. Choose one of {list(METHODS)}")
    return METHODS[method](data["df"])
