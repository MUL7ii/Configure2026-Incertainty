# Realistic roads and speeds for T. Nagar

Type: research
Status: resolved
Blocked by:

## Question

How do we bundle real T. Nagar road routes and realistic hour-of-day speeds for the simulator with no runtime dependency on online services? Compare osmnx graph extraction vs OSRM-precomputed routes; file size; license (ODbL attribution); realistic Chennai two-wheeler speeds by hour and road class from public sources; realistic drop locations (residential clusters within 3 km of a T. Nagar dark store).

## Answer

See [research note](../research/02-osm-routes-and-speeds.md). Extract the T. Nagar drive network once with osmnx (3.5 km network radius around the hub at 13.0418, 80.2341): 3,107 nodes, 7,468 edges, bundled as slim JSON (419 KB, 92 KB gzipped). Runtime needs only networkx: Dijkstra weighted by length over speed(road class, hour), so routes react to congestion and scenarios. No OSRM. Speeds are a labelled model anchored on TomTom 2025 Chennai figures (free-flow two-wheeler: primary 32, secondary 27, tertiary 24, residential 18 km/h; evening peak about 14-19 km/h). Drops cluster around real localities (West Mambalam, Kodambakkam, Nandanam, Teynampet, Alwarpet, Ashok Nagar, Saidapet, Vadapalani and more). ODbL attribution goes in the dashboard footer and a NOTICE beside the graph file.
