"""Deterministic synthetic credit-history generator for SmartKhata risk modeling."""

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from app.ml.features import FEATURES, build_rows

_TYPICAL_AMOUNTS = [150, 300, 500, 800, 1200, 2000]
_OUTPUT_PATH = Path(__file__).resolve().parent / "synthetic_credit_history.csv"


def make_customers(n: int = 300) -> pd.DataFrame:
    """Generate n synthetic customers with hidden reliability and typical credit size."""
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "customer_id": np.arange(1, n + 1),
            "reliability": rng.beta(4, 2, size=n),
            "typical_amount": rng.choice(_TYPICAL_AMOUNTS, size=n),
        }
    )


def simulate(customers: pd.DataFrame, months: int = 18) -> pd.DataFrame:
    """Simulate sequential ledger history over `months` and extract leak-free ML rows."""
    rng = np.random.default_rng(42)
    start_day = date(2024, 7, 1)
    end_day = start_day + timedelta(days=30 * months)
    all_rows: list[dict[str, Any]] = []

    for row in customers.itertuples(index=False):
        cust_id = int(row.customer_id)
        reliability = float(row.reliability)
        typical = float(row.typical_amount)

        entries: list[dict[str, Any]] = []
        entry_id = 1
        current_day = start_day + timedelta(days=int(rng.integers(0, 20)))
        open_balance = 0.0

        while current_day < end_day:
            scale = float(rng.choice([0.5, 1.0, 1.0, 1.25, 1.75]))
            amt_val = max(50, int(round((typical * scale) / 10.0) * 10))
            amount = Decimal(f"{amt_val}.00")

            entries.append(
                {
                    "id": entry_id,
                    "type": "credit",
                    "amount": amount,
                    "date": current_day,
                }
            )
            entry_id += 1

            # Late risk rises with lower hidden reliability, oversized tickets, and open dues.
            stress = 0.12 * max(0.0, scale - 1.0) + 0.10 * min(2.0, open_balance / typical)
            late_prob = min(0.9, max(0.05, (1.0 - reliability) + stress))
            is_delayed = rng.random() < late_prob

            if not is_delayed:
                repay_date = current_day + timedelta(days=int(rng.integers(3, 28)))
                if repay_date <= end_day:
                    entries.append(
                        {
                            "id": entry_id,
                            "type": "payment",
                            "amount": amount,
                            "date": repay_date,
                        }
                    )
                    entry_id += 1
                else:
                    open_balance += amt_val
            else:
                if rng.random() < 0.75:
                    repay_date = current_day + timedelta(days=int(rng.integers(33, 75)))
                    if repay_date <= end_day:
                        entries.append(
                            {
                                "id": entry_id,
                                "type": "payment",
                                "amount": amount,
                                "date": repay_date,
                            }
                        )
                        entry_id += 1
                    else:
                        open_balance += amt_val
                else:
                    open_balance += amt_val

            current_day += timedelta(days=int(rng.integers(12, 36)))

        for feat_row in build_rows(entries, end_day, late_days=30):
            all_rows.append({"customer_id": cust_id, **feat_row})

    columns = [*FEATURES, "customer_id", "day", "late"]
    return pd.DataFrame(all_rows, columns=columns)


def main() -> None:
    """Generate and save the synthetic training dataset CSV."""
    customers = make_customers(n=300)
    df = simulate(customers, months=18)
    df.to_csv(_OUTPUT_PATH, index=False)
    print(f"Saved {len(df)} rows x {df.shape[1]} cols (late_rate={df['late'].mean():.3f})")


if __name__ == "__main__":
    main()
