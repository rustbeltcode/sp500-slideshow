"""Run this daily to refresh data.js for the slideshow.

Setup (once):   pip install yfinance pandas requests lxml
Run:            python update_data.py
Then open index.html (or just refresh it if already open).
"""
import io
import json
import datetime as dt

import pandas as pd
import requests
import yfinance as yf

WIKI = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
BATCH = 50
PERIOD = "5mo"


CSV = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"


def load_table():
    """Try the CSV first; fall back to Wikipedia if it fails."""
    try:
        text = requests.get(CSV, timeout=30).text
        df = pd.read_csv(io.StringIO(text))
        df = df.rename(columns={"Name": "Security", "Sector": "GICS Sector"})
        if {"Symbol", "Security", "GICS Sector"} <= set(df.columns) and len(df) > 400:
            print("List source: GitHub CSV")
            return df
    except Exception as e:
        print("CSV source failed:", e)
    print("List source: Wikipedia")
    html = requests.get(WIKI, headers={"User-Agent": "Mozilla/5.0"}, timeout=30).text
    return pd.read_html(io.StringIO(html))[0]


def constituents():
    df = load_table()
    out = []
    for _, r in df.iterrows():
        sym = str(r["Symbol"]).strip()
        out.append({
            "t": sym,                          # display ticker
            "y": sym.replace(".", "-"),        # Yahoo format (BRK.B -> BRK-B)
            "n": str(r["Security"]),
            "s": str(r["GICS Sector"]),
        })
    return out


def main():
    stocks = constituents()
    print(f"{len(stocks)} tickers found. Downloading {PERIOD} of daily data...")
    result = []
    for start in range(0, len(stocks), BATCH):
        batch = stocks[start:start + BATCH]
        data = yf.download(
            [s["y"] for s in batch],
            period=PERIOD,
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            progress=False,
            threads=True,
        )
        top = set(data.columns.get_level_values(0)) if len(data) else set()
        for s in batch:
            if s["y"] not in top:
                print("  skipped (no data):", s["t"])
                continue
            df = data[s["y"]].dropna(subset=["Open", "High", "Low", "Close"])
            if df.empty:
                print("  skipped (empty):", s["t"])
                continue
            rows = [
                [idx.strftime("%Y-%m-%d"),
                 round(float(r.Open), 2), round(float(r.High), 2),
                 round(float(r.Low), 2), round(float(r.Close), 2),
                 int(r.Volume) if pd.notna(r.Volume) else 0]
                for idx, r in df.iterrows()
            ]
            result.append({"t": s["t"], "n": s["n"], "s": s["s"], "d": rows})
        print(f"  done {min(start + BATCH, len(stocks))}/{len(stocks)}")

    payload = {"updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "stocks": result}
    with open("data.js", "w", encoding="utf-8") as f:
        f.write("window.SP500_DATA = " + json.dumps(payload, separators=(",", ":")) + ";")
    print(f"Wrote data.js with {len(result)} stocks.")


if __name__ == "__main__":
    main()
