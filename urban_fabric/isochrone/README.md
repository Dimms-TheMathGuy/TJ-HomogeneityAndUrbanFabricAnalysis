# Walking isochrones

Run from this folder:

```
python build_graph_pbf.py --pbf java-261111.osm.pbf     # once, builds the walking network
python isochrone.py                                     # all stops, about 15 minutes
python isochrone.py --stops Karet Salemba               # selected stops
```

All parameters are in `config_isochrone.yaml`. Close the output in QGIS before running again.

## Method

1. The exits are snapped to the OpenStreetMap walking network, without busways.
2. Multi-source Dijkstra gives the walking time from the nearest exit at 4.8 km/h.
3. Streets are cut where the time limit is reached and turned into points every 10 m.
4. A χ-shape concave hull (Duckham et al., 2008) with edges of at most 250 m encloses the points.
5. The polygon is cut along railways, motorways, rivers and canals, except at bridges and tunnels, and the parts without a reached street are dropped.

## Output

`out_isochrone/isochrone.gpkg`. For analysis, use the layer `isochrone_poly` with `all_entrances = 1`; the other rows are isochrones of single exits.

| Layer | Content |
|---|---|
| `isochrone_poly` | polygons per stop, exit set and threshold |
| `isochrone_lines` | reached streets, cut at the time limit |
| `reached_edges` | whole streets reached within 15 min, with OSM tags |
| `node_times` | walking time of every network node |
| `entrance_snapped` | exits and their distance to the network |
| `barriers` | barriers used for the cut |

There are 36 stop codes for 34 stations, because Denpasar and Tanjung Duren have one code per direction.

## Robustness checks

The scripts in `robustness/` need the output of `isochrone.py` and write to `robustness/out/`.

| Script | Question |
|---|---|
| `hull_methods.py` | how do other hull methods change the polygons? |
| `edge_limit.py` | how much does the 250 m limit matter? |
| `walking_speed.py` | how much does the walking speed matter? |
| `google_maps.py` | do the walking distances agree with Google Maps? |
