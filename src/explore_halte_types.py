#!/usr/bin/env python3
"""
explore_halte_types.py
----------------------
Read-only exploration of the official stop GeoJSON (data/raw/), to understand:
  1. the structure of the `Stop ID` column (prefix / number / suffix) per Tipe Perhentian Bus
  2. the distribution of `Koridor - Pelayanan` per type
  3. the content of the 287 rows of type "Halte" (Tipe Halte, Tipe Halte Koridor, etc.)

Standard library only. Run from the project root:
    python src/explore_halte_types.py
Writes no files.
"""
import json
import re
from collections import Counter, defaultdict

PATH = "data/raw/A.2. 20250729 - Halte & Bus Stop.geojson"
ID_RE = re.compile(r"^([A-Za-z]+)(\d+)([A-Za-z]*)$")


def show(counter, title, top=12):
    print(f"\n--- {title} ({sum(counter.values())} rows, {len(counter)} unique values) ---")
    for k, v in counter.most_common(top):
        print(f"  {v:>5}  {k!r}")
    if len(counter) > top:
        print(f"  ... {len(counter) - top} other values")


def main():
    with open(PATH, encoding="utf-8") as f:
        feats = [x["properties"] for x in json.load(f)["features"]]
    print(f"total features: {len(feats)}")

    # 1. Stop ID structure
    pola = Counter()
    per_tipe_awalan = defaultdict(Counter)
    nomor_h = []
    tak_cocok = []
    for p in feats:
        sid = str(p.get("Stop ID") or "")
        tipe = p.get("Tipe Perhentian Bus")
        m = ID_RE.match(sid)
        if not m:
            tak_cocok.append(sid)
            continue
        awalan, nomor, akhiran = m.groups()
        pola[(awalan, len(nomor), akhiran)] += 1
        per_tipe_awalan[tipe][awalan + "..." + akhiran] += 1
        if awalan == "H":
            nomor_h.append(int(nomor))
    print("\n=== 1. Stop ID structure ===")
    show(pola, "pattern (prefix, number length, suffix)")
    for tipe, c in per_tipe_awalan.items():
        show(c, f"prefix...suffix for type {tipe!r}")
    print(f"\nStop IDs not matching the pattern: {len(tak_cocok)} {tak_cocok[:5]}")
    if nomor_h:
        s = sorted(set(nomor_h))
        hilang = [n for n in range(s[0], s[-1] + 1) if n not in set(s)]
        print(f"prefix 'H': {len(nomor_h)} rows, numbers {s[0]}..{s[-1]}, "
              f"missing numbers: {len(hilang)} {hilang[:15]}")

    # 2. corridor x type
    print("\n=== 2. Koridor - Pelayanan x Tipe Perhentian Bus ===")
    for tipe in sorted({p.get("Tipe Perhentian Bus") for p in feats}, key=str):
        c = Counter(p.get("Koridor - Pelayanan") for p in feats
                    if p.get("Tipe Perhentian Bus") == tipe)
        show(c, f"corridors for type {tipe!r}", top=20)

    # 3. content of type Halte
    halte = [p for p in feats if p.get("Tipe Perhentian Bus") == "Halte"]
    print(f"\n=== 3. Content of type 'Halte' ({len(halte)} rows) ===")
    for kolom in ["Tipe Halte", "Tipe Halte Koridor", "Jenis Perhentian Bus",
                  "Tipe Penanda", "Status Operasi", "Kondisi", "Status Revitalisasi"]:
        show(Counter(p.get(kolom) for p in halte), kolom, top=10)

    arah = [p for p in halte if re.search(r"\barah\b", str(p.get("Nama Perhentian")), re.I)]
    print(f"\nHalte rows with the word 'Arah' (direction) in the name: {len(arah)}")
    for p in arah[:8]:
        print(f"  {p.get('Stop ID'):<9} {p.get('Nama Perhentian')}")

    print("\nexample: 12 Halte rows (Stop ID, name, corridor, Tipe Halte):")
    for p in halte[:12]:
        print(f"  {p.get('Stop ID'):<9} {str(p.get('Nama Perhentian'))[:30]:<30} "
              f"{str(p.get('Koridor - Pelayanan')):<12} {p.get('Tipe Halte')}")

    # 4. does the Stop ID suffix follow Jenis Perhentian Bus (row by row)?
    print("\n=== 4. Stop ID suffix x Jenis Perhentian Bus (all 8,448 rows) ===")
    silang = Counter()
    for p in feats:
        m = ID_RE.match(str(p.get("Stop ID") or ""))
        silang[(m.group(3) if m else "?", p.get("Jenis Perhentian Bus"))] += 1
    for (akh, jenis), n in sorted(silang.items(), key=lambda x: -x[1]):
        print(f"  suffix {akh!r:<5} x Jenis {jenis!r:<14} {n:>5}")

    # 5. rows that break the prefix rule (B = bus stop, H = Halte) + TEMP
    print("\n=== 5. Rows that break the rule / special rows ===")
    for p in feats:
        sid = str(p.get("Stop ID"))
        tipe = p.get("Tipe Perhentian Bus")
        if (sid.startswith("B") and tipe == "Halte") or sid.startswith("TEMP") \
                or (sid.startswith("H") and tipe != "Halte"):
            print(f"  {sid:<9} {str(p.get('Nama Perhentian'))[:32]:<32} type={tipe} "
                  f"status={p.get('Status Operasi')} condition={p.get('Kondisi')}")

    # 6. content of Tipe Penanda
    print("\n=== 6. Tipe Penanda (rows of type Halte) ===")
    pola_penanda = re.compile(r"^\d+-\d+(, \d+-\d+)*$")
    terisi = [p for p in halte if p.get("Tipe Penanda")]
    cocok = [p for p in terisi if pola_penanda.match(str(p["Tipe Penanda"]))]
    multi = [p for p in terisi if "," in str(p["Tipe Penanda"])]
    print(f"filled: {len(terisi)} of {len(halte)}; matching pattern 'N-NN[, N-NN]': {len(cocok)}; "
          f"containing a comma (more than one code): {len(multi)}")
    print("examples (Stop ID, name, corridor, Tipe Penanda):")
    for p in terisi[:10] + multi[:6]:
        print(f"  {p.get('Stop ID'):<9} {str(p.get('Nama Perhentian'))[:26]:<26} "
              f"{str(p.get('Koridor - Pelayanan')):<12} {p.get('Tipe Penanda')!r}")


if __name__ == "__main__":
    main()
