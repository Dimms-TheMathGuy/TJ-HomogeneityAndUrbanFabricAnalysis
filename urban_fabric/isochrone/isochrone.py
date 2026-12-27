"""Walking isochrones from the exits of TransJakarta BRT stops.

All exits of a stop are sources of one multi-source Dijkstra run, so every network node gets the
walking time from its nearest exit. The streets reached within T minutes are cut exactly at T,
turned into points and enclosed by a concave hull, and the polygon is cut along railways, motorways
and rivers that have no crossing. Polygons are nested (5 within 10 within 15 min).

Output: a GeoPackage with the layers isochrone_poly, isochrone_lines, node_times, entrance_snapped,
reached_edges and barriers, and a summary CSV (one row per stop, exit set and threshold).

Usage:
    python isochrone.py --config config_isochrone.yaml
    python isochrone.py --config config_isochrone.yaml --stops Karet "Pasar Rumput"
"""

from __future__ import annotations

import argparse
import logging
import re
import time
from pathlib import Path

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd
import shapely
import yaml
from shapely.geometry import LineString, MultiLineString, Point
from shapely.ops import substring

log = logging.getLogger("isochrone")
SRC = "__SRC__"  # temporary super-source node of the multi-source Dijkstra


def to_bool(v) -> bool:
    return str(v).strip().upper() in {"TRUE", "1", "YES"}


def load_entrances(cfg: dict) -> gpd.GeoDataFrame:
    """Read the digitized stop exits; path_length_m is the walked length from exit to platform."""
    ec = cfg["entrance"]
    src = gpd.read_file(cfg["input"]["entrance_geojson"])
    pts = src[src["feature_role"] == "entrance_point"].copy()
    df = pts.rename(columns={"nama_halte": "stop"})
    df["stop"] = df["stop"].str.strip().str.replace(r"^kalideres$", "Kalideres", regex=True)
    df["path_length_m"] = pd.to_numeric(df["path_length_kml_m"])
    log.info("Exits: %d points, %d stops", len(df), df["stop"].nunique())

    df["gate_inferred"] = df["gate_inferred"].map(to_bool)
    df["remarks"] = df["remarks"].fillna("")
    df["has_lift"] = df["access_type"].str.contains("lift", case=False, na=False)

    if ec.get("exclude_stops"):
        df = df[~df["stop"].isin(ec["exclude_stops"])]
    if not ec.get("include_gate_inferred", True):
        df = df[~df["gate_inferred"]]
    scen = ec.get("denpasar_scenario")
    if scen:
        is_dps = df["stop"].str.startswith("Denpasar")
        df = df[~is_dps | df["remarks"].str.contains(scen, regex=False)]

    gdf = gpd.GeoDataFrame(df, geometry="geometry", crs=src.crs)
    return gdf.to_crs(cfg["crs"]["metric_epsg"])


def load_platforms(cfg: dict) -> gpd.GeoDataFrame:
    """Read the digitized platforms, one point per platform_id."""
    p = pd.read_csv(cfg["input"]["platform_csv"]).dropna(subset=["platform_id"])
    p = p.drop_duplicates("platform_id")
    p = gpd.GeoDataFrame(p, geometry=gpd.points_from_xy(p["lon"], p["lat"]), crs=4326)
    return p.to_crs(cfg["crs"]["metric_epsg"])


def qc_platform_distance(ent: gpd.GeoDataFrame, plat: gpd.GeoDataFrame, max_m: float) -> set[str]:
    """Stops with an exit too far from its platform (likely a coordinate error)."""
    pg = plat.set_index("platform_id").geometry.to_dict()
    d = ent.apply(
        lambda r: r.geometry.distance(pg[r["platform_id"]]) if r["platform_id"] in pg else np.nan,
        axis=1,
    )
    for _, r in ent[d.isna()].iterrows():
        log.warning("QC: platform %s for %s not found", r["platform_id"], r["entrance_id"])
    ent["dist_to_platform_m"] = d.round(1)
    bad = set(ent.loc[d > max_m, "stop"])
    for h in sorted(bad):
        log.warning("QC: %s skipped, an exit is > %.0f m from its platform", h, max_m)
    return bad


