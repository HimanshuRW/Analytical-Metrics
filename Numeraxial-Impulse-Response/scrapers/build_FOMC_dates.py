"""
Basic scraper to pull FOMC meeting dates and build a calendar for
    historical WIRP modeling.
"""

import os
import re
from calendar import month_name
from datetime import datetime

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from sqlalchemy import create_engine

# Loads in relevant login info.
load_dotenv()

host = os.getenv("PGHOST")
port = os.getenv("PGPORT")
dbname = os.getenv("PGDATABASE")
user = os.getenv("PGUSER")
password = os.getenv("PGPASSWORD")

engine = create_engine(
    f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{dbname}"
)

years = np.arange(2000, 2020, 1)

# Establish connection to given NBA play-by-play page
options = Options()
options.add_argument("--headless")
options.add_argument("--disable-gpu")
driver = webdriver.Chrome(options=options)


meeting_dates = []


def parse_fomc_date(date_str):
    # Example input: "April/May 30-1 Meeting - 2013"

    # Extract year
    year = int(re.search(r"- (\d{4})$", date_str).group(1))

    # Extract date part before "Meeting"
    date_part = date_str.split("Meeting")[0].strip()

    # Handle month(s)
    month_match = re.match(r"^([A-Za-z]+)(?:/([A-Za-z]+))?", date_part)
    month1 = month_match.group(1)
    month2 = month_match.group(2)

    # Find all days
    day_matches = re.findall(r"(\d{1,2})", date_part)
    day = int(day_matches[-1])  # Use last day if range like 27-28

    # Use second month if there's a slash, else use first
    month = month2 if month2 else month1

    # Normalize month capitalization
    month = month.capitalize()

    return (month, day, year)


# Normalize month strings and convert to datetime
def tuple_to_date(t):
    month_str, day, year = t
    # Ensure consistent formatting (e.g., "Feb" -> "February")
    try:
        return datetime.strptime(f"{month_str} {day} {year}", "%B %d %Y")
    except ValueError:
        return datetime.strptime(f"{month_str} {day} {year}", "%b %d %Y")


for year in years:
    fomc_historical_url = (
        f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{year}.htm"
    )

    driver.get(fomc_historical_url)

    try:
        element = WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, '//*[@id="article"]'))
        )
        curr = driver.find_element(By.XPATH, '//*[@id="article"]')
    except:
        break
    page = driver.page_source
    soup = BeautifulSoup(page, "lxml")

    dates = soup.find_all("h5")
    for date in dates:
        if "Meeting" not in date.string:
            continue

        # print(tuple_to_date(parse_fomc_date(date.string)))
        meeting_dates.append(tuple_to_date(parse_fomc_date(date.string)))

fomc_modern_url = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"

driver.get(fomc_modern_url)

element = WebDriverWait(driver, 10).until(
    EC.presence_of_element_located(
        (By.XPATH, '//*[@id="article"]/div[7]/div[9]/div[1]/strong')
    )
)
curr = driver.find_element(By.XPATH, '//*[@id="article"]/div[7]/div[9]/div[1]/strong')
page = driver.page_source
soup = BeautifulSoup(page, "lxml")

panels = soup.find_all("div", class_="panel panel-default")

for panel in panels:
    heading = panel.find("div", class_="panel-heading")
    if not heading:
        continue
    year_match = re.search(r"\b(20\d{2})\b", heading.text)
    if not year_match:
        continue
    year = int(year_match.group(1))

    meeting_divs = panel.select("div.row.fomc-meeting")

    for div in meeting_divs:
        try:
            # Month
            month_div = div.find("div", class_=re.compile("fomc-meeting__month"))
            if not month_div:
                continue
            month = month_div.get_text(strip=True)

            # Day (take the last day of range like "30-31", "6-7", etc.)
            date_div = div.find("div", class_="fomc-meeting__date")
            date_str = date_div.get_text(strip=True).replace("*", "")
            day = int(date_str.split("-")[-1])

            # Fix cases like "Apr/May" (take the last month)
            month = month.split("/")[-1].strip()

            # Convert to datetime object
            try:
                dt = datetime.strptime(f"{month} {day} {year}", "%B %d %Y")
            except ValueError:
                dt = datetime.strptime(f"{month} {day} {year}", "%b %d %Y")

            meeting_dates.append(dt)

        except Exception as e:
            print(f"Error parsing meeting block: {e}")

driver.quit()

meeting_dates = pd.Series(meeting_dates)
meeting_dates.to_sql("fomc_meeting_dates", engine, if_exists="append", index=False)
