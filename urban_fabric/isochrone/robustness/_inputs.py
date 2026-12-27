"""Inputs shared by the robustness checks. Needs the output of isochrone.py."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import geopandas as gpd

ISO_DIR = Path(__file__).resolve().parents[1]
os.chdir(ISO_DIR)  # the paths in the config are relative to this folder
sys.path.insert(0, str(ISO_DIR))

import isochrone as iso  # noqa: E402

RESULTS = ISO_DIR / "robustness/out"
EXAMPLES = ["Gelanggang Remaja", "Rawamangun", "Salemba"]
COLOURS = {5: "#d7301f", 10: "#fc8d59", 15: "#e6a817"}


def load_inputs(config: str, stops: list[str] | None = None) -> SimpleNamespace:
    """Config, prepared network, exits and barriers of the main run."""
    cfg = iso.read_config(config)
    gpkg = Path(cfg["output"]["dir"]) / cfg["output"]["gpkg"]
    if not gpkg.exists():
        raise SystemExit(f"{gpkg} not found. Run isochrone.py first.")
    crs = f"EPSG:{cfg['crs']['metric_epsg']}"
    exits = gpd.read_file(gpkg, layer="entrance_snapped").to_crs(crs)
    exits = exits.drop(columns=["snap_dist_m", "snap_island_m"])
    stops = stops or sorted(exits["stop"].unique())
    missing = sorted(set(stops) - set(exits["stop"]))
    if missing:
        raise SystemExit(f"Stops not found: {missing}")
    graph = iso.prepare_graph(iso.load_graph(cfg, exits), cfg)
    iso.snap(graph, exits, iso.snap_targets(graph, cfg))
    return SimpleNamespace(
        cfg=cfg,
        crs=crs,
        graph=graph,
        exits=exits,
        stops=stops,
        barriers=gpd.read_file(gpkg, layer="barriers").to_crs(crs),
        thresholds=sorted(cfg["walk"]["thresholds_min"]),
        polygon=iso.polygon_config(cfg),
        m_per_min=iso.walking_speed(cfg),
    )


def reached_streets(inp: SimpleNamespace, stop: str, m_per_min: float | None = None):
    """Yield (threshold, reached street pieces) for one stop, with all exits combined."""
    v = m_per_min or inp.m_per_min
    exits = inp.exits[inp.exits["stop"] == stop]
    sources = iso.exit_sources(exits, v, add_snap_cost=inp.cfg["entrance"]["add_snap_cost"])
    dist = iso.reach_times(inp.graph, sources, cutoff=inp.thresholds[-1])
    for T in inp.thresholds:
        segs, _ = iso.reached_segments(inp.graph, dist, T, v)
        yield T, segs + iso.exit_links(inp.graph, exits, sources, T)


def output_dir(name: str) -> Path:
    path = RESULTS / name
    path.mkdir(parents=True, exist_ok=True)
    return path