def walking_speed(cfg: dict) -> float:
    """Walking speed in metres per minute."""
    return cfg["walk"]["speed_kmh"] * 1000 / 60


def reach_m(cfg: dict) -> float:
    """Distance walked within the largest threshold, in metres."""
    return max(cfg["walk"]["thresholds_min"]) * walking_speed(cfg)


def load_graph(cfg: dict, ent: gpd.GeoDataFrame) -> nx.MultiDiGraph:
    """Read the cached walking network, or download it with OSMnx on the first run."""
    nc = cfg["network"]
    ox.settings.requests_timeout = nc.get("requests_timeout", 600)
    ox.settings.overpass_rate_limit = False  # the /status check often hangs on public servers
    if nc.get("overpass_url"):
        ox.settings.overpass_url = nc["overpass_url"]
    path = Path(nc["graphml_path"])
    if nc["source"] == "graphml" or path.exists():
        log.info("Reading network from %s", path)
        G = ox.load_graphml(path)
    else:
        # union of buffers around the exits; simplified, because the server rejects very long polygons
        area = ent.geometry.buffer(reach_m(cfg) + nc["bbox_margin_m"]).union_all().simplify(30)
        poly = gpd.GeoSeries([area], crs=ent.crs).to_crs(4326).iloc[0]
        log.info("Downloading OSM network (%s)...", nc["network_type"])
        ox.settings.max_query_area_size = nc.get("max_query_area_m2", 1e8)
        for attempt in range(1, 6):
            try:
                G = ox.graph_from_polygon(
                    poly, network_type=nc["network_type"], simplify=True, retain_all=True
                )
                break
            except Exception as e:  # connection reset or server timeout
                if attempt == 5:
                    raise
                wait = 15 * attempt
                log.warning(
                    "Download failed (%s: %s). Retry %d/5 in %d s...",
                    type(e).__name__,
                    str(e)[:80],
                    attempt,
                    wait,
                )
                time.sleep(wait)
        path.parent.mkdir(parents=True, exist_ok=True)
        ox.save_graphml(G, path)
    return ox.project_graph(G, to_crs=f"EPSG:{cfg['crs']['metric_epsg']}")


def _vals(v) -> set:
    """OSM tag values as a set: lists, lists stored as text in GraphML, and 'a;b' values."""
    if isinstance(v, (list, tuple, set)):
        items = [str(x) for x in v]
    elif v is None:
        return set()
    else:
        t = str(v).strip()
        items = re.findall(r"'([^']*)'", t) if t.startswith("[") else t.split(";")
    return {x.strip() for x in items if x.strip() and x.strip().lower() not in ("nan", "none")}


def apply_private_policy(G: nx.MultiDiGraph, cfg: dict) -> None:
    """Handle edges with access=private/no as set in network.private_policy.

    keep: keep all of them; drop: remove all; residential_only: keep only those whose highway types
    are all in private_allowed_highway.
    """
    nc = cfg["network"]
    policy = nc.get("private_policy", "residential_only")
    priv = set(nc.get("private_access_values", ["private", "no"]))
    allowed = set(nc.get("private_allowed_highway", ["residential", "living_street", "service"]))
    if policy == "keep":
        return
    rm, kept = [], 0
    for u, v, k, d in G.edges(keys=True, data=True):
        if not (_vals(d.get("access")) & priv):
            continue
        if policy == "residential_only" and _vals(d.get("highway")) <= allowed:
            kept += 1
            continue
        rm.append((u, v, k))
    G.remove_edges_from(rm)
    log.info("Private roads (policy=%s): %d edges kept, %d edges removed", policy, kept, len(rm))


def node_point(G: nx.MultiDiGraph, n) -> Point:
    return Point(G.nodes[n]["x"], G.nodes[n]["y"])


