# Input data of the urban fabric part

The files below are not in the repository. Put them at these paths, relative to the repository root.

| Path | Content | Source |
|---|---|---|
| `isochrone/java-261111.osm.pbf` | OpenStreetMap extract of Java | [Geofabrik](https://download.geofabrik.de/asia/indonesia/java.html), 11 Nov 2026 |
| `data/poi/P0xx_<station>.geojson` | POIs within 500 m of each station | [Overpass Turbo](https://overpass-turbo.eu), 27 Nov 2026, queries in `raw/poi_overpass/overpass_queries.txt` |
| `density/data/2e7_buildings.csv` | Building footprints, S2 tile `2e7` (15 GB) | [Google Open Buildings v3](https://sites.research.google/gr/open-buildings/) |
| `data/raw/rw_dki_p*.geojson` | RW boundaries, layer `ADMINISTRASI_AR_RW` | DKI Jakarta government (gis-dpmptsp), 2022 |

The walking network, the barriers, the building subset and the kelurahan boundaries are derived from these files on the first run.

The digitized stations (`digitized_paths_and_points_kml.geojson`, `digitized_platforms_corrected.csv`, `Halte_Typology_Digitized_Corrected.xlsx`) are in `data/interim/`. They were digitized from satellite and Street View imagery in Google Earth between 26 September and 1 October 2026.
