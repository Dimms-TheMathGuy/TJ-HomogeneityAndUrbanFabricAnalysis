"""Fig. 3: walking isochrones and POIs of one station (Rasuna Said).

The footprints are read from the raw Open Buildings tile on the first run and kept in
density/data/footprints_<station>.csv.
"""

import argparse

import duckdb
import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from style import ROOT, save, scale_bar

from common.stations import CRS_M, load_exits, load_isochrones, load_platforms, load_reached_edges

WIDTH, HEIGHT = 3.389, 2.35  # inches
MAP_SHARE = HEIGHT / WIDTH  # the map is square, the legend takes the rest
FILL = {5: "#f59e72", 10: "#facba6", 15: "#fde0c5"}
EDGE = "#b5532b"
POI_STYLE = {
    "office": ("o", "#1f78b4", "Office"),
    "health": ("P", "#e31a1c", "Hospital / clinic"),
    "mall": ("s", "#6a3d9a", "Mall"),
    "higher_education": ("^", "#33a02c", "University / college"),
    "secondary_school": ("v", "#b15928", "Secondary school"),
    "terminal": ("h", "#ff7f00", "Terminal"),
    "rail_station": ("D", "#000000", "Rail station"),
}


def load_footprints(station: str, area) -> gpd.GeoSeries:
    """Building footprints (confidence >= 0.70) that intersect the area."""
    cache = ROOT / f"density/data/footprints_{station.lower().replace(' ', '_')}.csv"
    if not cache.exists():
        x0, y0, x1, y1 = gpd.GeoSeries([area.buffer(200)], crs=CRS_M).to_crs(4326).total_bounds
        duckdb.execute(f"""
            COPY (
                SELECT confidence, geometry
                FROM read_csv('{(ROOT / "density/data/2e7_buildings.csv").as_posix()}')
                WHERE latitude BETWEEN {y0} AND {y1} AND longitude BETWEEN {x0} AND {x1}
            ) TO '{cache.as_posix()}' (FORMAT csv, HEADER true)
        """)
    table = duckdb.sql(
        f"SELECT geometry FROM read_csv('{cache.as_posix()}') WHERE confidence >= 0.70"
    ).df()
    footprints = gpd.GeoSeries.from_wkt(table.geometry, crs=4326).to_crs(CRS_M)
    return footprints[footprints.intersects(area)]


def draw_map(ax, station: str, poi: gpd.GeoDataFrame) -> None:
    iso = load_isochrones().query("station == @station").set_index("threshold_min").geometry
    platforms = load_platforms().query("station == @station")
    exits = load_exits().query("station == @station")

    load_footprints(station, iso[15].buffer(120)).plot(ax=ax, color="#cfcfcf", lw=0)
    for T in [15, 10, 5]:
        area = gpd.GeoSeries([iso[T]], crs=CRS_M)
        area.plot(ax=ax, color=FILL[T], alpha=0.55, edgecolor=EDGE, lw=0.6)
    load_reached_edges(station).plot(ax=ax, color="#6b6b6b", lw=0.35)
    gpd.GeoSeries([platforms.buffer(500).union_all()]).boundary.plot(
        ax=ax, color="k", lw=0.7, ls="--"
    )
    for category, (marker, colour, _) in POI_STYLE.items():
        p = poi[poi.category == category].geometry
        zorder = 8 if category == "rail_station" else 5  # above the platform if they coincide
        ax.scatter(p.x, p.y, marker=marker, s=15, c=colour, edgecolors="w", lw=0.4, zorder=zorder)
    black = {"edgecolors": "k", "lw": 0.7}
    ax.scatter(exits.geometry.x, exits.geometry.y, marker="^", s=22, c="white", zorder=6, **black)
    ax.scatter(
        platforms.geometry.x, platforms.geometry.y, marker="s", s=48, c="#ffd60a", zorder=7, **black
    )

    x0, y0, x1, y1 = iso[15].buffer(60).bounds
    ax.set(xlim=(x0, x1), ylim=(y0, y1), aspect="equal", xticks=[], yticks=[], xlabel="", ylabel="")
    scale_bar(ax, x1 - 560, y0 + 70, 500, gap_m=40)


def legend_handles(categories: set[str]) -> list:
    handles = [Patch(fc=FILL[T], ec=EDGE, label=f"{T} min") for T in [5, 10, 15]]
    handles += [
        Line2D([], [], color="k", ls="--", lw=0.7, label="500 m from platform"),
        Line2D([], [], marker="s", ls="", mfc="#ffd60a", mec="k", label="Platform"),
        Line2D([], [], marker="^", ls="", mfc="white", mec="k", label="Exit"),
    ]
    for category, (marker, colour, label) in POI_STYLE.items():
        if category in categories:
            style = {"marker": marker, "ls": "", "mfc": colour, "mec": "white", "ms": 5}
            handles.append(Line2D([], [], label=label, **style))
    return handles


def main(station: str) -> None:
    poi = gpd.read_file(ROOT / "density/out/poi_clean.gpkg").query("station == @station")
    fig = plt.figure(figsize=(WIDTH, HEIGHT))
    draw_map(fig.add_axes([0.005, 0.005, MAP_SHARE - 0.01, 0.99]), station, poi)
    fig.legend(
        handles=legend_handles(set(poi.category)),
        loc="center left",
        bbox_to_anchor=(MAP_SHARE + 0.005, 0.5),
        fontsize=6.2,
        frameon=False,
        handletextpad=0.4,
        labelspacing=0.55,
        borderaxespad=0,
    )
    save(fig, f"fig3_isochrone_poi_{station.lower().replace(' ', '_')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--station", default="Rasuna Said")
    main(ap.parse_args().station)