def prepare_graph(G: nx.MultiDiGraph, cfg: dict) -> nx.MultiDiGraph:
    """Remove non-walkable edges and add geometry (oriented u to v), length and time to every edge."""
    apply_private_policy(G, cfg)
    drop_svc = {x.lower() for x in (cfg["network"].get("drop_service") or [])}
    if drop_svc:
        rm = [
            (u, v, k)
            for u, v, k, d in G.edges(keys=True, data=True)
            if {x.lower() for x in _vals(d.get("service"))} & drop_svc
        ]
        G.remove_edges_from(rm)
        log.info("Removed %d edges with service %s", len(rm), sorted(drop_svc))
    drop = set(cfg["network"].get("drop_highway_types") or [])
    if drop:
        rm = [
            (u, v, k)
            for u, v, k, d in G.edges(keys=True, data=True)
            if _vals(d.get("highway")) & drop
        ]
        G.remove_edges_from(rm)
        log.info("Removed %d edges of type %s", len(rm), sorted(drop))
    m_per_min = walking_speed(cfg)
    for u, v, d in G.edges(data=True):
        pu, pv = node_point(G, u), node_point(G, v)
        geom = d.get("geometry")
        if geom is None:
            geom = LineString([pu, pv])
        elif Point(geom.coords[0]).distance(pu) > Point(geom.coords[-1]).distance(pu):
            geom = LineString(list(geom.coords)[::-1])
        d["geom_uv"] = geom
        d["len_m"] = geom.length
        d["time_min"] = geom.length / m_per_min
    return G


def main_component(G: nx.MultiDiGraph, min_nodes: int = 100) -> set:
    """Nodes of all connected components with at least min_nodes nodes.

    Exits are not snapped to smaller islands, e.g. a footway that is not joined to the sidewalk.
    Several components can be valid, because the network is downloaded around each stop.
    """
    return set().union(*(c for c in nx.weakly_connected_components(G) if len(c) >= min_nodes))


def snap_targets(G: nx.MultiDiGraph, cfg: dict) -> set | None:
    """Nodes that exits may be snapped to, as set in the entrance section of the config."""
    ec = cfg["entrance"]
    if not ec.get("snap_main_component", True):
        return None
    return main_component(G, ec.get("snap_min_component_nodes", 100))


def snap(G: nx.MultiDiGraph, ent: gpd.GeoDataFrame, allowed: set | None = None) -> None:
    """Snap each exit to the nearest node, restricted to `allowed` if given. Modifies ent.

    snap_island_m is the distance to the nearest node without the restriction; a smaller value than
    snap_dist_m means that the exit would have been attached to a network island.
    """
    ids_all = np.empty(G.number_of_nodes(), dtype=object)
    ids_all[:] = list(G.nodes)
    xy_all = np.array([(G.nodes[n]["x"], G.nodes[n]["y"]) for n in ids_all])
    ids, xy = ids_all, xy_all
    if allowed is not None:
        mask = np.array([n in allowed for n in ids_all], dtype=bool)
        ids, xy = ids_all[mask], xy_all[mask]
    near, dist, dist_any = [], [], []
    for p in ent.geometry:
        d2 = (xy[:, 0] - p.x) ** 2 + (xy[:, 1] - p.y) ** 2
        d2_any = (xy_all[:, 0] - p.x) ** 2 + (xy_all[:, 1] - p.y) ** 2
        i = int(np.argmin(d2))
        near.append(ids[i])
        dist.append(float(np.sqrt(d2[i])))
        dist_any.append(float(np.sqrt(d2_any.min())))
    ent["node"] = near
    ent["snap_dist_m"] = np.round(dist, 1)
    ent["snap_island_m"] = np.round(dist_any, 1)


def exit_sources(
    exits: gpd.GeoDataFrame, m_per_min: float, extra_m=0.0, add_snap_cost=True
) -> dict:
    """Dijkstra sources {node: start time in minutes} for a set of snapped exits."""
    walk_m = pd.Series(0.0, index=exits.index) + extra_m
    if add_snap_cost:
        walk_m += exits["snap_dist_m"]
    sources = {}
    for node, m in zip(exits["node"], walk_m):
        sources[node] = min(m / m_per_min, sources.get(node, np.inf))
    return sources


