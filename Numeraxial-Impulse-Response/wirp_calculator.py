"""
Extension of the WIRP curve generated daily by Bloomberg
Constructs curve for any day in the past 25 years
Returns probability forecasts of FED movements
"""

from calendar import monthrange
from datetime import datetime

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns


def softmax(x, alpha=100):
    """
    Standard softmax over negative squared distances.
    """
    x = np.array(x)
    exps = np.exp(-alpha * (x - x.mean())**2)
    return exps / np.sum(exps)

class wirp_month:
    """
    Holds data for calculating implied rates for each month
        in the WIRP analysis.
    """

    def __init__(
        self,
        year: int,
        month: int,
        ff_price: float,
        fomc_month_flag: bool,
        meeting_date: datetime | None = None,
    ):
        self.year = year
        self.month = month
        self.ff_price = ff_price
        self.avg_implied_rate = 100 - ff_price
        self.start_implied_rate = None if fomc_month_flag else self.avg_implied_rate
        self.end_implied_rate = None if fomc_month_flag else self.avg_implied_rate
        self.fomc_month_flag = fomc_month_flag
        self.meeting_date = meeting_date
        self.num_days = monthrange(year, month)[1]
        self.days_left = (
            self.num_days - self.meeting_date.day if fomc_month_flag else None
        )

    def __str__(self):
        str_start = (
            f"{self.month} {self.year} has an implied rate of "
            + f"{np.round(self.avg_implied_rate, 3)}%. "
        )
        if self.fomc_month_flag:
            return (
                str_start
                + f"The FOMC had a meeting on {self.meeting_date}. "
                + f"After the meeting, there were {self.days_left} days left in the month."
            )
        return str_start


