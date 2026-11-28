# OR-Tools for reassignment suggestions

Type: research
Status: resolved
Blocked by:

## Question

Can OR-Tools solve the reassignment problem fast enough inside a streaming transform? Model: 15 riders with current positions and carried orders, a set of at-risk orders, time windows from promises, travel times from the road graph. Target under 1 s per solve. Which solver (routing with time windows vs CP-SAT assignment), warm-start options, how to bound search time, container and wheel size, Python version support.

## Answer

Yes. See [research note](../research/03-ortools-reassignment.md). OR-Tools RoutingModel with a time dimension, soft lateness (SetCumulVarSoftUpperBound), pickup-delivery pairs for movable orders, picked-up orders pinned to their rider, rider positions as start nodes and open routes. PARALLEL_CHEAPEST_INSERTION plus GUIDED_LOCAL_SEARCH with a 300 ms limit; converges in 100-200 ms at 15 riders and 10 movable orders. Re-solve only when an order turns at-risk, debounced 5-10 s. Emit a suggestion only when it saves at least 2 minutes. Wheel is manylinux (no Alpine base image); install footprint about 200-250 MB with numpy and pandas.

Open product question carried to ticket 04: can an order already picked up be handed over between riders? Default: no, only orders still at the hub move.
