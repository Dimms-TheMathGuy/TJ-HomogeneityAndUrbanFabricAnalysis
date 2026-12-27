"""Compare the polygon used in isochrone.py with the other hull methods of City2Graph.

All variants enclose the same reached streets and get the same post-processing (barrier cut, hole
filling, nesting). City2Graph (Sato et al., 2026) variants use its default parameters.

Usage:
    python robustness/hull_methods.py
    python robustness/hull_methods.py --stops Karet Salemba --variants alpha_250m knn_k50

Output in robustness/out/hull_methods/:
    hull_area.csv     area and quality per stop, threshold and variant
    hull_summary.csv  mean per variant
    hull_<stop>.png   maps, one panel per variant

Quality is measured by the share of reached streets inside the raw hull (street_cover_pct) and the
share of the polygon farther than --far-m from a reached street (overreach_pct).
"""

import argparse
import logging

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapely
from _inputs import COLOURS, EXAMPLES, iso, load_inputs, output_dir, reached_streets

log = logging.getLogger("hull_methods")
REFERENCE = "alpha_250m"
VARIANTS = {
    "alpha_250m": {"hull_method": "concave_hull_alpha", "hull_ratio": None, "max_edge_m": 250},
    "alpha_ratio0": {"hull_method": "concave_hull_alpha", "hull_ratio": 0.0},
    "knn_k50": {"hull_method": "concave_hull_knn", "knn_k": 50},
    "convex_hull": {"hull_method": "convex_hull"},
    "buffer_100m": {"hull_method": "buffer", "buffer_distance": 100},
}
TITLES = {
    "alpha_250m": "χ-shape, edge ≤ 250 m (used)",
    "alpha_ratio0": "χ-shape, no edge limit",
    "knn_k50": "k-NN hull, k = 50",
    "convex_hull": "convex hull",
    "buffer_100m": "100 m street buffer",
}


def quality(core, polygon, streets, near_streets) -> dict:
    """Shape and fit of the raw hull (before post-processing) and of the final polygon."""
    parts = [p for p in shapely.get_parts(core) if p.geom_type == "Polygon"]
    return {
        "area_km2": round(polygon.area / 1e6, 4),
        "raw_hull_parts": len(parts),
        "raw_hull_holes": sum(len(p.interiors) for p in parts),
        "street_cover_pct": round(
            100 * streets.intersection(core.buffer(0.5)).length / streets.length, 1
        ),
        "overreach_pct": round(100 * polygon.difference(near_streets).area / polygon.area, 1),
    }


def compare(inp, variants: list[str], far_m: float) -> gpd.GeoDataFrame:
    rows = []
    for stop in inp.stops:
        poly = dict.fromkeys(variants)
        for T, lines in reached_streets(inp, stop):
            lines = iso.flatten_lines(lines)
            streets = shapely.union_all(lines)  # two-way streets once
            near_streets = streets.buffer(far_m)
            dense = shapely.segmentize(shapely.MultiLineString(lines), inp.polygon["point_step_m"])
            pts = np.unique(np.round(shapely.get_coordinates(dense), 2), axis=0)
            for name in variants:
                pc = {**inp.polygon, **VARIANTS[name]}
                core = iso.hull_core(pts, lines, pc)
                poly[name] = iso.nested_polygon(lines, pc, inp.barriers, poly[name])
                rows.append(
                    {
                        "stop": stop,
                        "variant": name,
                        "threshold_min": T,
                        **quality(core, poly[name], streets, near_streets),
                        "geometry": poly[name],
                    }
                )
        log.info("%s done", stop)
    res = gpd.GeoDataFrame(rows, geometry="geometry", crs=inp.crs)
    ref = res[res.variant == REFERENCE].set_index(["stop", "threshold_min"]).area_km2
    key = pd.MultiIndex.from_frame(res[["stop", "threshold_min"]])
    res["diff_vs_reference_pct"] = (100 * (res.area_km2 / ref.reindex(key).values - 1)).round(1)
    return res


def plot_stop(res: gpd.GeoDataFrame, inp, variants: list[str], stop: str, path) -> None:
    d = res[res.stop == stop].sort_values("threshold_min", ascending=False)
    x0, y0, x1, y1 = d.total_bounds
    barriers = inp.barriers.cx[x0:x1, y0:y1]
    *_, (_, lines) = reached_streets(inp, stop)
    streets = gpd.GeoSeries(lines, crs=inp.crs)
    fig, axes = plt.subplots(1, len(variants), figsize=(4.6 * len(variants), 5.6), squeeze=False)
    for ax, name in zip(axes.flat, variants):
        v = d[d.variant == name]
        v.plot(ax=ax, color=v.threshold_min.map(COLOURS), alpha=0.6, edgecolor="#7a2a00", lw=0.6)
        streets.plot(ax=ax, color="#333", lw=0.3)
        if len(barriers):
            barriers.plot(ax=ax, color="#1f5fbf", lw=1.2)
        inp.exits[inp.exits.stop == stop].plot(ax=ax, color="k", markersize=18, zorder=5)
        areas = " / ".join(f"{a:.2f}" for a in v.area_km2[::-1])
        ax.set(xlim=(x0 - 60, x1 + 60), ylim=(y0 - 60, y1 + 60))
        ax.set_title(f"{TITLES[name]}\n{areas} km²", fontsize=10)
        ax.set_axis_off()
    fig.suptitle(f"{stop}: {', '.join(map(str, inp.thresholds))} min")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(args) -> None:
    inp = load_inputs(args.config, args.stops)
    variants = [v for v in VARIANTS if v in {*args.variants, REFERENCE}]
    res = compare(inp, variants, args.far_m)
    out = output_dir("hull_methods")
    res.drop(columns="geometry").to_csv(out / "hull_area.csv", index=False)
    summary = (
        res.groupby("variant")[["street_cover_pct", "overreach_pct", "diff_vs_reference_pct"]]
        .mean()
        .loc[variants]
        .round(1)
    )
    summary.to_csv(out / "hull_summary.csv")
    print(summary.to_string())
    for stop in inp.stops:
        plot_stop(res, inp, variants, stop, out / f"hull_{stop.replace(' ', '_')}.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Compare hull methods for the isochrone polygon.")
    ap.add_argument("--config", default="config_isochrone.yaml")
    ap.add_argument("--stops", nargs="*", default=EXAMPLES)
    ap.add_argument("--variants", nargs="*", default=list(VARIANTS), choices=list(VARIANTS))
    ap.add_argument("--far-m", type=float, default=50)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main(ap.parse_args())