def reach_times(G: nx.MultiDiGraph, sources: dict, cutoff: float) -> dict:
    """Walking time (min) from the nearest source to every node within cutoff."""
    G.add_node(SRC)
    for n, c in sources.items():
        G.add_edge(SRC, n, key=0, time_min=c)
    try:
        dist = nx.single_source_dijkstra_path_length(G, SRC, cutoff=cutoff, weight="time_min")
    finally:
        G.remove_node(SRC)
    dist.pop(SRC, None)
    return dist


def _tag(d: dict, k: str) -> str | None:
    """OSM tag as text, joined with ';' if it has several values."""
    v = d.get(k)
    if isinstance(v, list):
        return ";".join(map(str, v))
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)


def _incident_edges(G, n):
    return [*G.out_edges(n, keys=True, data=True), *G.in_edges(n, keys=True, data=True)]


def reached_segments(G, dist: dict, T: float, m_per_min: float):
    """Street pieces reached within T minutes, and their total length in metres.

    An edge can be entered from both ends. In the length, two-way edges count once.
    """
    segs, seen, uniq_len = [], set(), {}
    for n, dn in dist.items():
        if dn >= T:
            continue
        for u, v, k, d in _incident_edges(G, n):
            if (u, v, k) in seen or u == SRC or v == SRC:
                continue
            seen.add((u, v, k))
            geom, L = d["geom_uv"], d["len_m"]
            if L == 0:
                continue
            du, dv = dist.get(u, np.inf), dist.get(v, np.inf)
            ru = min(L, (T - du) * m_per_min) if du < T else 0.0
            rv = min(L, (T - dv) * m_per_min) if dv < T else 0.0
            if ru > 0:
                segs.append(substring(geom, 0, ru))
            if rv > 0:
                segs.append(substring(geom, L - rv, L))
            ukey = (min(u, v), max(u, v), k)
            uniq_len[ukey] = max(uniq_len.get(ukey, 0.0), min(L, ru + rv))
    segs = [s for s in segs if not s.is_empty and s.length > 0]
    return segs, sum(uniq_len.values())


def reached_edges_records(G, dist: dict, T: float, stop: str, mode: str):
    """Whole edges first reached before T, with their OSM tags."""
    recs, seen = [], set()
    candidates = [e for n, dn in dist.items() if dn < T for e in _incident_edges(G, n)]
    for u, v, k, d in candidates:
        if u == SRC or v == SRC:
            continue
        t0 = min(dist.get(u, np.inf), dist.get(v, np.inf))
        ukey = (min(u, v), max(u, v), k)
        if t0 >= T or ukey in seen:
            continue
        seen.add(ukey)
        recs.append(
            {
                "stop": stop,
                "offset_mode": mode,
                "t_start_min": round(t0, 2),
                "highway": _tag(d, "highway"),
                "access": _tag(d, "access"),
                "service": _tag(d, "service"),
                "name": _tag(d, "name"),
                "length_m": round(d["len_m"], 1),
                "geometry": d["geom_uv"],
            }
        )
    return recs


def n_intersections(G, dist: dict, T: float) -> int:
    """Reached nodes where at least three streets meet."""
    c = 0
    for n, dn in dist.items():
        if dn >= T:
            continue
        sc = G.nodes[n].get("street_count")
        if sc is None:
            sc = len(set(G.successors(n)) | set(G.predecessors(n)))
        c += int(sc) >= 3
    return c


def exit_links(G, exits: gpd.GeoDataFrame, sources: dict, T: float) -> list:
    """Straight lines from the exits to their snapped nodes, so that the exit itself is covered."""
    links = [
        LineString([geom, node_point(G, node)])
        for geom, node in zip(exits.geometry, exits["node"])
        if sources[node] < T
    ]
    return [g for g in links if g.length > 0]


def flatten_lines(geoms) -> list:
    """Split multi-part lines into single LineStrings and drop empty ones."""
    parts = [p for g in geoms if g is not None and not g.is_empty for p in getattr(g, "geoms", [g])]
    return [p for p in parts if p.length > 0]


