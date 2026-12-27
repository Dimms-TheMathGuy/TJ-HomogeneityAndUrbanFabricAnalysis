"""Fig. 1: the 34 study stations in Jakarta."""

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from style import BOUNDARY, north_arrow, save, scale_bar

from common.stations import load_kelurahan, load_station_points

WIDTH, HEIGHT = 2.298, 2.375  # inches, size of the frame in the paper
HIGHLIGHT = "Rasuna Said"  # shown in Fig. 3


def fit_to_frame(ax, bounds, margin: float = 1.04) -> None:
    """Centre the map and extend the shorter side, so that the axes fill the frame."""
    x0, y0, x1, y1 = bounds
    half_w, half_h = margin * (x1 - x0) / 2, margin * (y1 - y0) / 2
    half_w = max(half_w, half_h * WIDTH / HEIGHT)
    half_h = max(half_h, half_w * HEIGHT / WIDTH)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ax.set(xlim=(cx - half_w, cx + half_w), ylim=(cy - half_h, cy + half_h), aspect="equal")


def main() -> None:
    stations = load_station_points()
    kelurahan = load_kelurahan()
    cities = kelurahan.dissolve("wadmkk")

    fig = plt.figure(figsize=(WIDTH, HEIGHT))
    ax = fig.add_axes([0, 0, 1, 1])
    cities.plot(ax=ax, lw=0.7, zorder=0, **BOUNDARY)
    kelurahan.boundary.plot(ax=ax, color="#d9d9d9", lw=0.25, zorder=1)
    stations.plot(ax=ax, color="#1f4e9a", markersize=14, edgecolor="k", lw=0.4, zorder=6)
    star = {"marker": "*", "color": "#e31a1c", "edgecolor": "k", "lw": 0.4}
    stations[stations.station == HIGHLIGHT].plot(ax=ax, markersize=110, zorder=7, **star)

    fit_to_frame(ax, cities.total_bounds)
    scale_bar(ax, ax.get_xlim()[0] + 1200, ax.get_ylim()[0] + 5600, 5000, gap_m=500)
    north_arrow(ax)
    marker = {"ls": "", "mec": "k"}
    ax.legend(
        handles=[
            Line2D([], [], marker="o", mfc="#1f4e9a", ms=4.5, label="Study station (34)", **marker),
            Line2D(
                [], [], marker="*", mfc="#e31a1c", ms=8, label=f"{HIGHLIGHT} (Fig. 3)", **marker
            ),
        ],
        loc="lower left",
        fontsize=6.3,
        borderpad=0.3,
        handletextpad=0.2,
        borderaxespad=0.2,
    )
    ax.set_axis_off()
    save(fig, "fig1_study_area")


if __name__ == "__main__":
    main()
