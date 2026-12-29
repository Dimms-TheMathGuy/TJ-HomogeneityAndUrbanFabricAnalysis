"""Fig. 1: the 34 study stations in Jakarta."""

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from style import BOUNDARY, label_stations, north_arrow, save, scale_bar

from common.stations import load_kelurahan, load_station_points

HIGHLIGHT = "Rasuna Said"  # shown in Fig. 3
CITY_LABELS = {  # position in axes coordinates
    "Jakarta Utara": (0.85, 0.795),
    "Jakarta Barat": (0.21, 0.755),
    "Jakarta Pusat": (0.535, 0.615),
    "Jakarta Selatan": (0.55, 0.20),
    "Jakarta Timur": (0.80, 0.33),
}


def main() -> None:
    stations = load_station_points()
    kelurahan = load_kelurahan()

    fig, ax = plt.subplots(figsize=(3.5, 3.25), layout="tight")
    kelurahan.dissolve("wadmkk").plot(ax=ax, lw=0.7, zorder=0, **BOUNDARY)
    kelurahan.boundary.plot(ax=ax, color="#d9d9d9", lw=0.25, zorder=1)
    stations.plot(ax=ax, color="#1f4e9a", markersize=10, edgecolor="k", lw=0.4, zorder=11)
    star = {"marker": "*", "color": "#e31a1c", "edgecolor": "k", "lw": 0.4}
    stations[stations.station == HIGHLIGHT].plot(ax=ax, markersize=90, zorder=12, **star)
    label_stations(ax, stations, fontsize=4.6)
    grey = {"fontsize": 5.4, "color": "#7a7a7a", "style": "italic", "ha": "center", "zorder": 2}
    for city, (x, y) in CITY_LABELS.items():
        ax.text(x, y, city, transform=ax.transAxes, **grey)

    scale_bar(ax, ax.get_xlim()[0] + 1500, ax.get_ylim()[0] + 5200, 5000, gap_m=500)
    north_arrow(ax)
    marker = {"ls": "", "mec": "k"}
    ax.legend(
        handles=[
            Line2D([], [], marker="o", mfc="#1f4e9a", ms=4, label="Study station", **marker),
            Line2D(
                [], [], marker="*", mfc="#e31a1c", ms=8, label=f"{HIGHLIGHT} (Fig. 3)", **marker
            ),
        ],
        loc="lower left",
        fontsize=5.5,
    )
    ax.set_axis_off()
    save(fig, "fig1_study_area", bbox_inches="tight")


if __name__ == "__main__":
    main()
