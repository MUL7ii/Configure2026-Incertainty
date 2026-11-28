# 02 - Realistic roads and speeds for T. Nagar

Question: how do we bundle real T. Nagar road routes and hour-of-day two-wheeler speeds into the simulator with no runtime dependency on online services? (Ticket: `issues/02-osm-routes-and-speeds.md`.)

## Recommendation in one paragraph

Extract the drivable OSM graph once, offline, with osmnx `graph_from_point` (3.5 km network radius around the hub), strip it to the few attributes the simulator needs, and commit it as a gzipped JSON file of roughly 90 KB. At runtime, load it into a `networkx.MultiDiGraph` and run Dijkstra with a per-edge travel time computed from edge length, road class, and the simulated hour. Do not use OSRM-precomputed routes: they fix the speed at extraction time, so hour-of-day speeds cannot be applied, and they need a Docker service plus a Tamil Nadu extract to produce. Runtime needs only `networkx` (no osmnx, no scikit-learn, no network).

## 1. Extraction approach

Measured on 2026-11-28 by running the extraction for real (osmnx 2.2.0, networkx 3.7, installed via the Tsinghua mirror).

```python
import osmnx as ox
HUB = (13.0418, 80.2341)
G = ox.graph_from_point(HUB, dist=3500, dist_type="network",
                        network_type="drive", simplify=True)
```

