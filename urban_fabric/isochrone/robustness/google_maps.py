"""Compare the walking distances of the network with Google Maps.

1. sample: draw test points near the 5- and 10-min limits in four directions per stop.
       python robustness/google_maps.py sample --stops Karet Penjaringan "Pasar Rumput"
2. Open each gmaps_url and fill in google_dist_m (and google_min) in validation_points.csv.
3. score: distance error per threshold and per stop.
       python robustness/google_maps.py score

update recomputes the model distances of the same points after the network has changed, and paths
exports the model routes as lines, to compare them with the Google routes.

Distances are compared from the exit, not the platform, because Google Maps starts at the exit.
Times are not scored, because Google rounds them to whole minutes.
"""

import argparse
import logging
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from _inputs import RESULTS, iso, output_dir
from shapely.ops import linemerge

log = logging.getLogger("google_maps")
CSV = RESULTS / "google_maps/validation_points.csv"
DIRECTIONS = ["north", "east", "south", "west"]


def read_points(path) -> pd.DataFrame:
    """Read the CSV; Excel with Indonesian settings saves it with semicolons."""
    df = pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig")
    df["google_dist_m"] = pd.to_numeric(df["google_dist_m"], errors="coerce")
    return df


def load_network(config: str):
    """Config, prepared network, snapped exits and the nodes that points may be snapped to."""
    cfg = iso.read_config(config)
    exits = iso.load_entrances(cfg)
    graph = iso.prepare_graph(iso.load_graph(cfg, exits), cfg)
    targets = iso.main_component(graph)
    iso.snap(graph, exits, targets)
    return cfg, graph, exits, targets


def points(lon: pd.Series, lat: pd.Series, epsg: int) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(geometry=gpd.points_from_xy(lon, lat), crs=4326).to_crs(epsg)


def nearest_exit_times(graph, exits, m_per_min: float, t_max: float) -> pd.DataFrame:
    """Walking time from the nearest exit to every node within t_max, with the exit used."""
    best = {}
    for _, e in exits.iterrows():
        start = e["snap_dist_m"] / m_per_min
        times = nx.single_source_dijkstra_path_length(
            graph, e["node"], cutoff=t_max - start, weight="time_min"
        )
        for node, t in times.items():
            if t + start < best.get(node, (np.inf,))[0]:
                best[node] = (t + start, e["entrance_id"])
    return pd.DataFrame.from_dict(best, orient="index", columns=["time_min", "entrance_id"])