class wirp:
    """
    Builds WIRP curve for given date from FED Futures prices (ff_prices)
        and the calendar of FOMC meeting dates (fomc_dates).
    """

    def __init__(self, ff_prices: pd.DataFrame, engine):
        self.ff_prices = ff_prices
        self.t0 = ff_prices.index
        self.futures_codes = {
            "F": (1, "January"),
            "G": (2, "February"),
            "H": (3, "March"),
            "J": (4, "April"),
            "K": (5, "May"),
            "M": (6, "June"),
            "N": (7, "July"),
            "Q": (8, "August"),
            "U": (9, "September"),
            "V": (10, "October"),
            "X": (11, "November"),
            "Z": (12, "December"),
        }

        self.fomc_dates = {}
        self.engine = engine
        self.months = []

    def _tuple_to_year_month(self, date_tuple):
        return pd.Timestamp(year=date_tuple[1], month=date_tuple[0], day=1)

    def _parse_contract(self, contract_str):
        # Strip trailing label
        base = contract_str.split()[0]  # 'FFG02'

        month_code = base[2]  # 3rd character
        year_suffix = base[3:]  # Remaining characters after the month code

        if len(year_suffix) == 2:
            year = 2000 + int(year_suffix)
        elif len(year_suffix) == 1:
            year = 2020 + int(year_suffix)
        else:
            raise ValueError(
                f"Unexpected year suffix length: '{year_suffix}' in contract '{contract_str}'"
            )

        return (month_code, year)

    def _contract_to_date_tuple(self, contract):
        month_code, year = self._parse_contract(contract)
        month = self.futures_codes[month_code][0]
        return (month, year)

    def build_months(self):
        months = []

        #display(self.ff_prices)

        date_tuples = [
            (*self._contract_to_date_tuple(contract), price)
            for (contract, price) in zip(
                self.ff_prices.columns, self.ff_prices.iloc[0, :]
            )
        ]

        min_date = self._tuple_to_year_month(date_tuples[0][0:2])
        max_date = self._tuple_to_year_month(date_tuples[-1][0:2])

        # Build SQL query
        query = f"""
            SELECT meeting_date
            FROM fomc_meeting_dates
            WHERE meeting_date BETWEEN '{min_date.date()}' AND '{max_date.date()}'
            ORDER BY meeting_date
        """

        fomc_df = pd.read_sql(query, self.engine)
        fomc_dates_df = fomc_df["meeting_date"]
        self.fomc_dates = {(date.month, date.year): date.day for date in fomc_dates_df}

        for i in range(len(self.ff_prices.columns)):
            fomc_flag = self.fomc_dates.get(date_tuples[i][0:2], 0)
            meeting_date = (
                datetime(year=date_tuples[i][1], month=date_tuples[i][0], day=fomc_flag)
                if fomc_flag
                else None
            )
            temp = wirp_month(
                date_tuples[i][1],
                date_tuples[i][0],
                date_tuples[i][2],
                fomc_flag,
                meeting_date,
            )

            months.append(temp)

        #for month in months:
        #    print(month)

        self.months = months

    def implied_rates(self):
        """
        Automatically bootstraps start and end rates using only futures-implied rates.
        Implements both backward and forward logic based on the position of the first
        non-FOMC month.
        """

        # Ensure months are built
        if not self.months:
            self.build_months()    

        #[print(m) for m in self.months]

        # STEP 1: Find the index of the first non-FOMC month
        first_non_fomc_idx = next(
            (i for i, m in enumerate(self.months) if not m.fomc_month_flag), None
        )

        if first_non_fomc_idx is None:
            raise ValueError("No non-FOMC month found to initialize implied rate path.")

        # STEP 2: Use that month's avg rate as the first known rate
        base_rate = self.months[first_non_fomc_idx].avg_implied_rate
        self.months[first_non_fomc_idx].start_implied_rate = base_rate
        self.months[first_non_fomc_idx].end_implied_rate = base_rate

        # === STEP 3: Backward pass ===
        for i in reversed(range(0, first_non_fomc_idx)):
            month = self.months[i]
            next_month = self.months[i + 1]

            if not month.fomc_month_flag:
                # Use average directly
                month.start_implied_rate = month.avg_implied_rate
                month.end_implied_rate = month.avg_implied_rate

            else:
                d = month.num_days
                d2 = month.days_left / d
                d1 = 1 - d2

                R_after = next_month.start_implied_rate  # This is R_after in reverse
                R_month = month.avg_implied_rate

                R_before = (R_month - R_after * d2) / d1

                month.start_implied_rate = R_before
                month.end_implied_rate = R_after

        # === STEP 4: Forward pass ===
        for i in range(first_non_fomc_idx + 1, len(self.months)):
            month = self.months[i]
            prev_month = self.months[i - 1]

            if not month.fomc_month_flag:
                # Use average directly
                month.start_implied_rate = month.avg_implied_rate
                month.end_implied_rate = month.avg_implied_rate

            else:
                d = month.num_days
                d2 = month.days_left
                d1 = d - d2

                R_before = prev_month.end_implied_rate
                R_month = month.avg_implied_rate

                R_after = (R_month * d - R_before * d1) / d2 if d2 != 0 else R_before

                month.start_implied_rate = R_before
                month.end_implied_rate = R_after

    def plot_implied_rates(self):
        """
        Plots start and end implied rates per month using a candlestick-style plot.
        """
        if not self.months:
            raise ValueError(
                "No months to plot. Did you forget to run build_months and implied_rates()?"
            )

        fig, ax = plt.subplots(figsize=(12, 6))

        # x-axis values
        months_str = [f"{m.year}-{m.month:02d}" for m in self.months]
        x = np.arange(len(self.months))

        # Candle bodies
        for i, m in enumerate(self.months):
            open_rate = m.start_implied_rate
            close_rate = m.end_implied_rate

            # Color: green if rate rose, red if fell, gray if unchanged
            if close_rate > open_rate:
                color = "green"
            elif close_rate < open_rate:
                color = "red"
            else:
                color = "gray"

            # Draw the "body" of the candle as a vertical line between open and close
            ax.plot([x[i], x[i]], [open_rate, close_rate], color=color, linewidth=6)

            # Optional: Mark FOMC meetings with a dot or vertical line
            if not m.fomc_month_flag:
                ax.scatter(x[i], close_rate, color="black", marker="o", zorder=5)
            if m.fomc_month_flag:
                ax.scatter(x[i], m.avg_implied_rate , color="black", marker="o", zorder=5)

        # Formatting
        ax.set_xticks(x)
        ax.set_xticklabels(months_str, rotation=45, ha="right")
        ax.set_ylabel("Implied Rate (%)")
        ax.set_title(f"Monthly Implied Fed Funds Rates (Start vs. End) - {self.ff_prices.index[0]}")
        ax.grid(True, linestyle="--", alpha=0.4)

        plt.tight_layout()
        plt.show()

    def plot_implied_path_with_effr(self, effr_df=None, figsize=(12, 5), show_legend=True):
        """
        Plots the implied forward path of interest rates from Fed Futures
        and optionally overlays realized EFFR levels from historical data.

        Parameters:
            effr_df (pd.DataFrame): DataFrame with columns ["date", "effr"]
        """
        import matplotlib.pyplot as plt

        if not self.months or not self.months[0].end_implied_rate:
            self.implied_rates()

        # Extract implied path
        meeting_dates = [m.meeting_date for m in self.months if m.fomc_month_flag]
        implied_rates = [m.end_implied_rate for m in self.months if m.fomc_month_flag]

        plt.figure(figsize=figsize)
        plt.plot(meeting_dates, implied_rates, marker='o', label="Implied Rate Path", linewidth=2)

        # Overlay EFFR if available
        if effr_df is not None:
            # Convert to datetime if not already
            effr_df = effr_df.copy()
            effr_df["Effective Date"] = pd.to_datetime(effr_df["Effective Date"])

            # Determine the plotting window
            start_date = min(meeting_dates)
            end_date = max(meeting_dates)

            # Slice to relevant range
            effr_slice = effr_df[(effr_df["Effective Date"] >= start_date) & (effr_df["Effective Date"] <= end_date)]

            # Plot EFFR line
            plt.plot(effr_slice["Effective Date"], effr_slice["Rate (%)"], label="Realized EFFR", linestyle="--", color="gray")

        # Plot styling
        plt.title("Implied Fed Funds Rate Path vs Realized EFFR")
        plt.xlabel("FOMC Meeting Date")
        plt.ylabel("Interest Rate (%)")
        plt.xticks(rotation=45)
        plt.grid(True, linestyle="--", alpha=0.4)

        if show_legend:
            plt.legend()
        plt.tight_layout()
        plt.show()

    def compute_softmax_meeting_probabilities(self, round_to=0.25, lookahead=None, alpha=150):
        """
        Computes softmax-smoothed implied probabilities for all upcoming FOMC meetings.

        Parameters:
            - round_to: Bin spacing in % (e.g. 0.25)
            - lookahead: How many meetings to return. If None, return all.
            - alpha: Softmax sharpness (higher = more confident)
        """
        if not self.months:
            self.build_months()
        if not self.months[0].start_implied_rate:
            self.implied_rates()

        meeting_probs = []

        # Get all FOMC meetings (or limited by lookahead)
        meetings = [m for m in self.months if m.fomc_month_flag]
        if lookahead is not None:
            meetings = meetings[:lookahead]

        for m in meetings:
            R_before = m.start_implied_rate
            R_after = m.end_implied_rate

            # Round current rate and define bin range
            R_base = round(R_before / round_to) * round_to
            bins = np.round(np.arange(R_base - 0.50, R_base + 1.00, round_to), 3)

            # Apply softmax over negative squared distances
            probs = softmax(bins - R_after, alpha=alpha)

            # Assemble into DataFrame
            df = pd.DataFrame({
                "meeting_date": m.meeting_date.strftime("%Y-%m-%d"),
                "current_rate": R_before,
                "expected_rate": R_after,
                "target_rate": bins,
                "probability": probs
            })

            meeting_probs.append(df)

        out_df = pd.concat(meeting_probs, ignore_index=True)

        return out_df

