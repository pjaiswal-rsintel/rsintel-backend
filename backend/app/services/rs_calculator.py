# backend/app/services/rs_calculator.py
from pathlib import Path
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime
from typing import List, Tuple

# Get project root dynamically (works both locally and on Render)
PROJECT_ROOT = Path(__file__).parent.parent.parent  # backend/
DATA_DIR = PROJECT_ROOT / "data"


def load_nse_universe(csv_path: str = None, candidate_n: int = 1200) -> List[str]:
    """Load symbols from EQUITY_L.csv with proper path handling"""
    if csv_path is None:
        csv_path = DATA_DIR / "EQUITY_L.csv"
    else:
        csv_path = Path(csv_path)

    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    df = pd.read_csv(csv_path)
    df.columns = [col.strip() for col in df.columns]

    valid_symbols = df['SYMBOL'].dropna().astype(str).str.strip()
    valid_symbols = valid_symbols[valid_symbols.str.len() > 1]

    symbols = valid_symbols.tolist()[:candidate_n]
    symbols_ns = [sym + ".NS" for sym in symbols if not sym.endswith(".NS")]
    return symbols_ns


def get_rs_data(symbols: List[str], benchmark: str = "^NSEI", days: int = 200):
    """Download price and volume data using yfinance"""
    print(f"Downloading data for {len(symbols)} stocks + benchmark...")

    all_tickers = symbols + [benchmark]

    data = yf.download(
        tickers=all_tickers,
        period=f"{days}d",
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=True
    )

    closes_list = []
    volumes_list = []

    for ticker in all_tickers:
        if ticker in data.columns.get_level_values(0):
            closes_list.append(data[ticker]['Close'].rename(ticker))
            if 'Volume' in data[ticker].columns:
                volumes_list.append(data[ticker]['Volume'].rename(ticker))

    closes = pd.concat(closes_list, axis=1)
    volumes = pd.concat(volumes_list, axis=1) if volumes_list else pd.DataFrame()

    closes = closes.dropna(how='all')
    return closes, volumes


def calculate_rs_rankings(closes: pd.DataFrame, volumes: pd.DataFrame = None,
                         period_short: int = 65,
                         period_long: int = 125,
                         weight_short: float = 0.75,
                         min_avg_volume: int = 200000) -> pd.DataFrame:

    if closes.empty:
        raise ValueError("No price data available")

    benchmark = "^NSEI"
    all_symbols = [col for col in closes.columns if col != benchmark]

    # Liquidity filter
    if volumes is not None and not volumes.empty:
        avg_volume = volumes[all_symbols].tail(20).mean()
        liquid_mask = avg_volume >= min_avg_volume
        liquid_symbols = avg_volume[liquid_mask].sort_values(ascending=False).index.tolist()

        print(f"After liquidity filter (>= {min_avg_volume:,} avg vol): {len(liquid_symbols)} stocks remain")
    else:
        liquid_symbols = all_symbols

    # Limit to top 750 most liquid stocks
    symbols = liquid_symbols[:750]

    # RS Calculation
    rs_short = (closes.iloc[-1] / closes.iloc[-period_short]) / \
               (closes[benchmark].iloc[-1] / closes[benchmark].iloc[-period_short])

    rs_long = (closes.iloc[-1] / closes.iloc[-period_long]) / \
              (closes[benchmark].iloc[-1] / closes[benchmark].iloc[-period_long])

    rs_score = (rs_short * weight_short) + (rs_long * (1 - weight_short))

    mkt_percentile = rs_score.rank(pct=True) * 100

    # Stability calculation
    stability = []
    for sym in symbols:
        if sym == benchmark:
            stability.append(100.0)
            continue
        recent_ratio = (closes[sym][-40:] / closes[benchmark][-40:]).pct_change().dropna()
        stab = (recent_ratio > 0).mean() * 100 if len(recent_ratio) > 0 else 0.0
        stability.append(round(stab, 2))

    result = pd.DataFrame({
        'symbol': [s.replace('.NS', '') for s in symbols],
        'rs_score': rs_score[symbols].round(4),
        'mkt_percentile': mkt_percentile[symbols].round(2),
        'stability': stability
    }).sort_values('rs_score', ascending=False).reset_index(drop=True)

    return result


# Test block - works when running the file directly
if __name__ == "__main__":
    symbols = load_nse_universe(candidate_n=1200)

    closes, volumes = get_rs_data(symbols, days=200)
    rankings = calculate_rs_rankings(closes, volumes, min_avg_volume=200000)

    print("\n=== Top 15 RS Stocks ===\n")
    print(rankings.head(15)[['symbol', 'rs_score', 'mkt_percentile', 'stability']])

    print(f"\nTotal stocks ranked: {len(rankings)}")
    print(f"Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M IST')}")
