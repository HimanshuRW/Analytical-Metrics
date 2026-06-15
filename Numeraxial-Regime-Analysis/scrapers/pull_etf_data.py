"""
Accesses ETF data using provided API key.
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
START = "2006-01-01"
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

# etf_codes = ["SPY", "DIA", "QQQ", "IWM"]
# etf_codes = ["BIL", "SGOV", "VBIL", "SHV", "TBLL", "VGSH", "SCHO"]
etf_codes = ["MBB", "VMBS", "SPMB"]

for ticker in etf_codes:
    print(f"Pulling {ticker}")

    try:
        prices = api.get_eod_historical_stock_market_data(
            symbol=ticker,
            period="d",
            from_date=START,
            to_date=END,
            order="a",
        )

    # In case ticker has no data in range
    except Exception as e:
        print(f"Error pulling {ticker}: {e}")
        continue

    prices_df = pd.json_normalize(prices)
    prices_df.insert(0, "ticker", ticker)
    prices_df.to_sql("etf_levels", engine, if_exists="append", index=False)
