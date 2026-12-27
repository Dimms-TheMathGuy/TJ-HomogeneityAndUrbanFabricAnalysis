"""Plots used in more than one notebook."""

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

THRESHOLD_COLOURS = {5: "#b2182b", 10: "#ef8a62", 15: "#e6a817"}


def heatmap(ax, table: pd.DataFrame, limit: float = 1, highlight: float | None = None):
    """Diverging heatmap with values; cells with |value| >= highlight are printed in white."""
    im = ax.imshow(table, vmin=-limit, vmax=limit, cmap="RdBu_r", aspect="auto")
    ax.set_xticks(range(table.shape[1]), table.columns, rotation=90)
    ax.set_yticks(range(table.shape[0]), table.index)
    for i, j in np.ndindex(table.shape):
        v = table.iat[i, j]
        white = highlight is not None and abs(v) >= highlight
        ax.text(
            j, i, f"{v:.2f}", ha="center", va="center", fontsize=8, color="white" if white else "k"
        )
    return im


def silhouette_vs_null(ax, ev: pd.DataFrame, colour, label: str) -> None:
    """Silhouette (solid) and null95 (dotted) for every k."""
    ax.plot(ev.index, ev.silhouette, "o-", color=colour, label=label)
    ax.plot(ev.index, ev.null95, ":", color=colour, lw=1)
    ax.set_xlabel("k")


def cluster_map(ax, isochrones: gpd.GeoDataFrame, labels: pd.Series) -> None:
    """Isochrones coloured by the cluster of their station."""
    cmap = plt.get_cmap("tab10")
    for k in sorted(labels.unique()):
        area = isochrones[isochrones.station.isin(labels.index[labels == k])]
        area.plot(ax=ax, color=cmap(k - 1), alpha=0.5, edgecolor=cmap(k - 1), lw=0.8)
        ax.plot([], [], "s", color=cmap(k - 1), alpha=0.5, label=f"cluster {k}")
    ax.legend(fontsize=7, loc="lower left")
    ax.set_axis_off()
