#!/usr/bin/env python3
"""
find_halte_codes.py
-------------------
Read-only check: do the files in the project hold a "stop code" (similar to a tap code)?
Also: how does the corridor column compare with the routes and Tipe Penanda in the stop GeoJSON?

Steps:
  A. For each workbook in data/raw: list of sheets, headers containing
     'kode'/'code'/'halte'/'id', and the first 8 rows of each sheet (non-empty cells).
  B. Scan all string cells for code-like patterns (e.g. 'H00249P', 'T-001', '13-12')
     per sheet.
  C. Stop GeoJSON: compare Koridor - Pelayanan, Tipe Penanda and the prefix of the
     codes in Rute Operasi yang Melewati for rows of type Halte.

Requires openpyxl. Run from the project root:
    python src/find_halte_codes.py
Writes no files.
"""
import glob
import json
import re
from collections import Counter

import openpyxl

KODE_POLA = {
    "stop_id (H00249P)":   re.compile(r"^[A-Z]{1,4}\d{3,6}[A-Z]?$"),
    "corridor-number (13-12)": re.compile(r"^\d{1,2}-\d{1,3}(, \d{1,2}-\d{1,3})*$"),
    "letters-dash-digits (T-001)": re.compile(r"^[A-Za-z]{1,4}-\d{1,4}$"),
}
KATA_HEADER = ("kode", "code", "halte", "id ")


def bagian_a_dan_b():
    for path in sorted(glob.glob("data/raw/*.xlsx")):
        print("=" * 78)
        print("WORKBOOK:", path)
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            rows = list(ws.iter_rows(values_only=True))
            print(f"\n--- sheet {ws.title!r}: {len(rows)} rows ---")
            # candidate header: the first row with >= 2 filled cells
            header = next((r for r in rows[:5] if sum(c is not None for c in r) >= 2), None)
            if header:
                hit = [(i, str(c)) for i, c in enumerate(header)
                       if c is not None and any(k in str(c).lower() for k in KATA_HEADER)]
                print("headers containing kode/code/halte/id:", hit[:10] or "none")
            print("first 8 rows (column:value, non-empty):")
            for r in rows[:8]:
                cells = [(i, str(c)[:28]) for i, c in enumerate(r) if c is not None]
                if cells:
                    print("  ", cells[:9])
            # B. code patterns
            temuan = {nama: Counter() for nama in KODE_POLA}
            for r in rows:
                for c in r:
                    if isinstance(c, str):
                        s = c.strip()
                        for nama, pola in KODE_POLA.items():
                            if pola.match(s):
                                temuan[nama][s] += 1
            for nama, cnt in temuan.items():
                if cnt:
                    print(f"  pattern {nama}: {len(cnt)} unique values, examples {list(cnt)[:6]}")
        wb.close()


def bagian_c():
    print("\n" + "=" * 78)
    print("C. Stop GeoJSON: corridor vs Tipe Penanda vs routes (rows of type Halte)")
    with open("data/raw/A.2. 20250729 - Halte & Bus Stop.geojson", encoding="utf-8") as f:
        feats = [x["properties"] for x in json.load(f)["features"]]
    halte = [p for p in feats if p.get("Tipe Perhentian Bus") == "Halte"]
    sama = beda = tanpa = 0
    for p in halte:
        pen = str(p.get("Tipe Penanda") or "")
        kor = str(p.get("Koridor - Pelayanan"))
        if not pen:
            tanpa += 1
            continue
        pertama = pen.split(",")[0].split("-")[0].strip()
        if pertama == kor:
            sama += 1
        else:
            beda += 1
    print(f"corridor == first corridor in Tipe Penanda: {sama}; different: {beda}; "
          f"Tipe Penanda empty: {tanpa}")
    print("\nexamples (Stop ID, name, corridor, Tipe Penanda, routes passing):")
    for p in halte[:14]:
        print(f"  {p['Stop ID']:<9} {str(p['Nama Perhentian'])[:22]:<22} "
              f"cor={str(p['Koridor - Pelayanan']):<12} mark={str(p.get('Tipe Penanda')):<16} "
              f"routes={str(p.get('Rute Operasi yang Melewati'))[:50]}")
    # route codes that start with the corridor number?
    tot = cocok = 0
    for p in halte:
        kor = str(p.get("Koridor - Pelayanan"))
        if not kor.isdigit():
            continue
        for kode in str(p.get("Rute Operasi yang Melewati") or "").split(","):
            kode = kode.strip()
            if kode:
                tot += 1
                cocok += bool(re.match(rf"^{kor}[A-Za-z]", kode) or kode == kor)
    print(f"\nroute codes starting with the stop's corridor number: {cocok} of {tot}")
    print("sample of route code formats:",
          sorted({k.strip() for p in halte for k in str(p.get('Rute Operasi yang Melewati') or '').split(',') if k.strip()})[:25])


if __name__ == "__main__":
    bagian_a_dan_b()
    bagian_c()
