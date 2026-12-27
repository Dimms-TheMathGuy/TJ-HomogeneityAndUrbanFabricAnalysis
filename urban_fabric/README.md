# Urban fabric (RQ2)

Draws walking isochrones from the digitized exits of the 34 stations, measures the streets, buildings and trip attractors inside them, and tests whether the stations form distinct types.

Run everything from this folder:

```
pip install -r requirements.txt
```

The input data are open but not stored here. [`data/README.md`](data/README.md) lists the files, their sources and where to put them.

## Run order

| Step | Run | Output |
|---|---|---|
| 1 | `isochrone/build_graph_pbf.py`, then `isochrone/isochrone.py` | isochrones of 5, 10 and 15 min |
| 2 | `density/cvt_admin_boundary.ipynb` | kelurahan boundaries |
| 3 | `density/cvt_road_network.ipynb`, `cvt_buildings.ipynb`, `cvt_poi_overpass.ipynb` | indicators per isochrone |
| 4 | `clustering/features_typology.ipynb` | station design features |
| 5 | `clustering/hac_urban_fabric.ipynb` | clusters without POIs |
| 6 | `clustering/hac_urban_fabric_poi.ipynb` | clusters with POIs |
| 7 | `clustering/urban_fabric_gradient.ipynb` | PCA |
| 8 | `figures/*.py` | figures |

Results are written to `out/` folders, which are not tracked. The random seed is fixed, so repeated runs give the same clusters.

## Where to find the results of the paper

| Paper | Code |
|---|---|
| Fig. 1 | `figures/fig1_study_area.py` |
| Fig. 3 | `figures/fig3_isochrone_poi.py` |
| Fig. 4 | `figures/fig4_urban_fabric.py` |
| Clusters and their stability | `clustering/hac_urban_fabric_poi.ipynb` |
| UF PC1 and PC2 | `clustering/urban_fabric_gradient.ipynb` |
| Comparison of hull methods | `isochrone/robustness/hull_methods.py` |
| Hull edge limit, 100 to 500 m | `isochrone/robustness/edge_limit.py` |
| Walking speed, 3.6 to 6.0 km/h | `isochrone/robustness/walking_speed.py` |
| Walking distances against Google Maps | `isochrone/robustness/google_maps.py` |

Not reported in the paper: `density/eda_*.ipynb` (checks of the indicators), `clustering/hac_weighting.ipynb` (sensitivity to feature weights) and `figures/map_reach.py` (map of all reached streets).

## Structure

```
common/       station names, loaders, clustering functions and plots used by the notebooks
isochrone/    isochrones, their configuration and the robustness checks
density/      street, building and POI indicators
clustering/   station design, clusters and PCA
figures/      figures of the paper
data/         list of input data and the Overpass queries
```

## Sources

- Streets, barriers and POIs: © OpenStreetMap contributors, ODbL
- Building footprints: Google Open Buildings v3, CC BY 4.0
- k-nearest-neighbour hull: City2Graph (Sato et al., 2026), BSD 3-Clause, see [`LICENSES`](LICENSES)

## Link to the overlay

`../data/external/villyan_data_final/` holds the cluster labels, features, PCA scores and POI counts read by the overlay in `../notebooks/01_rq1_daily_od_afc.ipynb`. They come from an earlier version of this code; the current version gives the same values.
