# TJTopoEntropy

Station-level demand and walkable urban fabric of 34 TransJakarta BRT stations. Trips are built from one month of AFC tap records (May 2025), described per station, and overlaid with urban fabric indicators measured inside walking isochrones.

## Repository layout

```
config/         analysis parameters (rq1.toml); the notebooks read them from here
src/            helper modules and scripts used by the notebooks
data/
  raw/          original data, not in the repo (AFC and RUJT are confidential),
                except the station digitisation KML files made by the authors
  external/     third-party inputs built from open data (urban fabric outputs)
  interim/      derived tables: station mapping, daily OD counts, digitised stations
  processed/    cleaned spatial layers (TransJakarta routes, WGS84)
  sample/       anonymised samples of the AFC and RUJT data (see data/sample/README.md)
notebooks/      analysis notebooks (see below)
outputs/        figures and aggregate result tables
common/         station names, loaders, clustering functions and plots of the urban fabric part
isochrone/      walking isochrones and their robustness checks
density/        street, building and POI indicators inside the isochrones
clustering/     station design, clusters and PCA of the urban fabric
figures/        scripts for Figs. 1, 3 and 4
LICENSES/       licences of third-party code
```

## Notebooks

| Notebook | Content |
|---|---|
| `00_data_validation.ipynb` | Checks of each input file, station digitisation corrections, survey-to-AFC station mapping |
| `01_lokasi_ground_truth_eda.ipynb` | Matching the free-text survey stop names to the official stop list |
| `01_rq1_daily_od_afc.ipynb` | AFC trip pairing, daily OD layers, variability, TOPSIS ranking, clustering, symmetry, overlay with urban fabric |
| `02_rq1_explorations.ipynb` | Side explorations for the RQ1 notebook |
| `TryEDA.ipynb` | First look at the TransJakarta route and stop GeoJSON files |

## Scripts in `src/`

| Script | Purpose |
|---|---|
| `stopmap_utils.py` | Helpers for `00_data_validation` (xlsx reader, UTM, distances, tables) |
| `build_name_mapping.py` | Fuzzy matching of free-text stop names to the official stop list |
| `make_samples.py` | Builds the anonymised samples in `data/sample/` |
| `plot_rq2_urban_fabric.py` | Urban fabric figure in `outputs/` |
| `explore_halte_types.py`, `find_halte_codes.py` | Read-only checks of the official stop GeoJSON and workbooks |

## Urban fabric

Install the packages with `pip install -r requirements.txt`. The input data are open but not stored here; `data/README.md` lists the sources and paths. Results are written to `out/` folders, which are not tracked. The random seed is fixed.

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

`data/external/villyan_data_final/` is a copy of the cluster labels, features, PCA scores and POI counts from an earlier version of this code. The current version gives the same values. The overlay in `01_rq1_daily_od_afc.ipynb` reads this copy.

Sources: © OpenStreetMap contributors (ODbL) for streets, barriers and POIs; Google Open Buildings v3 (CC BY 4.0) for building footprints. The k-nearest-neighbour hull is copied from City2Graph (Sato et al., 2026; BSD 3-Clause, see `LICENSES/`).

## Data availability

The AFC and RUJT survey data were provided by TransJakarta for restricted research use and are not publicly available. The samples in `data/sample/`, the aggregate tables in `data/interim/` and `outputs/`, the station digitisation, the code and the notebooks are public. The notebooks read the full data from `data/raw/`, so they run end to end only with that data in place.
