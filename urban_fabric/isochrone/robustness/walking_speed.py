"""Sensitivity of the isochrone areas to the walking speed (3.6, 4.8 and 6.0 km/h).

Only the speed changes; the network, exits, hull and barriers are those of the main run (4.8 km/h).

Usage:
    python robustness/walking_speed.py
    python robustness/walking_speed.py --speeds 4.8 6.0

Output in robustness/out/walking_speed/: speed_area.csv (one row per stop, speed and threshold) and
speed_summary.csv (area change and Spearman's rho of the station ranking against the main run).
"""

import argparse
import logging

import pandas as pd
from _inputs import iso, load_inputs, output_dir, reached_streets
from scipy.stats import spearmanr

log = logging.getLogger("walking_speed")


def set_speed(graph, m_per_min: float) -> None:
    for _, _, d in graph.edges(data=True):
        d["time_min"] = d["len_m"] / m_per_min


def areas(inp, kmh: float) -> list[dict]:
    v = kmh * 1000 / 60
    set_speed(inp.graph, v)
    rows = []
    for stop in inp.stops:
        poly = None
        for T, streets in reached_streets(inp, stop, v):
            poly = iso.nested_polygon(streets, inp.polygon, inp.barriers, poly)
            rows.append(
                {"stop": stop, "speed_kmh": kmh, "threshold_min": T, "area_km2": poly.area / 1e6}
            )
    return rows


def summarise(area: pd.DataFrame, ref_kmh: float) -> pd.DataFrame:
    """Mean area change and rank correlation of the stops against the reference speed."""
    wide = area.pivot(index=["threshold_min", "stop"], columns="speed_kmh", values="area_km2")
    rows = []
    for T, d in wide.groupby(level="threshold_min"):
        for kmh in d.columns.drop(ref_kmh):
            change = 100 * (d[kmh] / d[ref_kmh] - 1)
            rows.append(
                {
                    "speed_kmh": kmh,
                    "threshold_min": T,
                    "mean_change_pct": change.mean(),
                    "min_change_pct": change.min(),
                    "max_change_pct": change.max(),
                    "spearman_rho": spearmanr(d[kmh], d[ref_kmh]).statistic,
                }
            )
    return pd.DataFrame(rows).sort_values(["speed_kmh", "threshold_min"])


def main(args) -> None:
    inp = load_inputs(args.config, args.stops)
    ref = inp.cfg["walk"]["speed_kmh"]
    rows = []
    for kmh in sorted({*args.speeds, ref}):
        rows += areas(inp, kmh)
        log.info("%.1f km/h done", kmh)
    out = output_dir("walking_speed")
    area = pd.DataFrame(rows)
    area.to_csv(out / "speed_area.csv", index=False)
    summary = summarise(area, ref)
    summary.to_csv(out / "speed_summary.csv", index=False)
    print(summary.round(3).to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Sensitivity to the walking speed.")
    ap.add_argument("--config", default="config_isochrone.yaml")
    ap.add_argument("--speeds", nargs="*", type=float, default=[3.6, 4.8, 6.0], help="km/h")
    ap.add_argument("--stops", nargs="*", help="default: all stops")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main(ap.parse_args())
