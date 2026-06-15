"""
Accesses corp bond data using provided API key.
Feeds data into pSQL database, accessed remotely.
Cleans and organizes the data for easy future access.
"""

import os

import pandas as pd
import psycopg2
import requests
from dotenv import load_dotenv
from eodhd import APIClient
from sqlalchemy import create_engine

# Loads in relevant login info.
load_dotenv()

host = os.getenv("PGHOST")
port = os.getenv("PGPORT")
dbname = os.getenv("PGDATABASE")
user = os.getenv("PGUSER")
password = os.getenv("PGPASSWORD")

# Update parameters for personal specifications
START = "1975-01-01"
END = "2024-12-31"

# Connection to psql server and engine
conn = psycopg2.connect(
    host=host,
    port=port,
    dbname=dbname,
    user=user,
    password=password,
)

engine = create_engine(
    f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}"
)

api_key = os.getenv("API")
api = APIClient(api_key)

url = f"https://eodhd.com/api/exchange-symbol-list/BOND?api_token={api_key}&fmt=json"
tickers = requests.get(url, timeout=10).json()
tickers_df = pd.json_normalize(tickers)
cbonds = tickers_df["Code"]

restart_idx = 9895
errors = 0
trouble_bonds = []

# CRITICAL: RESTART TOMORROW ONCE API THROTTLE LIMIT RESETS
for i, cbond in enumerate(cbonds[restart_idx:]):
    count = i + restart_idx
    print(
        f"Pulling {cbond} - {( (count+1) / len(cbonds) ) * 100:3f}% done ({count+1:,} / {len(cbonds):,})"
    )

    try:
        sym_url = f"https://eodhd.com/api/bond-fundamentals/{cbond}?api_token={api_key}&fmt=json"
        response = requests.get(sym_url, timeout=10)
        sym_call = response.json()

        prices = api.get_eod_historical_stock_market_data(
            symbol=f"{cbond}.BOND",
            period="d",
            from_date=START,
            to_date=END,
            order="a",
        )

    # In case ticker has no data in range
    except Exception as e:
        if response.status_code == 402:
            print(f"DAILY API LIMIT REACHED for {cbond}")
            break
        else:
            print(f"Error pulling {cbond}: {e}")
            errors += 1
            trouble_bonds.append(cbond)
            continue

    sym = pd.json_normalize(sym_call)
    sym.to_sql("cbond_sym", engine, if_exists="append", index=False)
    prices_df = pd.json_normalize(prices)
    prices_df.insert(0, "ISIN", cbond)
    prices_df.to_sql("cbond_prices", engine, if_exists="append", index=False)

print("Corporate bond data summary:")

for tb in trouble_bonds:
    print(f"Had an error pulling {tb}")
