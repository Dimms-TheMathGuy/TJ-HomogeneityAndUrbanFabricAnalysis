# Final urban fabric data

Open data only (OSM road network, building footprints, Overpass POIs). No AFC/OD data is in this branch.
One row per station (34 stations); the key is the station name, with the two direction codes of a station merged.
The OD file names Denpasar "Denpasar Arah Barat"; rename it to "Denpasar" before joining.

| File | Content |
|---|---|
| `clustering/out/hac_urban_fabric_poi/clusters/cluster_labels.csv` | Cluster labels at 5 min. **`A-G_5` is the label used for the OD overlay**: 1 = Karet, Rasuna Said, Senayan Bank DKI (3); 2 = the other 31. `A_5` (z-score, Ward) is a comparison only. |
| `clustering/out/hac_urban_fabric_poi/features/features_used.csv` | The 8 clustering features (`*_5`, 5-min isochrone, equal weights) plus station design columns (`has_jpo` … `toll_separated`), which are not used in the clustering. `poi_5` = log(1 + POIs within 500 m). |
| `clustering/out/hac_urban_fabric_poi/clusters/cluster_profiles.csv` | Feature medians per cluster. |
| `clustering/out/urban_fabric_gradient/tables/pca_scores.csv` | PCA scores of the fabric (`PC1_5` is the continuous gradient used in the OD notebook). |
| `density/out/poi_overpass_5min.csv` | POI counts per category, within the 500 m buffer (`n_buffer_*`) and within the 5-min isochrone (`n_iso_*`). |
| `isochrone/out_isochrone/isochrone_summary.csv` | Isochrone area, street length and intersections per station, entrance set and threshold (5/10/15 min). |

The isochrone polygons (`isochrone/out_isochrone/isochrone.gpkg`, 88 MB) are not included because of their size.
