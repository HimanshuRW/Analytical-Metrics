"""
Accesses govt bond data using provided API key.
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

gbonds = ["1M", "3M", "6M", "1Y", "3Y", "5Y", "10Y"]

for gbond in gbonds:
    gbond_url = (
        f"https://eodhd.com/api/eod/US{gbond}.GBOND?api_token={api_key}&fmt=json"
    )
    gbond_call = requests.get(gbond_url, timeout=10).json()

    if gbond_call:
        macro_df = pd.json_normalize(gbond_call)
        macro_df.insert(0, "tenor", gbond)
        macro_df.to_sql("g_bonds", engine, if_exists="append", index=False)

    print(f"Pulling US{gbond} bond")