def _extract_barriers(cfg: dict, ent: gpd.GeoDataFrame, cache: Path) -> gpd.GeoDataFrame | None:
    """Read railways, motorways and waterways from the .pbf and save them to the cache."""
    from pyrosm import OSM  # only needed when the cache does not exist

    bc = cfg["polygon"]["barriers"]
    pbf = bc.get("pbf") or cfg.get("network", {}).get("pbf")
    if not pbf or not Path(pbf).exists():
        raise SystemExit("polygon.barriers.pbf is not set or the .pbf file was not found.")
    area = ent.geometry.buffer(reach_m(cfg) + 1000).union_all()
    bbox = list(gpd.GeoSeries([area], crs=ent.crs).to_crs(4326).total_bounds)
    tags = {k: list(v) for k, v in (bc.get("tags") or {}).items() if v}
    log.info("Extracting barriers %s from %s...", tags, pbf)
    bar = OSM(pbf, bounding_box=bbox).get_data_by_custom_criteria(
        custom_filter=tags,
        filter_type="keep",
        keep_nodes=False,
        keep_ways=True,
        keep_relations=False,
        extra_attributes=["bridge", "tunnel", "layer", "covered"],
    )
    if bar is None or len(bar) == 0:
        log.warning("No barriers found")
        return None
    text_cols = ["railway", "highway", "waterway", "name", "bridge", "tunnel", "covered"]
    bar = bar.reindex(columns=["id", *text_cols, "geometry"])
    for c in ["id", *text_cols]:
        bar[c] = bar[c].map(lambda v: None if v is None or str(v) == "nan" else str(v))
    bar = gpd.GeoDataFrame(bar, geometry="geometry").set_crs(4326, allow_override=True)
    cache.parent.mkdir(parents=True, exist_ok=True)
    bar.to_file(cache, driver="GPKG")
    log.info("Barriers saved: %s (%d segments)", cache, len(bar))
    return bar


def load_barriers(cfg: dict, ent: gpd.GeoDataFrame) -> gpd.GeoDataFrame | None:
    """Lines that pedestrians can cross only at a mapped crossing: rail, motorway, river and canal.

    Bridges and tunnels (elevated rail, flyovers) are not barriers.
    """
    bc = (cfg.get("polygon") or {}).get("barriers") or {}
    if not bc.get("enabled", False):
        return None
    cache = Path(bc.get("cache", "cache/barriers.gpkg"))
    bar = gpd.read_file(cache) if cache.exists() else _extract_barriers(cfg, ent, cache)
    if bar is None:
        return None
    bar = bar.to_crs(ent.crs)
    if bc.get("exclude_bridge_tunnel", True):
        lifted = pd.Series(False, index=bar.index)
        for c in ["bridge", "tunnel", "covered"]:
            if c in bar.columns:
                lifted |= ~bar[c].fillna("no").str.lower().isin(["no", "none", ""])
        bar = bar[~lifted]
    bar = bar[bar.geometry.geom_type.isin(["LineString", "MultiLineString"])]
    log.info("Barriers used: %d segments", len(bar))
    return bar


# construction methods offered by City2Graph (Sato et al., 2026)
HULL_METHODS = ("concave_hull_alpha", "concave_hull_knn", "convex_hull", "buffer")


def edge_length_to_ratio(pts: np.ndarray, max_edge_m: float) -> float:
    """Convert a maximum edge length in metres into the ratio used by shapely.concave_hull.

    GEOS defines the ratio on the range between the shortest and the longest Delaunay edge
    (0 = most concave, 1 = convex hull).
    """
    tri = shapely.get_parts(shapely.delaunay_triangles(shapely.multipoints(pts)))
    c = shapely.get_coordinates(shapely.get_exterior_ring(tri)).reshape(len(tri), 4, 2)[:, :3]
    e = np.linalg.norm(c - np.roll(c, -1, axis=1), axis=2)
    lo, hi = e.min(), e.max()
    return float(np.clip((max_edge_m - lo) / max(hi - lo, 1e-9), 0.0, 1.0))


