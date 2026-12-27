"""Map of the streets that can be reached on foot from the 34 stations, with the BRT corridors.

Usage:
    python figures/map_reach.py --minutes 5
    python figures/map_reach.py --minutes 15 --road-density

Needs the output of extract_streets.py.
"""

import argparse

import geopandas as gpd
import matplotlib as mpl
import matplotlib.pyplot as plt
import pandas as pd
import shapely
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from style import ROOT, label_stations, north_arrow, save, scale_bar

from common.stations import (
    CRS_M,
    SHARED_DATA,
    load_isochrones,
    load_kelurahan,
    load_reached_edges,
    load_station_points,
)

BACKGROUND = "#f4f1ea"
CORRIDOR = "#d95f02"
STATION = "#c0392b"
UNREACHED = "#c9d6e3"
DASHED = (0, (4, 3))
M_PER_MIN = 80


def load_corridors() -> gpd.GeoDataFrame:
    """BRT corridors 1 to 14, from the route geometries published by TransJakarta."""
    routes = gpd.read_file(SHARED_DATA / "processed/routes_wgs84.geojson").to_crs(CRS_M)
    numbers = [str(i) for i in range(1, 15)]
    routes = routes[(routes.route_type == "BRT") & routes.route_code.isin(numbers)]
    return routes.sort_values("route_code", key=lambda s: s.astype(int))


def number_corridors(ax, corridors, occupied: list, min_gap_m: float) -> None:
    """Write the number of each corridor on the line, away from stations and other numbers."""
    circle = {"boxstyle": "circle,pad=0.25", "fc": CORRIDOR, "ec": "white", "lw": 0.6}
    text = {"color": "white", "fontweight": "bold", "ha": "center", "va": "center", "zorder": 11}
    for r in corridors.itertuples():
        line = max(shapely.get_parts(shapely.line_merge(r.geometry)), key=lambda g: g.length)
        for position in [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.15, 0.85]:
            point = line.interpolate(position, normalized=True)
            if min(point.distance(p) for p in occupied) > min_gap_m:
                break
        occupied.append(point)
        ax.text(point.x, point.y, r.route_code, fontsize=6, bbox=circle, **text)


def main(minutes: int, road_density: bool) -> None:
    stations = load_station_points()
    kelurahan = load_kelurahan()
    city = kelurahan.union_all()
    streets = gpd.read_file(ROOT / "density/data/jakarta_streets.gpkg").to_crs(CRS_M)
    reached = load_reached_edges()
    reached = reached[reached.t_start_min <= minutes]
    iso = load_isochrones([minutes]).dissolve("station")
    circles = stations.buffer(minutes * M_PER_MIN)
    corridors = load_corridors()

    fig, ax = plt.subplots(figsize=(9, 9.6), facecolor=BACKGROUND, layout="tight")
    kelurahan.dissolve("wadmkk").boundary.plot(ax=ax, color="#b8b2a5", lw=0.6, zorder=1)
    streets[streets.intersects(city)].plot(ax=ax, color=UNREACHED, lw=0.18, zorder=2)
    street_colour = "#2b2b2b" if road_density else "#1f78b4"
    handles = []
    if road_density:
        fabric = pd.read_csv(
            ROOT / "clustering/out/urban_fabric_gradient/tables/urban_fabric_continuous.csv",
            index_col="station",
        )
        density = fabric[f"road_density_{minutes}"]
        norm = mpl.colors.Normalize(density.min(), density.max())
        colours = mpl.colormaps["YlOrRd"](norm(density[iso.index]))
        iso.plot(ax=ax, color=colours, alpha=0.75, edgecolor="#555", lw=0.4, zorder=3)
        bar = fig.colorbar(
            mpl.cm.ScalarMappable(norm, "YlOrRd"), ax=ax, shrink=0.35, aspect=22, pad=0
        )
        bar.set_label(f"Road density in the {minutes}-min isochrone (km/km²)")
        handles.append(Patch(fc="#fd8d3c", ec="#555", alpha=0.75, label=f"{minutes}-min isochrone"))
    reached.plot(ax=ax, color=street_colour, lw=0.3, zorder=4)
    circles.boundary.plot(ax=ax, color=STATION, lw=0.8, ls=DASHED, zorder=5)
    corridors.plot(ax=ax, color=CORRIDOR, lw=1.1, alpha=0.9, zorder=6)
    stations.plot(ax=ax, color=STATION, markersize=14, edgecolor="white", lw=0.6, zorder=8)
    labelled = label_stations(ax, stations, background=BACKGROUND)
    number_corridors(ax, corridors, [*stations.geometry, *labelled], min_gap_m=900)

    distance = f"{minutes * M_PER_MIN:,} m straight line ({minutes} min at 4.8 km/h)"
    handles += [
        Line2D([], [], color=street_colour, lw=1.4, label=f"Street reached in {minutes} min"),
        Line2D([], [], color=UNREACHED, lw=1.4, label="Street not reached"),
        Line2D([], [], color=STATION, lw=1, ls=DASHED, label=distance),
        Line2D([], [], color=CORRIDOR, lw=1.6, label="BRT corridor (number)"),
        Line2D(
            [], [], marker="o", ls="", mfc=STATION, mec="white", ms=5, label="Study station (34)"
        ),
    ]
    reached_km2 = iso.union_all().intersection(city).area / 1e6
    circle_km2 = circles.union_all().intersection(city).area / 1e6
    title = (
        f"{reached_km2:.1f} of {city.area / 1e6:.0f} km² of Jakarta is within a {minutes}-min walk\n"
        f"({circle_km2:.1f} km² inside the circles)"
    )
    ax.legend(handles=handles, title=title, loc="lower left", frameon=False, alignment="left")
    scale_bar(ax, ax.get_xlim()[1] - 7000, ax.get_ylim()[0] + 1500, 5000, gap_m=400)
    north_arrow(ax, y=0.97)
    ax.set_axis_off()
    name = f"map_reach_{minutes}min" + ("_road_density" if road_density else "")
    save(fig, name, bbox_inches="tight")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--minutes", type=int, choices=[5, 10, 15], default=5)
    ap.add_argument("--road-density", action="store_true", help="colour the isochrones")
    args = ap.parse_args()
    main(args.minutes, args.road_density)
