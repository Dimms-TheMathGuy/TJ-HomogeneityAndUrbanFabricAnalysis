#!/usr/bin/env python3
"""
build_name_mapping.py
---------------------
Builds a draft mapping table: free-text stop names in the survey -> canonical halte_id.

Match targets come from data/interim/master_halte.csv, column 'nama_resmi'
(8k+ official stops), not from the 34 names in the survey column LOKASI.

Decisions fall into three regions (Fellegi-Sunter record linkage scheme):
    score < THRESHOLD, or margin < MARGIN     -> unmatched.csv
    passes the gate but score < VERIFIKASI_EKSTRA -> match + perlu_verifikasi_ekstra (extra check)
    score >= VERIFIKASI_EKSTRA                -> match without flag

The cut-offs follow the scorer. fuzz.WRatio multiplies its strategies by fixed
weights (0.90 / 0.95 / 0.855), so scores PILE UP at exactly 85.5, 90.0 and
95.0; a threshold below a pile filters almost nothing. Each cut-off here sits
just above one pile and was chosen with a precision/recall test (see the notes
below).

Usage:
    pip install openpyxl rapidfuzz
    python build_name_mapping.py "RUJT_-_Form_Survey_OD_Di_Halte_....xlsx"

Input:
    data/interim/master_halte.csv        official stop list (must exist)

Output:
    data/interim/name_mapping_draft.csv  DRAFT mapping, MUST be verified by hand
    data/interim/unmatched.csv           names without a counterpart

All outputs are drafts. The 'verified' column must be filled in by hand before use.
"""

import sys, os, re, csv, unicodedata
from collections import Counter

import openpyxl
try:
    from rapidfuzz import process, fuzz
except ImportError:
    sys.exit("install rapidfuzz first: pip install rapidfuzz")

SHEET = "RUJT - Form Survey OD Di Halte"
COL_BERANGKAT, COL_BERHENTI = 18, 47
MASTER = "data/interim/master_halte.csv"
# Tuned on 600 synthetic stop names + 300 non-stop names:
#   T=80 (old version)  precision 0.58   <- below the 85.5 pile, filters nothing
#   T=85                precision 0.59   <- the same, still below the pile
#   T=86                precision 0.77
#   T=86 + margin 1     precision 0.92   <- used
THRESHOLD = 86          # minimum score; 86 = just above the 85.5 pile
MARGIN = 1.0            # the best score must beat the runner-up by at least this much
VERIFIKASI_EKSTRA = 96  # below this, a manual check is required; 96 = precision ~0.97
OUTDIR = "data/interim"

# abbreviations common in surveyor input -> full form
ABBREV = {
    r"\bps\b": "pasar",
    r"\blb\b": "lebak",
    r"\bkp\b": "kampung",
    r"\bjl\b": "jalan",
    r"\bjmb\b": "jembatan",
    r"\bsimp\b": "simpang",
    r"\bterm\b": "terminal",
    r"\bst\b": "stasiun",
    r"\bpdk\b": "pondok",
    r"\btj\b": "tanjung",
    r"\bklp\b": "kelapa",
}

def normalize(s):
    """Reduce to a comparable form: lower case, no accents, no punctuation."""
    if s is None:
        return ""
    s = unicodedata.normalize("NFKD", str(s))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().strip()
    s = re.sub(r"^halte\s+", "", s)          # drop the "Halte" prefix
    s = re.sub(r"[^\w\s]", " ", s)           # punctuation -> space
    s = re.sub(r"\s+", " ", s).strip()
    for pat, full in ABBREV.items():
        s = re.sub(pat, full, s)
    return re.sub(r"\s+", " ", s).strip()

def load_master(path):
    """Read the official stop list. Match key = normalised nama_resmi."""
    if not os.path.exists(path):
        sys.exit(f"{path} not found; build it from the official stop file first.")
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    master = []
    for r in rows:
        nama = (r.get("nama_resmi") or "").strip()
        if nama:
            master.append({"halte_id": r["halte_id"], "nama_resmi": nama,
                           "nama_norm": normalize(nama)})
    if not master:
        sys.exit(f"{path} has no usable nama_resmi rows.")
    return master

