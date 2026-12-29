# Station-Level Demand Heterogeneity and Walkable Urban Fabric Analysis of TransJakarta BRT

Station-level demand and walkable urban fabric of 34 TransJakarta BRT stations. Trips are built from one month of AFC tap records (May 2025), described per station, and overlaid with urban fabric indicators measured inside walking isochrones.

| Part | Question | Where |
|---|---|---|
| Demand (RQ1) and overlay | how the trips of the stations differ, and how this relates to their surroundings | `notebooks/`, `src/`, `config/` |
| Urban fabric (RQ2) | what lies within walking distance of the stations, and whether they form distinct types | [`urban_fabric/`](urban_fabric) |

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
urban_fabric/   code of the urban fabric part, with its own README
paper_figures/  Figs. 1 to 5 of the paper in high resolution
outputs/        figures and aggregate result tables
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

| Folder in `urban_fabric/` | Content |
|---|---|
| `isochrone/` | Walking isochrones of 5, 10 and 15 minutes from the station exits, and their robustness checks |
| `density/` | Street, building and POI indicators inside the isochrones |
| `clustering/` | Clusters with a stability and a null-model check, and PCA |
| `figures/` | Figs. 1, 3 and 4 of the paper |

This part uses open data only (OpenStreetMap, Google Open Buildings) and the digitised stations in `data/interim/`. [`urban_fabric/README.md`](urban_fabric/README.md) gives the setup, the run order and the script behind each result.

## Data availability

The AFC and RUJT survey data were provided by TransJakarta for restricted research use and are not publicly available. The samples in `data/sample/`, the aggregate tables in `data/interim/` and `outputs/`, the station digitisation, the code and the notebooks are public. The notebooks read the full data from `data/raw/`, so they run end to end only with that data in place.
