"""Features of the station typology: names, sources and road classes."""

import numpy as np
import pandas as pd

from common.stations import ROOT, THRESHOLDS, to_station

ROAD_CSV = ROOT / "density/out/road_network_isochrone.csv"
BUILDING_CSV = ROOT / "density/out/buildings_isochrone.csv"
POI_CSV = ROOT / "density/out/poi_overpass_5min.csv"
DESIGN_CSV = ROOT / "clustering/out/typology_features.csv"

# Candidate -> column in the density tables. The order is the priority in the screening: of two
# correlated candidates, the earlier one is kept. Loops are counted without pedestrian ways,
# because sidewalks are mapped as separate lines in some parts of Jakarta only.
URBAN_FABRIC = {
    "road_density": "road_density_km_km2",
    "bcr": "bcr",
    "meshedness": "meshedness_noped",
    "share_major": "share_group_major",
    "footprint_median": "footprint_median_m2",
    "share_large_footprint": "share_large_footprint",
    "share_pedestrian": "share_group_pedestrian",
    "cyclomatic_density": "cyclomatic_density_km2_noped",
    "building_density": "building_density_km2",
    "intersection_density": "intersection_density_km2",
    "share_minor": "share_group_minor",
    "share_service": "share_group_service",
}

# Station design. Only used to describe the clusters, never to build them.
DESIGN = [
    "has_jpo",
    "n_exits",
    "n_lanes",
    "is_median",
    "share_tangga",
    "any_lift",
    "connected_to_building",
    "toll_separated",
    "path_len_mean_m",
    "any_at_grade",
    "detour_ratio_mean",
    "path_len_min_m",
]

# OSM highway value -> road class, and road class -> group
ROAD_CLASS = {
    "trunk": "arterial",
    "primary": "arterial",
    "secondary": "collector",
    "tertiary": "local",
    "unclassified": "local",
    "residential": "residential",
    "living_street": "residential",
    "service": "service",
    "footway": "pedestrian",
    "path": "pedestrian",
    "pedestrian": "pedestrian",
    "steps": "pedestrian",
    "corridor": "pedestrian",
    "cycleway": "cycleway",
    "track": "track",
}
ROAD_GROUP = {
    "arterial": "major",
    "collector": "major",
    "cycleway": "major",  # in Jakarta mostly protected lanes along arterials
    "local": "minor",
    "residential": "minor",
    "track": "minor",
    "service": "service",
    "pedestrian": "pedestrian",
    "other": "other",
}


def road_class(highway: pd.Series) -> pd.Series:
    """Road class of OSM highway values; the first value counts if there are several."""
    first = highway.str.split(";").str[0].str.removesuffix("_link")
    return first.map(ROAD_CLASS).fillna("other")


def load_urban_fabric() -> dict[int, pd.DataFrame]:
    """All urban fabric candidates per threshold, one row per station (twin codes averaged)."""
    keys = ["stop", "threshold_min"]
    raw = pd.read_csv(ROAD_CSV).merge(
        pd.read_csv(BUILDING_CSV).drop(columns="area_km2"), on=keys, validate="1:1"
    )
    raw["station"] = to_station(raw.stop)
    columns = {v: k for k, v in URBAN_FABRIC.items()}
    table = raw.groupby(["station", "threshold_min"])[list(columns)].mean().rename(columns=columns)
    return {T: table.xs(T, level="threshold_min").sort_index() for T in THRESHOLDS}


def load_poi() -> pd.DataFrame:
    """POI feature in two versions: density inside the 5-min isochrone, and count within 500 m."""
    poi = pd.read_csv(POI_CSV).set_index("station")
    return pd.DataFrame(
        {"isochrone": np.log1p(poi.poi_iso_density_km2), "buffer": np.log1p(poi.n_buffer)}
    )


def load_design() -> pd.DataFrame:
    """Station design features, one row per station."""
    design = pd.read_csv(DESIGN_CSV)
    return design.groupby(to_station(design.stop).rename("station"))[DESIGN].mean()