def hull_core(pts: np.ndarray, lines: list, pc: dict):
    """Enclose the reached points in a polygon with the method pc["hull_method"].

    concave_hull_alpha: chi-shape (Duckham et al., 2008) with shapely.concave_hull. Border edges
        longer than pc["max_edge_m"] are removed; pc["hull_ratio"] sets the GEOS ratio directly.
    concave_hull_knn: k-nearest-neighbour hull (Moreira & Santos, 2007), k = pc["knn_k"].
    convex_hull: convex hull of the points.
    buffer: reached lines buffered by pc["buffer_distance"].
    """
    m = pc.get("hull_method", "concave_hull_alpha")
    if len(pts) < 3:
        return None
    if m == "convex_hull":
        return shapely.convex_hull(shapely.multipoints(pts))
    if m == "concave_hull_alpha":
        ratio = pc.get("hull_ratio")
        if ratio is None:
            ratio = edge_length_to_ratio(pts, pc["max_edge_m"])
        return shapely.make_valid(
            shapely.concave_hull(
                shapely.multipoints(pts),
                ratio=float(ratio),
                allow_holes=bool(pc.get("allow_holes", False)),
            )
        )
    if m == "concave_hull_knn":
        try:
            from city2graph.utils.spatial import _concave_hull_knn
        except ImportError:  # City2Graph >= 1.0 needs Python 3.12; the copy gives the same hull
            from robustness.knn_hull_city2graph import _concave_hull_knn
        return shapely.make_valid(_concave_hull_knn(pts, k=pc.get("knn_k", 50)))
    if m == "buffer":
        return shapely.make_valid(
            shapely.MultiLineString(lines).buffer(pc.get("buffer_distance", 100))
        )
    raise ValueError(f"Unknown hull_method: {m} (choose from {HULL_METHODS})")


def _cut_by_barriers(core, pts: np.ndarray, barriers: gpd.GeoDataFrame, buffer_m: float):
    """Cut the hull along the barriers and drop the pieces that contain no reached point."""
    near = barriers[barriers.intersects(core)]
    if near.empty:
        return core
    cut = shapely.union_all(near.geometry.values).buffer(buffer_m)
    reached = shapely.multipoints(pts)
    keep = [
        p
        for p in shapely.get_parts(shapely.make_valid(core.difference(cut)))
        if p.geom_type == "Polygon" and p.intersects(reached)
    ]
    return shapely.union_all(keep) if keep else None


def _fill_holes(g, max_m2: float | None):
    """Fill the holes of a polygon; holes larger than max_m2 are kept if a limit is given."""
    parts = [
        shapely.Polygon(
            p.exterior, [r for r in p.interiors if max_m2 and shapely.Polygon(r).area > max_m2]
        )
        for p in shapely.get_parts(g)
        if p.geom_type == "Polygon"
    ]
    return shapely.union_all(parts) if parts else g


def reached_polygon(lines, pc: dict, barriers=None):
    """Isochrone polygon around the streets reached within T minutes.

    Only reached streets are used, so the polygon never extends towards streets beyond T.
    """
    lines = flatten_lines(lines)
    if not lines:
        return None
    streets = shapely.MultiLineString(lines)
    pts = shapely.get_coordinates(shapely.segmentize(streets, pc["point_step_m"]))
    pts = np.unique(np.round(pts, 2), axis=0)
    core = hull_core(pts, lines, pc)
    if core is not None and (core.is_empty or core.area == 0):
        core = None
    barrier_m = pc.get("barrier_buffer_m", 1.0)
    if core is not None and barriers is not None and len(barriers):
        core = _cut_by_barriers(core, pts, barriers, barrier_m)
    parts = [core] if core is not None and not core.is_empty else []
    if pc.get("line_buffer_m", 0) > 0:  # dead ends outside the hull keep a small width
        parts.append(streets.buffer(pc["line_buffer_m"]))
    if not parts:
        return None
    g = shapely.make_valid(shapely.union_all(parts))
    if pc.get("close_slits", True) and barriers is not None:
        # The cut leaves a slit where both sides of a barrier are reached. Unreached sides are
        # already gone, so closing it does not create a false crossing.
        r = 1.5 * barrier_m
        g = shapely.make_valid(g.buffer(r, join_style="mitre").buffer(-r, join_style="mitre"))
    if pc.get("fill_holes", True):
        g = _fill_holes(g, pc.get("fill_holes_max_m2"))
    return g


