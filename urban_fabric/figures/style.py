"""Settings and map elements shared by the figure scripts."""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
from shapely import Point

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "figures/out"
sys.path.insert(0, str(ROOT))

COLUMN_WIDTH = 3.5  # inches, one column of the IEEE template
BOUNDARY = {"color": "#f4f4f1", "edgecolor": "#8c8c8c"}

plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
        "font.size": 7,
        "axes.linewidth": 0.8,
        "xtick.direction": "in",
        "ytick.direction": "in",
    }
)

# Label position of each station on the city maps: offset in metres and horizontal alignment.
RIGHT, LEFT = (380, -100, "left"), (-380, -100, "right")
ABOVE, BELOW = (0, 500, "center"), (0, -650, "center")
LABEL_OFFSET = {
    "Cililitan": RIGHT,
    "Denpasar": (380, -450, "left"),
    "Duri Kepa": LEFT,
    "Gelanggang Remaja": RIGHT,
    "Jelambar": LEFT,
    "Jembatan Besi": LEFT,
    "Jembatan Item": RIGHT,
    "Jembatan Merah": RIGHT,
    "Juanda": RIGHT,
    "Kalideres": ABOVE,
    "Karet": (-380, 350, "right"),
    "Kemayoran": RIGHT,
    "Makasar": RIGHT,
    "Mambo": RIGHT,
    "Mangga Dua Raya": RIGHT,
    "Pasar Cempaka Putih": (380, -600, "left"),
    "Pasar Enjo": RIGHT,
    "Pasar Rumput": RIGHT,
    "Pedongkelan": RIGHT,
    "Penjaringan": LEFT,
    "Permata Hijau": LEFT,
    "Petukangan D'Masiv": LEFT,
    "Pulo Nangka": BELOW,
    "Rasuna Said": RIGHT,
    "Rawamangun": RIGHT,
    "Salemba": LEFT,
    "Senayan Bank DKI": (-380, -650, "right"),
    "Simpang Ragunan Ar-Raudhah": (0, -750, "center"),
    "Sunter Kelapa Gading": RIGHT,
    "Tanjung Duren": LEFT,
    "Tarakan": BELOW,
    "Underpass Lebak Bulus": LEFT,
    "Walikota Jakarta Timur": ABOVE,
    "Warung Jati": LEFT,
}


def label_stations(ax, stations, fontsize: float = 6, background: str = "white") -> list[Point]:
    """Write the station names and return points on the labels, for placing other text."""
    box = {"boxstyle": "square,pad=0.05", "fc": background, "ec": "none", "alpha": 0.7}
    towards_middle = {"left": 1000, "right": -1000, "center": 0}
    labelled = []
    for s in stations.itertuples():
        dx, dy, ha = LABEL_OFFSET[s.station]
        x, y = s.geometry.x + dx, s.geometry.y + dy
        ax.text(x, y, s.station, fontsize=fontsize, ha=ha, va="center", zorder=10, bbox=box)
        labelled.append(Point(x + towards_middle[ha], y))
    return labelled


def scale_bar(ax, x: float, y: float, length_m: float, gap_m: float) -> None:
    """Scale bar with its left end at (x, y) in map coordinates."""
    label = f"{length_m / 1000:g} km" if length_m >= 1000 else f"{length_m:g} m"
    ax.plot([x, x + length_m], [y, y], "k-", lw=1.5, zorder=12)
    ax.text(x + length_m / 2, y + gap_m, label, ha="center", fontsize=6.5, zorder=12)


def north_arrow(ax, x: float = 0.96, y: float = 0.95) -> None:
    arrow = {"arrowstyle": "-|>", "color": "k"}
    ax.annotate("N", (x, y), (x, y - 0.08), xycoords="axes fraction", ha="center", arrowprops=arrow)


def save(fig, name: str, **kwargs) -> None:
    """Save as PNG (600 dpi) and PDF in figures/out."""
    OUT.mkdir(exist_ok=True)
    for ext in ["png", "pdf"]:
        fig.savefig(OUT / f"{name}.{ext}", dpi=600, **kwargs)
    print(f"Saved {OUT / name}.png and .pdf")