Why these parameters (signatures from the osmnx user reference, https://osmnx.readthedocs.io/en/stable/user-reference.html):

- `dist_type="network"` keeps nodes within `dist` metres of network distance from the node nearest the centre, rather than a square bounding box. Drops are within 3 km, so 3.5 km leaves headroom for routes that detour (one-ways, flyovers).
- `network_type="drive"` is the right layer. `bike` or `all` would add footpaths two-wheelers cannot use. Two-wheelers use the same roads as cars in Chennai, so `drive` is a fair proxy. Note it excludes `living_street`-class lanes only if tagged non-drivable; it kept 420 `living_street` edges here, which is useful for last-metre residential access.
- `simplify=True` (default) merges interstitial nodes, which is what makes the graph small. `retain_all=False` (default) keeps only the largest weakly connected component, so every node can reach every other and Dijkstra never hits "no path".
- Build-time gotchas hit during the run: `graph_from_point` needs `scikit-learn` installed to snap the centre to a node on an unprojected graph (an optional dependency, build machine only). The default Overpass host `overpass-api.de` timed out from my network; setting `ox.settings.overpass_url` to a mirror worked. Do this extraction on a machine with working Overpass access, once, and commit the output.
- `save_graph_geopackage` failed on the simplified graph after I stripped the `osmid` attribute (it needs it). Irrelevant if you use JSON, but do not strip `osmid` if you want GeoPackage for debugging in QGIS.

Result for the 3.5 km network radius around T. Nagar:

| Item | Value |
| --- | --- |
| Nodes | 3,107 |
| Directed edges | 7,468 |
| Edge classes (count) | residential 4,844; tertiary 1,033; secondary 830; living_street 420; primary 219; primary_link 45; secondary_link 41; unclassified 28; tertiary_link 8 |

Note the class mix: residential and tertiary dominate. Primary is only about 3 percent of edges, so a speed table keyed only on primary/secondary/residential must map `tertiary` and the `*_link` classes onto those (see section 3).

### File size by format (measured, edges stripped to length + highway + oneway [+ geometry for GraphML])

| Format | Raw | Gzipped | Notes |
| --- | --- | --- | --- |
| Custom JSON (`nodes: {id: [lat, lon]}`, `edges: [[u, v, length_m, highway]]`) | 419 KB | 92 KB | No curve geometry. Straight node-to-node segments. Recommended. |
| GraphML (osmnx `save_graphml`, attributes stripped) | 2.1 MB | 246 KB | Keeps edge geometry. Loads with `networkx.read_graphml` but all attributes come back as strings and need casting. |
| Pickled networkx graph, gzipped | n/a | 337 KB | Python-version sensitive; avoid for a container image you do not fully control. |

Un-stripped osmnx output carries extra tags (`name`, `osmid`, `lanes`, `maxspeed`, `bridge`, and so on) and is several times bigger. All of these are comfortably small for a container image; size is not a constraint at this radius.

### Runtime routing

- Load the JSON into `networkx.MultiDiGraph` (or a plain `DiGraph` keeping the shortest of any parallel edges) at start-up. 3,107 nodes is trivial: Dijkstra over a graph this size is in the low-millisecond range per query on a laptop, so 15 riders re-routing every simulation tick is fine. I did not benchmark this; verify with a quick timing in the build.
- Compute edge weight as `length_m / speed(road_class, hour)`. A custom weight function passed to `nx.shortest_path(G, u, v, weight=fn)` lets the weight depend on the current simulated hour, which is the whole point of not precomputing routes.
- Snap hub and drop points to the nearest node with a brute-force haversine/equirectangular scan over 3,107 nodes (done once per drop). This avoids needing osmnx or scikit-learn at runtime.
- Position along a route for the map animation: interpolate between node lat/lons. Straight segments between simplified nodes will cut corners on curved roads; if that looks wrong in the demo, keep the GraphML geometry or store a coarse polyline per edge.

### OSRM-precomputed routes versus networkx on a bundled graph

OSRM would give slightly better road-network fidelity (turn restrictions, turn penalties) and fast route queries, but for this build it is the worse choice:

- It is a separate server (or a Docker build step with `osrm-extract`/`osrm-contract` on a regional PBF), which has to be run offline anyway, then results frozen.
- Its speed profile is baked in at extraction. Hour-of-day speeds would require either one routing graph per hour (24 builds) or post-scaling durations, and the route choice itself would not react to congestion.
- Precomputing hub-to-drop routes only works if drop locations are a fixed finite set. That is possible with 5-8 clusters, but rider-to-next-drop legs make the pair count grow quickly.
- A single JSON plus `networkx` is one file, one dependency, and fully inspectable.

(This comparison is my reasoning, not a sourced claim. OSRM was not benchmarked.)

## 2. Licence and attribution (ODbL)

OSM data is under the Open Database Licence. The OSM Foundation's Attribution Guidelines (https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) say:

- Attribution must be to "OpenStreetMap", and must make clear the data is available under the Open Database Licence. Linking "OpenStreetMap" to `openstreetmap.org/copyright` is one accepted way. "© OpenStreetMap contributors" is an accepted traditional form.
- For databases (as opposed to rendered maps), include the credit to OpenStreetMap and either the ODbL text or a link to it, placed where users are likely to look, such as a readme or within the data or its metadata.
- Routing outputs (instructions) need no attached attribution as long as they do not form a Derivative Database.

Suggested text, to use in the dashboard footer and in a `NOTICE`/README next to the bundled file:

> Road network data © OpenStreetMap contributors, available under the Open Database License: https://www.openstreetmap.org/copyright

Practical consequence: the bundled graph file is an extract of OSM and is therefore a Derivative Database under ODbL. It should be shipped with the line above, and if you publish the repo, the graph file should be offered under ODbL (share-alike). Your simulator code is a separate work and is not affected by that. This is my reading of the guidelines, not legal advice; the full licence is at https://opendatacommons.org/licenses/odbl/1-0/.

If the dashboard shows a basemap, the tile provider has its own attribution rules; a basemap loaded at runtime from an online tile server would also violate the "no online map APIs at runtime" constraint, so prefer drawing the bundled road lines on a plain canvas.

## 3. Two-wheeler speeds by hour and road class

### What the public sources actually say

- TomTom Traffic Index 2025, Chennai (https://www.tomtom.com/traffic-index/chennai-traffic and https://www.tomtom.com/traffic-index/city/chennai/): annual average congestion level 58.6 percent, about 31 min 15 s per 10 km. Morning rush hour: 33 min 54 s per 10 km, congestion 69.4 percent, 17.7 km/h. Evening rush hour: 41 min 6 s per 10 km, congestion 100.9 percent, 14.6 km/h. These are for cars, citywide, across all road types. I reached these figures through a search summary of the TomTom pages; the page itself would not render for my fetch tool, so re-check the numbers on the page before quoting them on a slide. TomTom's own definition of "congestion level" is extra travel time relative to free flow, which is how I back out free-flow speed (below).
- Down To Earth, 26 May 2025 (https://www.downtoearth.org.in/air/how-india-moves-more-personal-vehicles-shortage-of-buses-add-to-chennais-traffic-woes-air-pollution): average vehicle speed within Chennai city about 17 km/h, versus 25.8 km/h for the earlier, smaller CMA area. Two-wheelers were 79 percent of registered vehicles in Chennai district and 29.6 percent of trips in the 2018 Comprehensive Mobility Plan (as cited by the article). The article does not say the 17 km/h is a peak figure.
- CAG (Citizen consumer and Civic Action Group) speeding assessment, published 14 June 2022 (https://cag.org.in/database/assessment-speeding-concerns-and-their-management-chennai-tamil-nadu): two-wheelers and cars reach up to 75 km/h on major arterial stretches. Press coverage of the same survey (https://www.dtnext.in/amp/story/news/chennai/overspeeding-rampant-in-chennai-roads-finds-study) reports 85th-percentile two-wheeler speed of about 53 km/h on Anna Salai near Nandanam and Teynampet (September 2021, posted limit 40). These are free-flow mid-block spot speeds, not average trip speeds, and they show two-wheelers can hold well above the congested averages when roads are clear. I could not open the full CAG PDF, so the survey times of day are unverified.
- Not found: I found no public source that gives Chennai speeds by hour of day, by road class, or specifically for two-wheelers. The 2019 Chennai Comprehensive Mobility Plan (https://data.opencity.in/dataset/13ea2c09-5974-4a12-a08b-813d5f81c667/resource/b9c062d5-bebd-4f25-81dc-df68a2070230/download/chennai-cmp-2019.pdf) probably has journey-speed surveys but I did not read its survey chapters. If you have time, search that PDF for "journey speed".

So the table below is a model calibrated to the TomTom anchors, not a measured dataset. Say so on the slide.

### How the table was derived

1. Free-flow speed from TomTom: congestion level c means travel time is (1 + c) times free flow. AM rush 17.7 km/h at +69.4 percent gives about 30 km/h free-flow; PM rush 14.6 km/h at +100.9 percent gives about 29 km/h. So the implied citywide free-flow car speed is roughly 29-30 km/h, which matches a city of signals and mixed traffic.
2. A rush-hour speed multiplier relative to free flow of 1 / (1 + c): about 0.59 at AM peak and 0.50 at PM peak, and about 0.63 for the annual figure.
3. An hourly multiplier profile `f(h)` shaped around those two peaks (AM peak 08:00-10:00, PM peak 17:00-20:00, shoulders, midday plateau about 0.73, free flow from 22:00 to 05:00). The shape between the anchors is my assumption. TomTom publishes an hourly chart in the web app that could replace it.
4. Free-flow two-wheeler speeds by class (assumptions informed by the 29-30 km/h citywide figure and the CAG spot speeds): primary 32, secondary 27, tertiary 24, residential 18 km/h. Residential is lower because of narrow lanes, parked vehicles and speed breakers. These are effective moving speeds including typical junction friction, not instantaneous speeds.
5. Congestion sensitivity by class: primary and secondary feel the full congestion loss, tertiary 90 percent, residential 60 percent (narrow lanes are slow all day but not signal-queue bound). Two-wheelers filter through traffic, so the congestion loss is scaled by 0.8 relative to cars.
6. Speed = free_flow x (1 - (1 - f(h)) x sensitivity x 0.8), rounded.

Check: at 19:00, primary comes out at 19 km/h versus TomTom's 14.6 km/h for all-roads cars. That is a two-wheeler advantage of about 30 percent on arterials, plausible but not sourced. Dial the 0.8 toward 1.0 to be more conservative.

### Speed table (km/h), by hour (24h clock)

Map OSM classes as follows: `primary`, `primary_link` -> primary; `secondary`, `secondary_link` -> secondary; `tertiary`, `tertiary_link`, `unclassified` -> tertiary; `residential`, `living_street` -> residential (use 60 percent of the residential value, minimum 8 km/h, for `living_street`).

| Hour | Primary | Secondary | Tertiary | Residential |
| --- | --- | --- | --- | --- |
| 00 | 32 | 27 | 24 | 18 |
| 01 | 32 | 27 | 24 | 18 |
| 02 | 32 | 27 | 24 | 18 |
| 03 | 32 | 27 | 24 | 18 |
| 04 | 32 | 27 | 24 | 18 |
| 05 | 31 | 26 | 23 | 18 |
| 06 | 28 | 24 | 21 | 17 |
| 07 | 24 | 21 | 19 | 15 |
| 08 | 22 | 18 | 17 | 15 |
| 09 | 22 | 18 | 17 | 14 |
| 10 | 24 | 20 | 18 | 15 |
| 11 | 25 | 21 | 19 | 16 |
| 12 | 25 | 21 | 20 | 16 |
| 13 | 25 | 21 | 19 | 16 |
| 14 | 25 | 21 | 20 | 16 |
| 15 | 25 | 21 | 19 | 16 |
| 16 | 23 | 20 | 18 | 15 |
| 17 | 20 | 17 | 16 | 14 |
| 18 | 19 | 16 | 15 | 14 |
| 19 | 19 | 16 | 15 | 14 |
| 20 | 21 | 18 | 17 | 14 |
| 21 | 25 | 21 | 19 | 16 |
| 22 | 29 | 24 | 22 | 17 |
| 23 | 31 | 26 | 23 | 18 |

The underlying hourly congestion multiplier `f(h)` is: 0-4: 1.00, 5: 0.97, 6: 0.85, 7: 0.70, 8: 0.60, 9: 0.59, 10: 0.67, 11: 0.73, 12: 0.74, 13: 0.73, 14: 0.74, 15: 0.72, 16: 0.66, 17: 0.55, 18: 0.50, 19: 0.50, 20: 0.58, 21: 0.72, 22: 0.88, 23: 0.95. Store the free-flow speeds, `f(h)` and sensitivities as data rather than the 96-cell table, so you can tune them live.

Delivery time also includes non-driving time (handover, parking, stairs, signal waits). Model those as a separate dwell time per drop (for example 2-5 minutes, random), not by lowering the speeds further. That dwell figure is not sourced.

## 4. Hub location

T. Nagar (Thiyagaraya Nagar). OSM carries the suburb node at 13.0386, 80.2336. For the hub, use a point on the commercial core near Pondy Bazaar / Panagal Park:

- Hub: lat 13.0418, lon 80.2341 (the point used in the extraction above; snap to the nearest graph node).

This coordinate is from my own knowledge of the area, not a store address. Treat it as a plausible dark-store location, not a real one.

## 5. Residential localities within 3 km for drop clusters

Coordinates are the OSM `place=suburb` / `place=neighbourhood` nodes returned by an Overpass query for place nodes within 3,000 m of the hub (queried 2026-11-28). Distances are straight-line from the hub, computed with an equirectangular approximation, so network distance will be a bit longer. All of these are real, named places in OSM.

| Locality | OSM place type | Lat | Lon | Straight-line from hub |
| --- | --- | --- | --- | --- |
| West Mambalam | suburb | 13.0409 | 80.2200 | 1.5 km |
| Kodambakkam | suburb | 13.0492 | 80.2243 | 1.3 km |
| Nandanam | suburb | 13.0286 | 80.2403 | 1.6 km |
| Teynampet | suburb | 13.0443 | 80.2498 | 1.7 km |
| Alwarpet | suburb | 13.0339 | 80.2545 | 2.4 km |
| Ashok Nagar | suburb | 13.0359 | 80.2146 | 2.2 km |
| Saidapet | suburb | 13.0208 | 80.2240 | 2.6 km |
| Vadapalani | suburb | 13.0526 | 80.2127 | 2.6 km |

Also usable if you want more clusters: CIT Nagar (13.0294, 80.2343, 1.4 km), Mahalinga Puram (13.0568, 80.2364, 1.7 km), Nungambakkam (13.0621, 80.2405, 2.4 km), Kotturpuram (13.0194, 80.2436, 2.7 km), Gopalapuram (13.0497, 80.2582, 2.8 km).

Clustering suggestion: pick a cluster by weight (nearer, denser residential areas such as West Mambalam, Kodambakkam, Teynampet and Nandanam get more orders), then jitter the point by up to about 300 m and snap it to the nearest residential-class node in the graph so drops land on real streets. Weights are an assumption; no public source gives order density for these areas.

## 6. Suggested file layout (for the build)

- `data/tnagar_graph.json.gz` (about 92 KB) plus `data/NOTICE` carrying the ODbL attribution line.
- `data/speed_model.json` with free-flow speeds, `f(h)`, sensitivities, and the 0.8 two-wheeler factor.
- `tools/extract_graph.py` (build-time only; not in the container image) using osmnx with the settings above and a mirror Overpass URL if the default host is unreachable.

## Sources

- osmnx user reference: https://osmnx.readthedocs.io/en/stable/user-reference.html
- OSM Foundation, Attribution Guidelines: https://osmfoundation.org/wiki/Licence/Attribution_Guidelines
- ODbL 1.0 text: https://opendatacommons.org/licenses/odbl/1-0/
- OSM data via Overpass API (graph extraction and place-node query, run 2026-11-28)
- TomTom Traffic Index, Chennai: https://www.tomtom.com/traffic-index/chennai-traffic and https://www.tomtom.com/traffic-index/city/chennai/
- Down To Earth, "How India moves" (26 May 2025): https://www.downtoearth.org.in/air/how-india-moves-more-personal-vehicles-shortage-of-buses-add-to-chennais-traffic-woes-air-pollution
- CAG, speeding assessment in Chennai (14 June 2022): https://cag.org.in/database/assessment-speeding-concerns-and-their-management-chennai-tamil-nadu
- DT Next coverage of the CAG survey: https://www.dtnext.in/amp/story/news/chennai/overspeeding-rampant-in-chennai-roads-finds-study
- Chennai Comprehensive Mobility Plan 2019 (not read in full): https://data.opencity.in/dataset/13ea2c09-5974-4a12-a08b-813d5f81c667/resource/b9c062d5-bebd-4f25-81dc-df68a2070230/download/chennai-cmp-2019.pdf