def nested_polygon(lines, pc: dict, barriers, previous=None):
    """reached_polygon() merged with the polygon of the previous, smaller threshold."""
    g = reached_polygon(lines, pc, barriers)
    if g is None:
        return previous
    return g if previous is None else shapely.make_valid(shapely.union_all([g, previous]))


def polygon_config(cfg: dict) -> dict:
    """Polygon settings: defaults overridden by the polygon section of the config."""
    return {
        "enabled": True,
        "hull_method": "concave_hull_alpha",
        "max_edge_m": 250,
        "hull_ratio": None,
        "point_step_m": 10,
        "line_buffer_m": 5,
        "barrier_buffer_m": 1.0,
        "fill_holes": True,
        **(cfg.get("polygon") or {}),
    }


def check_not_open(files) -> None:
    """Stop early if an output file is open in QGIS or Excel (locked on Windows)."""
    for f in files:
        if not f.exists():
            continue
        tmp = f.with_name(f.name + ".check")
        try:
            f.rename(tmp)
            tmp.rename(f)
        except OSError:
            raise SystemExit(f"{f} is open in another program. Close it and run again.") from None


def snap_exits(G, ent: gpd.GeoDataFrame, cfg: dict) -> gpd.GeoDataFrame:
    """Snap the exits to the network and report the unusual cases."""
    snap(G, ent, snap_targets(G, cfg))
    for _, r in ent[ent["snap_dist_m"] > ent["snap_island_m"] + 1].iterrows():
        log.warning(
            "Exit %s %s is next to a network island (%.0f m); snapped to the main network (%.0f m)",
            r["stop"],
            r["entrance_id"],
            r["snap_island_m"],
            r["snap_dist_m"],
        )
    ent["snap_warn"] = ent["snap_dist_m"] > cfg["entrance"]["snap_warn_m"]
    for _, r in ent[ent["snap_warn"]].iterrows():
        log.warning("Long snap: %s %s (%.0f m)", r["stop"], r["entrance_id"], r["snap_dist_m"])
    return ent


def exit_sets(exit_ids: list[str], per_entrance: bool) -> list[tuple]:
    """All exits together, and optionally every exit on its own."""
    sets = [tuple(exit_ids)]
    if per_entrance and len(exit_ids) > 1:
        sets += [(e,) for e in exit_ids]
    return sets


def isochrone_rows(G, dist: dict, exits, sources: dict, base: dict, cfg: dict, pc: dict, barriers):
    """Line and polygon rows, one per threshold, for one stop and exit set."""
    v = walking_speed(cfg)
    lines, polygons = [], []
    poly = None
    for T in sorted(cfg["walk"]["thresholds_min"]):
        segs, length_m = reached_segments(G, dist, T, v)
        streets = segs + exit_links(G, exits, sources, T)
        row = {
            **base,
            "threshold_min": T,
            "min_offset_min": round(min(sources.values()), 2),
            "street_len_km": round(length_m / 1000, 3),
            "n_intersections": n_intersections(G, dist, T),
            "n_nodes": sum(t < T for t in dist.values()),
        }
        lines.append({**row, "geometry": MultiLineString(flatten_lines(streets))})
        if pc["enabled"]:
            poly = nested_polygon(streets, pc, barriers, poly)
            area = poly.area if poly is not None else 0.0
            polygons.append(
                {
                    **row,
                    "area_m2": round(area, 0),
                    "area_ratio_circle": round(area / (np.pi * (T * v) ** 2), 3),
                    "geometry": poly,
                }
            )
    return lines, polygons