def plot_probability_paths(df, title="Fed Rate Hike Probabilities Over Time"):
    """
    Plots a layered scatter plot where each dot shows the probability of
    a specific rate outcome at a future FOMC meeting.
    """
    df_plot = df.copy()
    df_plot["meeting_date"] = pd.to_datetime(df_plot["meeting_date"])

    plt.figure(figsize=(14, 6))
    scatter = sns.scatterplot(
        data=df_plot,
        x="meeting_date",
        y="target_rate",
        size="probability",
        hue="probability",
        sizes=(10, 300),
        palette="viridis",
        legend="brief",
        edgecolor="black",
    )

    plt.title(title, fontsize=14)
    plt.xlabel("FOMC Meeting Date")
    plt.ylabel("Target Rate (%)")
    plt.xticks(rotation=45)
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout()
    plt.legend(title="Probability", bbox_to_anchor=(1.05, 1), loc="upper left")
    plt.show()

def plot_probability_curves(df, title="Probability Path by Target Rate"):
    """
    Plots probability paths for each target rate over time.
    Each line corresponds to a target rate and shows its
    implied probability across FOMC meetings.
    """
    import matplotlib.pyplot as plt
    import seaborn as sns

    df_plot = df.copy()
    df_plot["meeting_date"] = pd.to_datetime(df_plot["meeting_date"])

    # Pivot: index = meeting_date, columns = target_rate, values = probability
    df_pivot = df_plot.pivot(index="meeting_date", columns="target_rate", values="probability")
    df_pivot = df_pivot.sort_index()  # ensure meetings are chronological

    plt.figure(figsize=(14, 6))
    for col in df_pivot.columns:
        plt.plot(df_pivot.index, df_pivot[col], label=f"{col:.2f}%", marker='o')

    plt.title(title)
    plt.xlabel("FOMC Meeting Date")
    plt.ylabel("Implied Probability")
    plt.xticks(rotation=45)
    plt.grid(True, linestyle="--", alpha=0.4)
    plt.legend(title="Target Rate", bbox_to_anchor=(1.05, 1), loc="upper left")
    plt.tight_layout()
    plt.show()
