"""Build the walking network from an OpenStreetMap .pbf extract and save it as GraphML.

The extract covers the area that can be walked from the stop exits within the largest threshold.
isochrone.py then reads the GraphML instead of downloading the network.

Usage:
    python build_graph_pbf.py --pbf java-261111.osm.pbf
"""

import argparse
import logging
from pathlib import Path

import geopandas as gpd
import osmnx as ox
from pyrosm import OSM
from shapely.geometry import LineString

from isochrone import load_entrances, reach_m, read_config

log = logging.getLogger("build_graph_pbf")

NOT_WALKABLE = {
    "motorway",
    "motorway_link",
    "construction",
    "proposed",
    "planned",
    "abandoned",
    "razed",
    "raceway",
    "bus_guideway",
    "platform",
    "no",
    "elevator",
    "escalator",
}


def study_area(cfg: dict):
    """Union of the buffers around all exits, in WGS 84."""
    ent = load_entrances(cfg)
    buffers = ent.geometry.buffer(reach_m(cfg) + cfg["network"]["bbox_margin_m"])
    area = buffers.union_all().simplify(30)
    return gpd.GeoSeries([area], crs=ent.crs).to_crs(4326).iloc[0]


def read_network(osm: OSM, network_type: str):
    """Nodes and edges of the walking network.

    walking uses the filter of pyrosm, which drops private roads. all_custom reads all roads and
    removes only the types above, so that isochrone.py can apply network.private_policy.
    """
    if network_type == "walking":
        return osm.get_network(network_type="walking", nodes=True)
    nodes, edges = osm.get_network(network_type="all", nodes=True)
    keep = ~edges["highway"].isin(NOT_WALKABLE)
    if "area" in edges.columns:
        keep &= edges["area"].fillna("") != "yes"
    if "foot" in edges.columns:
        keep &= edges["foot"].fillna("") != "no"
    return nodes, edges[keep].copy()


def add_missing_reverse_edges(G) -> int:
    """Pedestrians may walk both ways, also on one-way streets."""
    added = 0
    for u, v, d in list(G.edges(data=True)):
        if G.has_edge(v, u):
            continue
        reverse = dict(d)
        if reverse.get("geometry") is not None:
            reverse["geometry"] = LineString(list(reverse["geometry"].coords)[::-1])
        G.add_edge(v, u, **reverse)
        added += 1
    return added


def main(cfg: dict, pbf: str) -> None:
    area = study_area(cfg)
    log.info("Reading %s...", pbf)
    osm = OSM(pbf, bounding_box=list(area.bounds))
    nodes, edges = read_network(osm, cfg["network"].get("pbf_network_type", "walking"))
    log.info("Raw network: %d nodes, %d edges", len(nodes), len(edges))
    edges["oneway"] = "no"
    options = {"graph_type": "networkx", "osmnx_compatible": True, "retain_all": True}
    try:
        G = osm.to_graph(nodes, edges, force_bidirectional=True, **options)
    except TypeError:  # older pyrosm versions do not have force_bidirectional
        G = osm.to_graph(nodes, edges, **options)
    log.info("Added %d reverse edges", add_missing_reverse_edges(G))
    G = ox.truncate.truncate_graph_polygon(G, area, truncate_by_edge=True)
    if not G.graph.get("simplified"):  # newer pyrosm versions simplify the graph in to_graph
        G = ox.simplify_graph(G)
    log.info("Final network: %d nodes, %d edges", G.number_of_nodes(), G.number_of_edges())

    out = Path(cfg["network"]["graphml_path"])
    out.parent.mkdir(parents=True, exist_ok=True)
    ox.save_graphml(G, out)
    log.info("Saved %s", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build the walking network from an .osm.pbf file.")
    ap.add_argument("--config", default="config_isochrone.yaml")
    ap.add_argument("--pbf", required=True, help="path to the .osm.pbf file")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    main(read_config(args.config), args.pbf)
