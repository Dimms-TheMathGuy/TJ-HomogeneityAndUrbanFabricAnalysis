"""Fig. 4: (a) stations on the first two principal components of the urban fabric and (b) median
z-scores of the separate cluster and the other stations."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from style import COLUMN_WIDTH, ROOT, save

CLUSTERING = ROOT / "clustering/out"
FEATURES = {
    "road_density_5": "Road density",
    "bcr_5": "BCR",
    "meshedness_5": "Meshedness",
    "share_major_5": "Major roads",
    "footprint_median_5": "Median footprint",
    "share_large_footprint_5": "Large footprints",
    "share_pedestrian_5": "Pedestrian ways",
    "poi_iso_5": "POIs",
}
# label offsets that differ from the default (right of the point)
DEFAULT_OFFSET = (0.09, 0, "left")
OFFSETS = {
    "Duri Kepa": (0, -0.17, "center"),
    "Jembatan Besi": (-0.09, -0.05, "right"),
    "Karet": (0, 0.15, "center"),
    "Kemayoran": (0, -0.2, "center"),
    "Mangga Dua Raya": (0.1, 0.08, "left"),
    "Pasar Cempaka Putih": (-0.09, 0, "right"),
    "Pasar Rumput": (0.02, 0.17, "center"),
    "Pedongkelan": (0.1, 0.05, "left"),
    "Pulo Nangka": (-0.09, 0.03, "right"),
    "Rasuna Said": (0.12, 0, "left"),
    "Salemba": (0.09, -0.06, "left"),
    "Senayan Bank DKI": (-0.1, 0.12, "right"),
    "Simpang Ragunan Ar-Raudhah": (0, 0.17, "center"),
    "Sunter Kelapa Gading": (0.1, 0.05, "left"),
    "Tarakan": (-0.09, -0.02, "right"),
}
LEGEND = {"loc": "upper right", "fontsize": 4.8, "framealpha": 0.9, "edgecolor": "#999"}


def finish(ax, letter: str) -> None:
    ax.grid(color="#e6e6e6", lw=0.5)
    ax.set_axisbelow(True)
    ax.text(-0.13, 1.0, letter, transform=ax.transAxes, fontsize=7.5, va="bottom")


def plot_scores(scores: pd.DataFrame, separate: pd.Series, at_grade: pd.Series, share: pd.Series):
    fig, ax = plt.subplots(figsize=(COLUMN_WIDTH, 3.3), layout="tight")
    groups = {
        "Separate cluster": (separate, "o", "k"),
        "Other 31, pedestrian bridge": (~separate & ~at_grade, "o", "white"),
        "Other 31, at-grade": (~separate & at_grade, "s", "white"),
    }
    handles = []
    for label, (members, marker, fill) in groups.items():
        d = scores[members]
        ax.scatter(d.PC1_5, d.PC2_5, s=12, marker=marker, c=fill, edgecolors="k", lw=0.8, zorder=3)
        handles.append(Line2D([], [], marker=marker, ls="", mfc=fill, mec="k", ms=4, label=label))
    for name, r in scores.iterrows():
        dx, dy, ha = OFFSETS.get(name, DEFAULT_OFFSET)
        ax.text(r.PC1_5 + dx, r.PC2_5 + dy, name, fontsize=4.1, ha=ha, va="center", color="#222")
    ax.set(xlabel=f"UF PC1 ({share.PC1:.0%})", ylabel=f"UF PC2 ({share.PC2:.0%})", xlim=(-2.6, 5.2))
    ax.tick_params(top=True, right=True)
    ax.legend(handles=handles, **LEGEND)
    finish(ax, "(a)")
    return fig


def plot_profile(z: pd.DataFrame, separate: pd.Series):
    fig, ax = plt.subplots(figsize=(COLUMN_WIDTH, 2.3), layout="tight")
    x, width = np.arange(z.shape[1]), 0.38
    bars = {"width": width, "edgecolor": "k", "lw": 0.7}
    ax.bar(x - width / 2, z[separate].median(), color="k", label="Separate cluster", **bars)
    ax.bar(x + width / 2, z[~separate].median(), color="white", label="Other 31", **bars)
    ax.axhline(0, color="k", lw=0.6)
    ax.set_xticks(x, z.columns, rotation=35, ha="right", fontsize=5.5)
    ax.set_ylabel("Median z-score")
    ax.tick_params(right=True)
    ax.legend(**LEGEND)
    finish(ax, "(b)")
    ax.grid(visible=False, axis="x")
    return fig


def main() -> None:
    poi_run = CLUSTERING / "hac_urban_fabric_poi"
    tables = CLUSTERING / "urban_fabric_gradient/tables"
    features = pd.read_csv(poi_run / "features/features_used.csv", index_col="station")
    labels = pd.read_csv(poi_run / "clusters/cluster_labels.csv", index_col="station")
    fabric = pd.read_csv(tables / "urban_fabric_continuous.csv", index_col="station")
    variance = pd.read_csv(tables / "pca_variance.csv").query("threshold_min == 5")

    cluster = labels["A-G_isochrone"]
    separate = cluster == cluster.value_counts().idxmin()
    z = features[list(FEATURES)].rename(columns=FEATURES)
    z = (z - z.mean()) / z.std()
    share = variance.set_index("component").explained
    save(
        plot_scores(fabric, separate, fabric.station_type == "at-grade", share), "fig4a_uf_pc1_pc2"
    )
    save(plot_profile(z, separate), "fig4b_median_zscore")


if __name__ == "__main__":
    main()
