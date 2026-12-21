"""Build the small, anonymised samples of the confidential data for the public repo.

Run from the project root:  python src/make_samples.py
Reads data/raw/ (never modified) and writes data/sample/.

AFC sample
  - one ordinary weekday (AFC_DAY), N_CARDS cards drawn at random, all of their taps that day
    (so tap-in -> tap-out pairing can be tried on the sample)
  - card_number_var replaced by a random pseudonym (C0001, ...); the mapping is not saved
RUJT sample
  - N_PER_STOP respondents drawn at random from each of the 34 survey stops (LOKASI)
  - removed: map points and coordinates, street/building names, kelurahan,
    respondent/surveyor ids, KoboToolbox record ids and submission metadata
  - kept: everything else (stop names as typed, modes, times, fares, Q15-Q20, jarak_perjalanan)
"""
from pathlib import Path
import re

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "sample"

SEED = 20251214
AFC_DAY = "2025-05-14"   # Wednesday, not a holiday
N_CARDS = 1000
N_PER_STOP = 3

RUJT_FILE = RAW / "RUJT_-_Form_Survey_OD_Di_Halte_-_all_versions_-_labels_-_2025-11-05-01-50-13.xlsx"
RUJT_SHEET = "RUJT - Form Survey OD Di Halte"
# columns whose name matches any of these are dropped from the RUJT sample
RUJT_DROP = [
    r"^ID SURVEYOR$", r"^ID RESPONDEN$",
    r"Titik", r"latitude", r"longitude", r"altitude", r"precision", r"^x\d*(\.\d+)?$", r"^y\d*(\.\d+)?$", r"^xy(\.\d+)?$",
    r"Lokasi asal perjalanan", r"Lokasi tujuan perjalanan", r"Kelurahan",
    r"^_", r"^__version__$",
]


def afc_sample(rng):
    df = pd.read_csv(RAW / "AFC Datasets (May 2025)" / f"data_{AFC_DAY}.csv",
                     dtype={"card_number_var": str, "corridor_code": str, "shelter_code": str})
    cards = df["card_number_var"].dropna().unique()
    pick = rng.choice(cards, size=N_CARDS, replace=False)
    alias = dict(zip(pick, [f"C{i:04d}" for i in rng.permutation(N_CARDS) + 1]))
    s = df[df["card_number_var"].isin(alias)].copy()
    s["card_number_var"] = s["card_number_var"].map(alias)
    s = s.sort_values(["card_number_var", "waktu_transaksi"])
    s.to_csv(OUT / "afc_sample.csv", index=False)
    return len(df), len(s)


def rujt_sample(rng):
    df = pd.read_excel(RUJT_FILE, sheet_name=RUJT_SHEET)
    drop = [c for c in df.columns if any(re.search(p, str(c)) for p in RUJT_DROP)]
    s = df.groupby("LOKASI").sample(n=N_PER_STOP, random_state=int(rng.integers(1 << 31)))
    s = s.drop(columns=drop).sort_values("LOKASI").reset_index(drop=True)
    s.insert(0, "sample_id", [f"R{i:03d}" for i in range(1, len(s) + 1)])
    # safety net: no column may still hold Jakarta-like coordinates ("-6.xxxx" next to "106.xxxx")
    leak = [c for c in s.columns if s[c].astype(str).str.contains(r"-?6\.\d{3,}.*10[67]\.\d{3,}").any()]
    assert not leak, f"coordinates left in columns: {leak}"
    s.to_csv(OUT / "rujt_sample.csv", index=False)
    return len(df), len(s), drop


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    n_afc, n_afc_s = afc_sample(rng)
    n_rujt, n_rujt_s, dropped = rujt_sample(rng)
    print(f"AFC  {AFC_DAY}: {n_afc_s} of {n_afc} rows ({N_CARDS} cards)")
    print(f"RUJT: {n_rujt_s} of {n_rujt} rows; dropped {len(dropped)} columns:")
    for c in dropped:
        print("   -", c)