def write_outputs(layers: dict, ent: gpd.GeoDataFrame, barriers, cfg: dict) -> pd.DataFrame:
    """Write the GeoPackage layers and the summary CSV."""
    out = Path(cfg["output"]["dir"])
    out.mkdir(parents=True, exist_ok=True)
    gpkg = out / cfg["output"]["gpkg"]
    gpkg.unlink(missing_ok=True)
    frames = {
        name: gpd.GeoDataFrame(rows, geometry="geometry", crs=ent.crs)
        for name, rows in layers.items()
        if rows
    }
    lonlat = frames["node_times"].to_crs(4326).geometry
    frames["node_times"]["lon"] = lonlat.x.round(7)
    frames["node_times"]["lat"] = lonlat.y.round(7)
    frames["entrance_snapped"] = ent[
        [
            "stop",
            "entrance_id",
            "platform_id",
            "access_type",
            "path_length_m",
            "has_lift",
            "gate_inferred",
            "dist_to_platform_m",
            "snap_dist_m",
            "snap_island_m",
            "snap_warn",
            "geometry",
        ]
    ]
    if barriers is not None and len(barriers):
        frames["barriers"] = barriers
    for name, frame in frames.items():
        frame.to_file(gpkg, layer=name, driver="GPKG")
        log.info("%s: %d features", name, len(frame))
    main = frames.get("isochrone_poly", frames["isochrone_lines"])
    summary = pd.DataFrame(main.drop(columns="geometry"))
    summary.to_csv(out / cfg["output"]["summary_csv"], index=False)
    log.info("Saved to %s", gpkg)
    return summary


def run(cfg: dict, only_stops: list[str] | None = None) -> pd.DataFrame:
    ec, out = cfg["entrance"], cfg["output"]
    v, t_max = walking_speed(cfg), max(cfg["walk"]["thresholds_min"])
    check_not_open([Path(out["dir"]) / out["gpkg"], Path(out["dir"]) / out["summary_csv"]])

    ent = load_entrances(cfg)
    bad = qc_platform_distance(ent, load_platforms(cfg), ec["qc_max_entrance_platform_m"])
    ent = ent[~ent["stop"].isin(bad)]
    G = load_graph(cfg, ent)  # before subsetting, so that a downloaded network covers all stops
    if only_stops:
        ent = ent[ent["stop"].isin(only_stops)]
    if ent.empty:
        raise SystemExit("No exits passed the filters.")
    G = prepare_graph(G, cfg)
    ent = snap_exits(G, ent.copy(), cfg)
    pc = polygon_config(cfg)
    barriers = load_barriers(cfg, ent) if pc["enabled"] else None

    layers = {"isochrone_lines": [], "node_times": [], "reached_edges": [], "isochrone_poly": []}
    for stop, grp in ent.groupby("stop"):
        platforms = ",".join(sorted(grp["platform_id"].unique()))
        for mode in ec["offset_modes"]:
            for ids in exit_sets(sorted(grp["entrance_id"]), ec.get("per_entrance", False)):
                exits = grp[grp["entrance_id"].isin(ids)]
                all_exits = len(ids) == len(grp)
                # with_offset also counts the walk from the platform over the bridge or ramp
                offset_m = 0.0
                if mode == "with_offset":
                    offset_m = exits["path_length_m"] + ec["lift_extra_m"] * exits["has_lift"]
                sources = exit_sources(exits, v, offset_m, ec["add_snap_cost"])
                dist = reach_times(G, sources, cutoff=t_max)
                if all_exits:
                    if out.get("export_reached_edges", True):
                        layers["reached_edges"] += reached_edges_records(G, dist, t_max, stop, mode)
                    layers["node_times"] += [
                        {
                            "stop": stop,
                            "offset_mode": mode,
                            "node": str(n),
                            "time_min": round(t, 2),
                            "geometry": node_point(G, n),
                        }
                        for n, t in dist.items()
                        if t <= t_max
                    ]
                base = {
                    "stop": stop,
                    "platform_id": platforms,
                    "offset_mode": mode,
                    "entrance_set": "+".join(ids),
                    "n_entrance_used": len(ids),
                    "all_entrances": int(all_exits),
                    "n_entrance": len(grp),
                }
                lines, polygons = isochrone_rows(G, dist, exits, sources, base, cfg, pc, barriers)
                layers["isochrone_lines"] += lines
                layers["isochrone_poly"] += polygons
        log.info("%s done (%d exits)", stop, len(grp))
    return write_outputs(layers, ent, barriers, cfg)


def read_config(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Walking isochrones from TransJakarta stop exits.")
    ap.add_argument("--config", default="config_isochrone.yaml")
    ap.add_argument("--stops", nargs="*", help="run for these stops only")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run(read_config(args.config), args.stops)