def main(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb[SHEET]
    rows = [r for r in ws.iter_rows(min_row=2, values_only=True)
            if r and any(c is not None for c in r)]
    wb.close()
    print(f"data rows              : {len(rows)}")

    # --- 1. canonical list from the official stop master ---
    master = load_master(MASTER)
    print(f"official stops (target): {len(master)}")

    # --- 2. collect all free-text variants and their frequencies ---
    variants = Counter()
    for r in rows:
        for c in (COL_BERANGKAT, COL_BERHENTI):
            if c < len(r) and r[c]:
                variants[str(r[c]).strip()] += 1
    print(f"free-text variants     : {len(variants)}")

    # --- 3. fuzzy match to the canonical list ---
    # One nama_norm can point to >1 distinct stop (e.g. "Ps. Santa" and
    # "Pasar Santa" are two points 534 m apart), so each key holds a list.
    # A plain dict would silently drop the stops whose names collide.
    by_norm = {}
    for m in master:
        by_norm.setdefault(m["nama_norm"], []).append(m)
    keys = list(by_norm)

    matched, unmatched = [], []
    for raw, freq in variants.most_common():
        norm = normalize(raw)
        if not norm:
            continue
        hits = process.extract(norm, keys, scorer=fuzz.WRatio, limit=2)
        if not hits:
            continue
        skor = hits[0][1]
        # Margin to the runner-up. A name similar to many stops (e.g. "Mall")
        # scores high against several candidates at once; the absolute score
        # cannot separate them, the margin can.
        margin = skor - (hits[1][1] if len(hits) > 1 else 0.0)
        kandidat = by_norm[hits[0][0]]
        if skor >= THRESHOLD and margin >= MARGIN:
            m = kandidat[0]
            matched.append({
                "nama_raw": raw, "frekuensi": freq,
                "halte_id": m["halte_id"], "nama_resmi": m["nama_resmi"],
                "skor": round(skor, 1), "margin": round(margin, 1),
                "perlu_verifikasi_ekstra":
                    "true" if skor < VERIFIKASI_EKSTRA else "false",
                # Key collision: 2 different stops share one normalised name.
                # The margin cannot see this, since both form one candidate entry.
                "kandidat_ambigu": " | ".join(
                    f"{k['halte_id']}:{k['nama_resmi']}" for k in kandidat[1:]),
                "verified": "",        # fill in by hand: y / n
                "koreksi_halte_id": "",
            })
        else:
            unmatched.append({
                "nama_raw": raw, "frekuensi": freq,
                "tebakan_terdekat": kandidat[0]["nama_resmi"],
                "skor": round(skor, 1), "margin": round(margin, 1),
                "alasan": "skor rendah" if skor < THRESHOLD else "margin tipis",
                "halte_id": "",
            })

    os.makedirs(OUTDIR, exist_ok=True)

    def write(name, data, fields):
        with open(os.path.join(OUTDIR, name), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(data)
        print(f"  -> {OUTDIR}/{name}  ({len(data)} rows)")

    print("\noutput:")
    write("name_mapping_draft.csv", matched,
          ["nama_raw", "frekuensi", "halte_id", "nama_resmi", "skor", "margin",
           "perlu_verifikasi_ekstra", "kandidat_ambigu",
           "verified", "koreksi_halte_id"])
    write("unmatched.csv", unmatched,
          ["nama_raw", "frekuensi", "tebakan_terdekat", "skor", "margin",
           "alasan", "halte_id"])

    # --- 4. coverage summary ---
    total = sum(variants.values())
    cov = sum(m["frekuensi"] for m in matched)
    n_ekstra = sum(1 for m in matched if m["perlu_verifikasi_ekstra"] == "true")
    n_ambigu = sum(1 for m in matched if m["kandidat_ambigu"])
    n_margin = sum(1 for u in unmatched if u["alasan"] == "margin tipis")
    print(f"\nautomatic coverage     : {cov}/{total} mentions ({cov/total*100:.1f}%)")
    print(f"left to handle         : {len(unmatched)} unique names "
          f"({total-cov} mentions, {(total-cov)/total*100:.1f}%)")
    print(f"  - rejected, low score   : {len(unmatched)-n_margin}")
    print(f"  - rejected, thin margin : {n_margin}")
    print(f"extra check needed (score < {VERIFIKASI_EKSTRA}): "
          f"{n_ekstra} of {len(matched)} matches")
    print(f"matches to colliding names (>1 stop)    : {n_ambigu}")

    top_un = sorted(unmatched, key=lambda x: -x["frekuensi"])[:15]
    if top_un:
        print("\nmost frequent unmatched names (handle these first):")
        for u in top_un:
            print(f"  {u['frekuensi']:>4}  {u['nama_raw'][:45]:<45} "
                  f"~ {u['tebakan_terdekat'][:25]} ({u['skor']})")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1])
