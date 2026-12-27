"""Extract the streets of Jakarta from the OSM extract, as background of map_reach.py."""

import geopandas as gpd
import osmium
import shapely
from style import ROOT

PBF = ROOT / "isochrone/java-261111.osm.pbf"
OUT_GPKG = ROOT / "density/data/jakarta_streets.gpkg"
WEST, SOUTH, EAST, NORTH = 106.66, -6.40, 106.99, -6.07
EXCLUDED = {
    "motorway",
    "motorway_link",
    "construction",
    "proposed",
    "abandoned",
    "busway",
    "bus_guideway",
    "raceway",
    "platform",
    "elevator",
    "corridor",
}


def main() -> None:
    to_wkb = osmium.geom.WKBFactory()
    ways = (
        osmium.FileProcessor(str(PBF), osmium.osm.NODE | osmium.osm.WAY)
        .with_locations("sparse_mem_array")
        .with_filter(osmium.filter.KeyFilter("highway"))
    )
    highway, geometry = [], []
    for way in ways:
        if not way.is_way() or way.tags["highway"] in EXCLUDED or len(way.nodes) < 2:
            continue
        start = way.nodes[0].location
        if not start.valid() or not (WEST < start.lon < EAST and SOUTH < start.lat < NORTH):
            continue
        try:
            geometry.append(shapely.from_wkb(to_wkb.create_linestring(way)))
        except osmium.InvalidLocationError:  # a node outside the extract
            continue
        highway.append(way.tags["highway"])
    streets = gpd.GeoDataFrame({"highway": highway}, geometry=geometry, crs=4326)
    streets.to_file(OUT_GPKG)
    print(f"Saved {len(streets):,} streets to {OUT_GPKG}")


if __name__ == "__main__":
    main()
