"""Sensitivity of the isochrone areas to the edge limit of the concave hull (100 to 500 m).

Only max_edge_m changes. The reference is the value in the config (250 m).

Usage:
    python robustness/edge_limit.py
    python robustness/edge_limit.py --edges 150 250 350 --stops Karet Salemba

Output in robustness/out/edge_limit/: edge_area.csv, edge_summary.csv (area difference and
Spearman's rho against the reference), edge_summary.png and one map per example stop.
"""

import argparse
import logging

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from _inputs import COLOURS, EXAMPLES, iso, load_inputs, output_dir, reached_streets
from scipy.stats import spearmanr

log = logging.getLogger("edge_limit")


def polygons(inp, edges: list[float]) -> gpd.GeoDataFrame:
    base = {**inp.polygon, "hull_method": "concave_hull_alpha", "hull_ratio": None}
    rows = []
    for stop in inp.stops:
        poly = dict.fromkeys(edges)
        for T, streets in reached_streets(inp, stop):
            for e in edges:
                pc = {**base, "max_edge_m": e}
                poly[e] = iso.nested_polygon(streets, pc, inp.barriers, poly[e])
                rows.append(
                    {"stop": stop, "threshold_min": T, "max_edge_m": e, "geometry": poly[e]}
                )
        log.info("%s done", stop)
    res = gpd.GeoDataFrame(rows, geometry="geometry", crs=inp.crs)
    res["area_km2"] = res.area / 1e6
    return res


def summarise(res: gpd.GeoDataFrame, ref_edge: float) -> pd.DataFrame:
    rows = []
    for (e, T), d in res.groupby(["max_edge_m", "threshold_min"]):
        ref = res[(res.max_edge_m == ref_edge) & (res.threshold_min == T)]
        diff = d.diff_vs_reference_pct
        rho = spearmanr(d.area_km2.values, ref.area_km2.values).statistic if len(d) > 2 else np.nan
        rows.append(
            {
                "max_edge_m": e,
                "threshold_min": T,
                "diff_mean_pct": diff.mean(),
                "diff_min_pct": diff.min(),
                "diff_max_pct": diff.max(),
                "spearman_vs_reference": rho,
            }
        )
    return pd.DataFrame(rows).round(3)


def plot_summary(summary: pd.DataFrame, ref_edge: float, path) -> None:
    fig, (ax_area, ax_rho) = plt.subplots(1, 2, figsize=(13, 4.8))
    for T, d in summary.groupby("threshold_min"):
        style = {"color": COLOURS[T], "label": f"{T} min"}
        ax_area.plot(d.max_edge_m, d.diff_mean_pct, "o-", **style)
        ax_area.fill_between(
            d.max_edge_m, d.diff_min_pct, d.diff_max_pct, color=COLOURS[T], alpha=0.12
        )
        ax_rho.plot(d.max_edge_m, d.spearman_vs_reference, "o-", **style)
    ax_area.set_ylabel(f"area difference vs {ref_edge:.0f} m (%), mean and range")
    ax_rho.set_ylabel(f"Spearman's ρ vs {ref_edge:.0f} m")
    for ax in (ax_area, ax_rho):
        ax.axvline(ref_edge, color="grey", ls=":", lw=1)
        ax.set_xlabel("maximum hull edge (m)")
        ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_stop(res: gpd.GeoDataFrame, barriers, stop: str, path) -> None:
    d = res[(res.stop == stop) & (res.threshold_min == res.threshold_min.max())]
    x0, y0, x1, y1 = d.total_bounds
    near = barriers.cx[x0:x1, y0:y1]
    fig, axes = plt.subplots(1, len(d), figsize=(3.6 * len(d), 4.4), squeeze=False)
    for ax, (_, row) in zip(axes.flat, d.sort_values("max_edge_m").iterrows()):
        gpd.GeoSeries([row.geometry]).plot(ax=ax, color="#fdcc8a", edgecolor="#7a2a00", lw=0.6)
        if len(near):
            near.plot(ax=ax, color="#1f5fbf", lw=1)
        ax.set(xlim=(x0 - 50, x1 + 50), ylim=(y0 - 50, y1 + 50))
        ax.set_title(f"{row.max_edge_m:.0f} m: {row.area_km2:.2f} km²", fontsize=10)
        ax.set_axis_off()
    fig.suptitle(f"{stop}, {d.threshold_min.iloc[0]} min")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(args) -> None:
    inp = load_inputs(args.config, args.stops)
    ref_edge = inp.polygon["max_edge_m"]
    res = polygons(inp, sorted({*args.edges, ref_edge}))
    ref = res[res.max_edge_m == ref_edge].set_index(["stop", "threshold_min"]).area_km2
    key = pd.MultiIndex.from_frame(res[["stop", "threshold_min"]])
    res["diff_vs_reference_pct"] = 100 * (res.area_km2 / ref.reindex(key).values - 1)

    out = output_dir("edge_limit")
    res.drop(columns="geometry").round(4).to_csv(out / "edge_area.csv", index=False)
    summary = summarise(res, ref_edge)
    summary.to_csv(out / "edge_summary.csv", index=False)
    print(summary.to_string(index=False))
    plot_summary(summary, ref_edge, out / "edge_summary.png")
    for stop in set(EXAMPLES) & set(inp.stops):
        plot_stop(res, inp.barriers, stop, out / f"edge_{stop.replace(' ', '_')}.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Sensitivity to the edge limit of the concave hull.")
    ap.add_argument("--config", default="config_isochrone.yaml")
    ap.add_argument("--stops", nargs="*", help="default: all stops")
    ap.add_argument("--edges", nargs="*", type=float, default=[100, 150, 200, 250, 350, 500])
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main(ap.parse_args())
