"""Paths, station names and loaders shared by the notebooks and the figure scripts."""

from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SHARED_DATA = ROOT.parent / "data"  # digitized stations and routes, also used by notebooks/
INTERIM = SHARED_DATA / "interim"
ISO_GPKG = ROOT / "isochrone/out_isochrone/isochrone.gpkg"
CRS_M = 32748  # WGS 84 / UTM zone 48S
THRESHOLDS = [5, 10, 15]  # minutes

# Two stations have one stop code per direction, so there are 36 codes for 34 stations.
STATION_OF_CODE = {
    "Denpasar Barat": "Denpasar",
    "Denpasar Timur": "Denpasar",
    "Denpasar Arah Barat": "Denpasar",
    "Denpasar Arah Timur": "Denpasar",
    "Tanjung Duren Arah Barat": "Tanjung Duren",
    "Tanjung Duren Arah Timur": "Tanjung Duren",
    "kalideres": "Kalideres",
}


def to_station(codes: pd.Series) -> pd.Series:
    """Station name of every stop code."""
    return codes.astype(str).str.strip().replace(STATION_OF_CODE)


def load_isochrones(thresholds: list[int] | None = None) -> gpd.GeoDataFrame:
    """One polygon per stop code and threshold, with all exits combined."""
    iso = gpd.read_file(ISO_GPKG, layer="isochrone_poly").to_crs(CRS_M)
    iso = iso[(iso.all_entrances == 1) & (iso.offset_mode == "no_offset")]
    if thresholds is not None:
        iso = iso[iso.threshold_min.isin(thresholds)]
    iso = iso.assign(station=to_station(iso.stop))
    return iso.sort_values(["stop", "threshold_min"]).reset_index(drop=True)


def load_reached_edges(stop: str | None = None) -> gpd.GeoDataFrame:
    """Streets reached within 15 minutes, with their OSM tags."""
    where = (
        f"offset_mode = 'no_offset' AND stop = '{stop}'" if stop else "offset_mode = 'no_offset'"
    )
    return gpd.read_file(ISO_GPKG, layer="reached_edges", where=where)


def load_exits() -> gpd.GeoDataFrame:
    """Station exits used in the isochrones."""
    exits = gpd.read_file(ISO_GPKG, layer="entrance_snapped").to_crs(CRS_M)
    return exits.assign(station=to_station(exits.stop))


def load_platforms() -> gpd.GeoDataFrame:
    """Digitized platforms, without the points of the alternative Denpasar layout."""
    p = pd.read_csv(INTERIM / "digitized_platforms_corrected.csv")
    p = p[~p.platform_id.str.contains("_")]
    p = gpd.GeoDataFrame(p, geometry=gpd.points_from_xy(p.lon, p.lat), crs=4326).to_crs(CRS_M)
    return p.assign(station=to_station(p.halte_name)).reset_index(drop=True)


def load_station_points() -> gpd.GeoDataFrame:
    """One point per station: the mean of its platforms."""
    p = load_platforms().dissolve("station")
    return gpd.GeoDataFrame(geometry=p.centroid, crs=CRS_M).reset_index()


def load_kelurahan() -> gpd.GeoDataFrame:
    """Kelurahan of DKI Jakarta without the Thousand Islands."""
    return gpd.read_file(INTERIM / "kelurahan_dki.gpkg", layer="kelurahan").to_crs(CRS_M)
