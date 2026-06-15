"""
Accesses macro data using provided API key.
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

load_dotenv()

host = os.getenv("PGHOST")
port = os.getenv("PGPORT")
dbname = os.getenv("PGDATABASE")
user = os.getenv("PGUSER")
password = os.getenv("PGPASSWORD")

START = "2000-01-01"
END = "2024-12-31"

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

VAP_GDP = "value_added_percent_gdp"
OGSP_GDP = "of_goods_services_percent_gdp"

indicators = [
    "real_interest_rate",
    "inflation_consumer_prices_annual",
    "consumer_price_index",
    "gdp_current_usd",
    "gdp_per_capita_usd",
    "gdp_growth_annual",
    "debt_percent_gdp",
    f"agriculture_{VAP_GDP}",
    f"industry_{VAP_GDP}",
    f"services_{VAP_GDP}",
    f"exports_{OGSP_GDP}",
    f"imports_{OGSP_GDP}",
    "cash_surplus_deficit_percent_gdp",
    "market_cap_domestic_companies_percent_gdp",
    "high_technology_exports_percent_total",
    "unemployment_total_percent",
]

for indicator in indicators:
    macro_url = f"https://eodhd.com/api/macro-indicator/USA?indicator={indicator}&api_token={api_key}&from={START}&to={END}"
    macro_call = requests.get(macro_url, timeout=10).json()

    if macro_call:
        macro_df = pd.json_normalize(macro_call)
        macro_df.insert(0, "indicator", indicator)
        macro_df.to_sql("macro_indicators", engine, if_exists="append", index=False)

    print(f"Pulling {indicator}")
