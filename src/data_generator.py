"""Synthetic banking transaction simulator for Credit Card Fraud Pattern Analysis.

Generates realistic cardholder profiles, merchant metadata, and 50,000+ raw
transactions with:
  - Realistic class imbalance (~1.6% labelled fraud)
  - Multi-pattern fraud scenarios (velocity bursts, amount spikes, midnight CNP,
    impossible physical travel, and micro-probe cashouts)
  - Explicit midnight-boundary attack sequences (23:56 -> 00:03)
  - Realistic data-quality defects (exact & near-duplicate retries, negative
    amounts, mixed timestamp formats, casing drift, and null geo fields)
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List, Tuple
import numpy as np
import pandas as pd

from src.config import (
    END_DATE,
    N_BASELINE_TXNS,
    N_CARDHOLDERS,
    N_MERCHANTS,
    RANDOM_SEED,
    RAW_DIR,
    START_DATE,
)

# Real-world city coordinates (US/Global hubs) for genuine haversine travel checks
CITIES: List[Tuple[str, float, float, str]] = [
    ("New York", 40.7128, -74.0060, "US"),
    ("Chicago", 41.8781, -87.6298, "US"),
    ("San Francisco", 37.7749, -122.4194, "US"),
    ("Austin", 30.2672, -97.7431, "US"),
    ("Miami", 25.7617, -80.1918, "US"),
    ("Seattle", 47.6062, -122.3321, "US"),
    ("Boston", 42.3601, -71.0589, "US"),
    ("Denver", 39.7392, -104.9903, "US"),
    ("Atlanta", 33.7490, -84.3880, "US"),
    ("Los Angeles", 34.0522, -118.2437, "US"),
    ("London", 51.5074, -0.1278, "UK"),
    ("Toronto", 43.6532, -79.3832, "CA"),
    ("Singapore", 1.3521, 103.8198, "SG"),
    ("Frankfurt", 50.1109, 8.6821, "DE"),
]

MCC_CATALOG: List[Tuple[str, str, float, float, str]] = [
    ("5411", "Grocery & Supermarkets", 58.0, 0.55, "Low"),
    ("5812", "Dining & Restaurants", 42.0, 0.60, "Low"),
    ("5541", "Fuel & Service Stations", 48.0, 0.40, "Low"),
    ("5912", "Pharmacy & Healthcare", 36.0, 0.55, "Low"),
    ("4121", "Transit & Rideshare", 24.0, 0.50, "Low"),
    ("5651", "Apparel & Department", 95.0, 0.65, "Medium"),
    ("4511", "Airlines & Travel", 340.0, 0.60, "Medium"),
    ("7011", "Hotels & Lodging", 220.0, 0.55, "Medium"),
    ("5732", "Electronics & Gadgets", 260.0, 0.70, "High"),
    ("5816", "Digital Goods & Gaming", 45.0, 0.75, "High"),
    ("5944", "Luxury Retail", 410.0, 0.72, "High"),
    ("6051", "Wire & Quasi-Cash", 300.0, 0.68, "High"),
]

MERCHANT_PREFIXES = [
    "Apex", "Metro", "Horizon", "Summit", "Vertex", "BlueLine", "NorthStar",
    "Pacific", "Crescent", "Harbor", "Atlas", "Vanguard", "Prime", "Unity",
    "Beacon", "Sterling", "Crown", "Cascade", "Orbit", "Keystone",
]
MERCHANT_SUFFIXES = [
    "Mart", "Hub", "Direct", "Exchange", "Supply", "Market", "Outlet",
    "Terminal", "Plaza", "Point", "Works", "Express", "Group", "Store",
]


def _build_cardholders(rng: np.random.Generator) -> pd.DataFrame:
    city_indices = rng.integers(0, 10, size=N_CARDHOLDERS)  # Primary domestic base
    tiers = rng.choice(
        ["Classic", "Gold", "Platinum", "Signature"],
        size=N_CARDHOLDERS,
        p=[0.42, 0.30, 0.20, 0.08],
    )
    tier_limits = {
        "Classic": (2500, 6000),
        "Gold": (6000, 15000),
        "Platinum": (15000, 35000),
        "Signature": (35000, 75000),
    }
    networks = rng.choice(["VISA", "MASTERCARD", "AMEX"], size=N_CARDHOLDERS, p=[0.52, 0.36, 0.12])

    rows = []
    for i in range(N_CARDHOLDERS):
        city, lat, lon, _ = CITIES[city_indices[i]]
        tier = tiers[i]
        lo, hi = tier_limits[tier]
        limit = int(rng.integers(lo, hi + 1) // 100 * 100)
        rows.append(
            {
                "card_id": f"CARD_{100001 + i}",
                "customer_id": f"CUST_{200001 + i}",
                "card_network": networks[i],
                "card_tier": tier,
                "home_city": city,
                "home_lat": lat,
                "home_lon": lon,
                "credit_limit_usd": limit,
                "avg_monthly_spend_usd": round(limit * rng.uniform(0.14, 0.42), 2),
                "account_age_months": int(rng.integers(3, 132)),
                "is_enrolled_3ds": int(rng.random() < 0.84),
            }
        )
    return pd.DataFrame(rows)


def _build_merchants(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for i in range(N_MERCHANTS):
        mcc_code, mcc_cat, base_amt, sigma, risk_tier = MCC_CATALOG[
            int(rng.choice(len(MCC_CATALOG)))
        ]
        city, lat, lon, country = CITIES[int(rng.integers(0, len(CITIES)))]
        name = f"{MERCHANT_PREFIXES[i % len(MERCHANT_PREFIXES)]} {MERCHANT_SUFFIXES[(i * 7) % len(MERCHANT_SUFFIXES)]} #{100 + i}"
        rows.append(
            {
                "merchant_id": f"MER_{5001 + i}",
                "merchant_name": name,
                "mcc_code": mcc_code,
                "mcc_category": mcc_cat,
                "merchant_city": city,
                "merchant_lat": lat,
                "merchant_lon": lon,
                "merchant_country": country,
                "risk_tier": risk_tier,
                "_base_amt": base_amt,
                "_sigma": sigma,
            }
        )
    return pd.DataFrame(rows)


def _sample_daytime_hour(rng: np.random.Generator) -> Tuple[int, int, int]:
    # Realistic diurnal spending curve peaking 11:00–20:00
    hour_weights = np.array([
        0.008, 0.005, 0.004, 0.004, 0.006, 0.012,
        0.025, 0.042, 0.058, 0.068, 0.072, 0.078,
        0.082, 0.075, 0.068, 0.066, 0.068, 0.074,
        0.076, 0.064, 0.046, 0.032, 0.022, 0.015,
    ])
    hour_weights = hour_weights / hour_weights.sum()
    hour = int(rng.choice(24, p=hour_weights))
    minute = int(rng.integers(0, 60))
    second = int(rng.integers(0, 60))
    return hour, minute, second


def _make_txn(
    txn_num: int,
    card: Dict,
    merch: Dict,
    ts: datetime,
    amount: float,
    channel: str,
    city: str,
    lat: float,
    lon: float,
    auth_method: str,
    is_foreign_ip: int,
    is_fraud: int,
    fraud_pattern: str,
) -> Dict:
    return {
        "txn_id": f"TXN_{txn_num:07d}",
        "card_id": card["card_id"],
        "merchant_id": merch["merchant_id"],
        "txn_timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
        "amount_usd": round(float(amount), 2),
        "currency": "USD",
        "channel": channel,
        "txn_city": city,
        "txn_lat": lat,
        "txn_lon": lon,
        "auth_method": auth_method,
        "is_foreign_ip": int(is_foreign_ip),
        "is_fraud_label": int(is_fraud),
        "injected_pattern": fraud_pattern,
    }


def generate_raw_dataset(seed: int = RANDOM_SEED) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Generate and persist raw cardholder, merchant, and transaction CSV files."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    cardholders_df = _build_cardholders(rng)
    merchants_df = _build_merchants(rng)

    cards_list = cardholders_df.to_dict("records")
    merch_list = merchants_df.to_dict("records")
    high_risk_merch = [m for m in merch_list if m["risk_tier"] == "High"]
    low_med_merch = [m for m in merch_list if m["risk_tier"] != "High"]

    start_dt = datetime.strptime(START_DATE, "%Y-%m-%d")
    end_dt = datetime.strptime(END_DATE, "%Y-%m-%d")
    total_days = (end_dt - start_dt).days + 1

    tier_spend_mult = {"Classic": 0.85, "Gold": 1.05, "Platinum": 1.35, "Signature": 1.75}
    city_lookup = {c[0]: (c[1], c[2], c[3]) for c in CITIES}

    txns: List[Dict] = []
    txn_counter = 1

    # 1. Baseline legitimate transactions (plus small realistic FP edge cases)
    for _ in range(N_BASELINE_TXNS):
        card = cards_list[int(rng.integers(0, len(cards_list)))]
        merch = merch_list[int(rng.integers(0, len(merch_list)))]
        day_offset = int(rng.integers(0, total_days))
        hour, minute, second = _sample_daytime_hour(rng)
        ts = start_dt + timedelta(days=day_offset, hours=hour, minutes=minute, seconds=second)

        amt = rng.lognormal(mean=np.log(merch["_base_amt"]), sigma=merch["_sigma"])
        amt *= tier_spend_mult[card["card_tier"]]
        amt = max(2.50, min(amt, card["credit_limit_usd"] * 0.45))

        channel = str(rng.choice(["POS", "ECOM", "IN_APP", "ATM"], p=[0.48, 0.30, 0.16, 0.06]))
        # Mostly in cardholder's home city; 7% legitimate out-of-town travel
        if rng.random() < 0.93:
            city = card["home_city"]
            lat, lon = card["home_lat"], card["home_lon"]
        else:
            city = merch["merchant_city"]
            lat, lon = merch["merchant_lat"], merch["merchant_lon"]

        if channel in ("POS", "ATM"):
            auth = "CHIP_PIN" if rng.random() < 0.86 else "CONTACTLESS"
            foreign_ip = 0
        else:
            auth = "3DS_OTP" if (card["is_enrolled_3ds"] and rng.random() < 0.88) else "NO_3DS"
            foreign_ip = int(rng.random() < 0.03)

        txns.append(
            _make_txn(
                txn_counter, card, merch, ts, amt, channel,
                city, lat, lon, auth, foreign_ip, 0, "LEGIT"
            )
        )
        txn_counter += 1

    # 2. Fraud Scenario A: Velocity Bursts (3–5 rapid txns in < 8 mins, ~42 attacks = ~155 txns)
    # Includes 12 explicit midnight-boundary bursts starting at 23:55–23:58!
    for idx in range(44):
        card = cards_list[int(rng.integers(0, len(cards_list)))]
        day_offset = int(rng.integers(1, total_days - 2))
        if idx < 12:
            base_ts = start_dt + timedelta(days=day_offset, hours=23, minutes=int(rng.integers(55, 59)), seconds=int(rng.integers(0, 50)))
            pattern_tag = "FRAUD_VELOCITY_MIDNIGHT"
        else:
            base_ts = start_dt + timedelta(days=day_offset, hours=int(rng.integers(1, 22)), minutes=int(rng.integers(0, 55)))
            pattern_tag = "FRAUD_VELOCITY"

        burst_len = int(rng.integers(3, 6))
        offset_sec = 0
        for _ in range(burst_len):
            merch = high_risk_merch[int(rng.integers(0, len(high_risk_merch)))]
            ts = base_ts + timedelta(seconds=offset_sec)
            amt = rng.uniform(140.0, 520.0)
            txns.append(
                _make_txn(
                    txn_counter, card, merch, ts, amt, "ECOM",
                    merch["merchant_city"], merch["merchant_lat"], merch["merchant_lon"],
                    "NO_3DS", int(rng.random() < 0.65), 1, pattern_tag,
                )
            )
            txn_counter += 1
            offset_sec += int(rng.integers(45, 165))

    # 3. Fraud Scenario B: High-Amount Account Takeover Outliers (~150 txns)
    for _ in range(150):
        card = cards_list[int(rng.integers(0, len(cards_list)))]
        merch = high_risk_merch[int(rng.integers(0, len(high_risk_merch)))]
        day_offset = int(rng.integers(2, total_days - 1))
        ts = start_dt + timedelta(days=day_offset, hours=int(rng.integers(0, 24)), minutes=int(rng.integers(0, 60)), seconds=int(rng.integers(0, 60)))
        amt = rng.uniform(1450.0, min(card["credit_limit_usd"] * 0.72, 6800.0))
        txns.append(
            _make_txn(
                txn_counter, card, merch, ts, amt,
                str(rng.choice(["ECOM", "POS"])),
                merch["merchant_city"], merch["merchant_lat"], merch["merchant_lon"],
                "NO_3DS", int(rng.random() < 0.55), 1, "FRAUD_AMOUNT_SPIKE",
            )
        )
        txn_counter += 1

    # 4. Fraud Scenario C: Midnight High-Risk CNP (00:00–04:59, High-Risk MCC, NO_3DS/Foreign IP) (~165 txns)
    for _ in range(165):
        card = cards_list[int(rng.integers(0, len(cards_list)))]
        merch = high_risk_merch[int(rng.integers(0, len(high_risk_merch)))]
        day_offset = int(rng.integers(1, total_days))
        ts = start_dt + timedelta(
            days=day_offset,
            hours=int(rng.integers(0, 5)),
            minutes=int(rng.integers(0, 60)),
            seconds=int(rng.integers(0, 60)),
        )
        amt = rng.uniform(380.0, 1450.0)
        txns.append(
            _make_txn(
                txn_counter, card, merch, ts, amt,
                str(rng.choice(["ECOM", "IN_APP"])),
                merch["merchant_city"], merch["merchant_lat"], merch["merchant_lon"],
                "NO_3DS", 1, 1, "FRAUD_MIDNIGHT_CNP",
            )
        )
        txn_counter += 1

    # 5. Fraud Scenario D: Impossible Physical Travel (~75 pairs = 150 txns; 2nd leg is cloned-card fraud)
    for _ in range(75):
        card = cards_list[int(rng.integers(0, len(cards_list)))]
        home_city = card["home_city"]
        h_lat, h_lon, _ = city_lookup[home_city]
        far_cities = [c for c in CITIES if c[0] != home_city and abs(c[1] - h_lat) + abs(c[2] - h_lon) > 12]
        far_city, f_lat, f_lon, _ = far_cities[int(rng.integers(0, len(far_cities)))]

        day_offset = int(rng.integers(1, total_days - 1))
        ts1 = start_dt + timedelta(days=day_offset, hours=int(rng.integers(8, 22)), minutes=int(rng.integers(0, 50)))
        ts2 = ts1 + timedelta(minutes=int(rng.integers(10, 35)))

        m1 = low_med_merch[int(rng.integers(0, len(low_med_merch)))]
        m2 = merch_list[int(rng.integers(0, len(merch_list)))]

        # Leg 1: genuine local swipe
        txns.append(
            _make_txn(
                txn_counter, card, m1, ts1, rng.uniform(18.0, 95.0), "POS",
                home_city, h_lat, h_lon, "CHIP_PIN", 0, 0, "LEGIT_PRE_TRAVEL",
            )
        )
        txn_counter += 1

        # Leg 2: cloned card used hundreds/thousands of km away minutes later
        txns.append(
            _make_txn(
                txn_counter, card, m2, ts2, rng.uniform(180.0, 950.0),
                str(rng.choice(["POS", "ATM"])),
                far_city, f_lat, f_lon, "SWIPE_FALLBACK", 0, 1, "FRAUD_IMPOSSIBLE_TRAVEL",
            )
        )
        txn_counter += 1

    # 6. Fraud Scenario E: Micro-probe ($1-$4) -> Cashout ($450-$1800) within 10 mins (~70 pairs = 140 txns)
    # Includes 10 midnight-crossing pairs (probe at 23:57, cashout at 00:03)
    for idx in range(70):
        card = cards_list[int(rng.integers(0, len(cards_list)))]
        day_offset = int(rng.integers(1, total_days - 2))
        if idx < 10:
            ts_probe = start_dt + timedelta(days=day_offset, hours=23, minutes=int(rng.integers(56, 59)), seconds=int(rng.integers(10, 50)))
        else:
            ts_probe = start_dt + timedelta(days=day_offset, hours=int(rng.integers(1, 22)), minutes=int(rng.integers(0, 50)))
        ts_cash = ts_probe + timedelta(minutes=int(rng.integers(3, 11)), seconds=int(rng.integers(0, 50)))

        m_probe = low_med_merch[int(rng.integers(0, len(low_med_merch)))]
        m_cash = high_risk_merch[int(rng.integers(0, len(high_risk_merch)))]

        txns.append(
            _make_txn(
                txn_counter, card, m_probe, ts_probe, rng.uniform(1.00, 4.50), "ECOM",
                m_probe["merchant_city"], m_probe["merchant_lat"], m_probe["merchant_lon"],
                "NO_3DS", 1, 1, "FRAUD_MICRO_PROBE",
            )
        )
        txn_counter += 1
        txns.append(
            _make_txn(
                txn_counter, card, m_cash, ts_cash, rng.uniform(460.0, 1750.0), "ECOM",
                m_cash["merchant_city"], m_cash["merchant_lat"], m_cash["merchant_lon"],
                "NO_3DS", 1, 1, "FRAUD_MICRO_CASHOUT",
            )
        )
        txn_counter += 1

    # 7. Subtle/Stealth Fraud (~85 txns) that mimics normal spend (realistic False Negatives)
    for _ in range(85):
        card = cards_list[int(rng.integers(0, len(cards_list)))]
        merch = low_med_merch[int(rng.integers(0, len(low_med_merch)))]
        day_offset = int(rng.integers(0, total_days))
        hour, minute, second = _sample_daytime_hour(rng)
        ts = start_dt + timedelta(days=day_offset, hours=hour, minutes=minute, seconds=second)
        txns.append(
            _make_txn(
                txn_counter, card, merch, ts, rng.uniform(65.0, 240.0), "ECOM",
                card["home_city"], card["home_lat"], card["home_lon"],
                "3DS_OTP", 0, 1, "FRAUD_STEALTH",
            )
        )
        txn_counter += 1

    raw_df = pd.DataFrame(txns)

    # ---- Inject Realistic Data Quality Defects into Raw Feed ----
    # A. Exact duplicate rows (gateway replay / batch double-ingestion): 140 rows
    exact_dup_idx = rng.choice(raw_df.index, size=140, replace=False)
    exact_dups = raw_df.loc[exact_dup_idx].copy()

    # B. Near-duplicate POS retries (different txn_id, same card/merchant/amount within 2-4s): 95 rows
    near_dup_idx = rng.choice(raw_df[raw_df["is_fraud_label"] == 0].index, size=95, replace=False)
    near_dups = raw_df.loc[near_dup_idx].copy()
    for i, row_idx in enumerate(near_dups.index):
        orig_ts = datetime.strptime(near_dups.at[row_idx, "txn_timestamp"], "%Y-%m-%d %H:%M:%S")
        near_dups.at[row_idx, "txn_id"] = f"TXN_{txn_counter + i:07d}"
        near_dups.at[row_idx, "txn_timestamp"] = (orig_ts + timedelta(seconds=int(rng.integers(2, 5)))).strftime("%Y-%m-%d %H:%M:%S")
    txn_counter += len(near_dups)

    raw_df = pd.concat([raw_df, exact_dups, near_dups], ignore_index=True)

    # C. Negative or zero amounts (corrupted settlement/refund anomalies): 55 legit rows
    neg_idx = rng.choice(raw_df[raw_df["is_fraud_label"] == 0].index, size=55, replace=False)
    for i, idx in enumerate(neg_idx):
        raw_df.at[idx, "amount_usd"] = 0.0 if i % 5 == 0 else -abs(raw_df.at[idx, "amount_usd"])

    # D. Mixed timestamp format (DD/MM/YYYY HH:MM:SS) & whitespace drift: 180 rows
    fmt_idx = rng.choice(raw_df.index, size=180, replace=False)
    for idx in fmt_idx:
        ts_val = datetime.strptime(raw_df.at[idx, "txn_timestamp"], "%Y-%m-%d %H:%M:%S")
        raw_df.at[idx, "txn_timestamp"] = ts_val.strftime("%d/%m/%Y %H:%M:%S")

    # E. Missing txn_city / auth_method and channel casing drift
    null_city_idx = rng.choice(raw_df.index, size=95, replace=False)
    raw_df.loc[null_city_idx, "txn_city"] = None
    null_auth_idx = rng.choice(raw_df.index, size=70, replace=False)
    raw_df.loc[null_auth_idx, "auth_method"] = None

    case_idx = rng.choice(raw_df.index, size=150, replace=False)
    for idx in case_idx:
        raw_df.at[idx, "channel"] = f" {str(raw_df.at[idx, 'channel']).lower()} "

    # Shuffle raw feed so chronological ordering must be enforced by pipeline/SQL
    raw_df = raw_df.sample(frac=1.0, random_state=seed).reset_index(drop=True)

    # Drop internal simulation helper columns before saving merchants_dim
    merchants_export = merchants_df.drop(columns=["_base_amt", "_sigma"])

    cardholders_df.to_csv(RAW_DIR / "cardholders_dim.csv", index=False)
    merchants_export.to_csv(RAW_DIR / "merchants_dim.csv", index=False)
    raw_df.to_csv(RAW_DIR / "card_transactions_raw.csv", index=False)

    return cardholders_df, merchants_export, raw_df


if __name__ == "__main__":
    c_df, m_df, t_df = generate_raw_dataset()
    print(f"Generated {len(c_df)} cardholders, {len(m_df)} merchants, {len(t_df)} raw transactions.")
    print(f"Raw labelled fraud rate: {t_df['is_fraud_label'].mean():.3%}")
