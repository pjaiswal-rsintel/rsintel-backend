from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
import os
from pathlib import Path

# Import services - works when main.py is in backend/
from app.services.rs_calculator import (
    calculate_rs_rankings,
    get_rs_data,
    load_nse_universe
)

app = FastAPI(title="RSIntel API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global cache
latest_rankings = None
last_updated = None

# Data path
DATA_DIR = Path(os.getenv("DATA_DIR", "data")).resolve()
CSV_PATH = DATA_DIR / "EQUITY_L.csv"

@app.get("/")
async def root():
    return {
        "message": "RSIntel API is running ✅",
        "status": "healthy",
        "time": datetime.now().strftime("%Y-%m-%d %H:%M IST"),
        "data_path": str(CSV_PATH)
    }

@app.get("/api/v1/rankings/top")
async def get_top_rankings(limit: int = 20, min_stability: float = 0.0):
    global latest_rankings, last_updated

    if latest_rankings is None:
        print("Computing RS rankings for the first time...")
        if not CSV_PATH.exists():
            raise FileNotFoundError(f"EQUITY_L.csv not found at: {CSV_PATH}")

        symbols = load_nse_universe(str(CSV_PATH), candidate_n=1200)
        closes, volumes = get_rs_data(symbols, days=200)
        latest_rankings = calculate_rs_rankings(closes, volumes, min_avg_volume=200000)
        last_updated = datetime.now()

    filtered = latest_rankings[latest_rankings['stability'] >= min_stability]

    return {
        "data": filtered.head(limit).to_dict(orient="records"),
        "total": len(filtered),
        "last_updated": last_updated.strftime("%Y-%m-%d %H:%M IST") if last_updated else None
    }

@app.get("/api/v1/leadership")
async def get_leadership(min_stability: float = 60.0, limit: int = 50):
    global latest_rankings, last_updated

    if latest_rankings is None:
        print("Computing RS rankings for leadership...")
        if not CSV_PATH.exists():
            raise FileNotFoundError(f"EQUITY_L.csv not found at: {CSV_PATH}")

        symbols = load_nse_universe(str(CSV_PATH), candidate_n=1200)
        closes, volumes = get_rs_data(symbols, days=200)
        latest_rankings = calculate_rs_rankings(closes, volumes, min_avg_volume=200000)
        last_updated = datetime.now()

    leadership = latest_rankings[latest_rankings['stability'] >= min_stability]

    return {
        "data": leadership.head(limit).to_dict(orient="records"),
        "total": len(leadership),
        "last_updated": last_updated.strftime("%Y-%m-%d %H:%M IST") if last_updated else None
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    print(f"Starting RSIntel API on http://0.0.0.0:{port}")
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
