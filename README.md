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
urban_fabric/   code of the urban fabric part, with its own README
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

## Data availability

The AFC and RUJT survey data were provided by TransJakarta for restricted research use and are not publicly available. The samples in `data/sample/`, the aggregate tables in `data/interim/` and `outputs/`, the station digitisation, the code and the notebooks are public. The notebooks read the full data from `data/raw/`, so they run end to end only with that data in place.