def sample(args) -> None:
    rng = np.random.default_rng(args.seed)
    cfg, graph, exits, _ = load_network(args.config)
    v = iso.walking_speed(cfg)
    rows = []
    for stop, grp in exits.groupby("stop"):
        if args.stops and stop not in args.stops:
            continue
        times = nearest_exit_times(graph, grp, v, max(args.thresholds))
        x = np.array([graph.nodes[n]["x"] for n in times.index]) - grp.geometry.x.mean()
        y = np.array([graph.nodes[n]["y"] for n in times.index]) - grp.geometry.y.mean()
        bearing = (np.degrees(np.arctan2(x, y)) + 360) % 360
        times["direction"] = np.array(DIRECTIONS)[(((bearing + 45) % 360) // 90).astype(int)]
        for T in args.thresholds:
            near_limit = times[times.time_min.between(args.lo_frac * T, T)]
            for direction in DIRECTIONS:
                nodes = near_limit[near_limit.direction == direction]
                if nodes.empty:
                    log.warning("%s, %g min: no point to the %s", stop, T, direction)
                    continue
                p = nodes.iloc[rng.integers(len(nodes))]
                rows.append(
                    {
                        "stop": stop,
                        "threshold_min": T,
                        "direction": direction,
                        "entrance_id": p.entrance_id,
                        "model_min": round(p.time_min, 2),
                        "model_dist_m": round(p.time_min * v),
                        "geometry": iso.node_point(graph, p.name),
                    }
                )
    pts = gpd.GeoDataFrame(rows, geometry="geometry", crs=exits.crs).to_crs(4326)
    start = exits.to_crs(4326).set_index("entrance_id").geometry[pts.entrance_id]
    pts["entrance_lat"], pts["entrance_lon"] = start.y.round(7).values, start.x.round(7).values
    pts["dest_lat"], pts["dest_lon"] = pts.geometry.y.round(7), pts.geometry.x.round(7)
    pts["gmaps_url"] = [
        "https://www.google.com/maps/dir/?api=1&travelmode=walking"
        f"&origin={r.entrance_lat},{r.entrance_lon}&destination={r.dest_lat},{r.dest_lon}"
        for r in pts.itertuples()
    ]
    pts[["google_min", "google_dist_m", "note"]] = ""
    if CSV.exists():
        raise SystemExit(f"{CSV} exists. Rename it first, so that filled-in distances are kept.")
    output_dir("google_maps")
    pts.drop(columns="geometry").to_csv(CSV, index=False)
    log.info("Saved %s (%d points)", CSV, len(pts))


def errors(d: pd.DataFrame) -> pd.Series:
    rel = (d.model_dist_m - d.google_dist_m).abs() / d.google_dist_m
    return pd.Series(
        {
            "n": len(d),
            "mape_pct": 100 * rel.mean(),
            "median_error_pct": 100 * rel.median(),
            "within_20_pct": 100 * (rel <= 0.2).mean(),
            "median_model_google_ratio": (d.model_dist_m / d.google_dist_m).median(),
        }
    )


def score(args) -> None:
    df = read_points(args.csv).dropna(subset="google_dist_m")
    if df.empty:
        raise SystemExit("google_dist_m is still empty.")
    for by in ["threshold_min", "stop"]:
        table = df.groupby(by).apply(errors, include_groups=False)
        print(table.round(2).to_string(), end="\n\n")
    print(errors(df).round(2).to_string())


def update(args) -> None:
    df = read_points(args.csv)
    cfg, graph, exits, targets = load_network(args.config)
    v = iso.walking_speed(cfg)
    dest = points(df.dest_lon, df.dest_lat, cfg["crs"]["metric_epsg"])
    iso.snap(graph, dest, targets)
    for i, r in df.iterrows():
        times = nearest_exit_times(graph, exits[exits.stop == r["stop"]], v, t_max=60)
        t, exit_id = times.loc[dest.node[i], ["time_min", "entrance_id"]]
        t += dest.snap_dist_m[i] / v
        df.loc[i, ["model_min", "model_dist_m", "entrance_id"]] = [
            round(t, 2),
            round(t * v),
            exit_id,
        ]
    out = Path(args.csv).with_name("validation_points_updated.csv")
    df.to_csv(out, index=False)
    log.info("Saved %s", out)


def paths(args) -> None:
    df = read_points(args.csv)
    cfg, graph, _, targets = load_network(args.config)
    epsg = cfg["crs"]["metric_epsg"]
    start = points(df.entrance_lon, df.entrance_lat, epsg)
    dest = points(df.dest_lon, df.dest_lat, epsg)
    iso.snap(graph, start, targets)
    iso.snap(graph, dest, targets)
    routes = []
    for a, b in zip(start.node, dest.node):
        nodes = nx.dijkstra_path(graph, a, b, weight="time_min")
        steps = [
            min(graph[u][v].values(), key=lambda d: d["time_min"])["geom_uv"]
            for u, v in zip(nodes[:-1], nodes[1:])
        ]
        routes.append(linemerge(steps) if steps else None)
    cols = ["stop", "threshold_min", "direction", "model_dist_m", "google_dist_m"]
    out = output_dir("google_maps") / "model_routes.gpkg"
    gpd.GeoDataFrame(df[cols], geometry=routes, crs=epsg).to_file(out, driver="GPKG")
    log.info("Saved %s", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Compare walking distances with Google Maps.")
    ap.add_argument("command", choices=["sample", "score", "update", "paths"])
    ap.add_argument("--config", default="config_isochrone.yaml")
    ap.add_argument("--csv", default=CSV)
    ap.add_argument("--stops", nargs="*", help="sample: default all stops")
    ap.add_argument("--thresholds", nargs="*", type=float, default=[5, 10])
    ap.add_argument("--lo-frac", type=float, default=0.8, help="sample between lo_frac*T and T")
    ap.add_argument("--seed", type=int, default=42)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = ap.parse_args()
    {"sample": sample, "score": score, "update": update, "paths": paths}[args.command](args)
