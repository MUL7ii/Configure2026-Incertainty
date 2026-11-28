# OR-Tools for reassignment suggestions

Question (issue 03): can OR-Tools produce reassignment suggestions for at-risk orders inside a streaming transform in under 1 s per solve, with 1 hub, 15 riders and 1-3 carried orders each?

## Recommendation

Use the OR-Tools routing solver (`pywrapcp.RoutingModel`) with a time dimension, soft upper bounds for lateness, pickup-and-delivery pairs for orders that can still move, and guided local search under a hard time limit of about 300 ms. Do not use CP-SAT, and do not hand-roll a greedy. Call the solver only when at least one order is predicted late, after a debounce.

Measured here (OR-Tools 9.15.6755, Python 3.13, Windows, one process, synthetic 3 km x 3 km city, 15 riders with 1-3 pinned drops each, 3/6/10 movable orders, 5 seeds each, average objective per time limit):

| Movable orders | 50 ms limit | 100 ms | 200 ms | 500 ms | 3 s |
|---|---|---|---|---|---|
| 3 | converged | same | same | same | 0.02% better |
| 6 | 64% worse cost | within 0.5% | within 0.5% | within 0.2% | best |
| 10 | about 9x worse cost | 4x worse | within 1% | within 1% | best |

So the search reaches a near-final answer in 100-200 ms at this scale, and the remaining time buys under 1%. A 300 ms limit leaves a safe margin below the 1 s target. Guided local search never stops early, so every call uses the full limit (measured wall time equals the limit plus a few ms). The end-to-end test of the sketch below (model build, solve, extraction) took 0.30 s with `ms=300`, so model build in Python is negligible next to the limit. These numbers are from my machine, not Condense; re-measure on the container.

## Why the routing solver

The problem is sequencing-dependent: an order's ETA depends on what else the rider delivers first. The routing library models this directly with a cumulative time dimension, so it returns per-stop arrival times, which is exactly what is needed both to decide who is late and to quote "saves N min". The pickup-and-delivery pattern gives a same-vehicle constraint plus a pickup-before-delivery constraint ([pickup and delivery guide](https://developers.google.com/optimization/routing/pickup_delivery)).

CP-SAT assignment (order to rider) is simpler to write but has no notion of route order. To get ETAs you would add per-rider circuit constraints and time variables, which is reimplementing the routing library by hand. Not worth it with 22 hours left.

A pure greedy (try each at-risk order on each rider, insert at the cheapest position, keep the best) is a reasonable fallback, and the routing solver's `PARALLEL_CHEAPEST_INSERTION` first solution is effectively that. The solver adds multi-order swaps and relocations that a greedy would miss, at no extra code. Keep a greedy only as a fallback if the solver returns no solution.

Official guidance supports the parameter choices. The [routing options page](https://developers.google.com/optimization/routing/routing_options) says `PARALLEL_CHEAPEST_INSERTION` is faster than `BEST_INSERTION` and that `GUIDED_LOCAL_SEARCH` is "generally the most efficient metaheuristic for vehicle routing". It also documents `time_limit` and `solution_limit` as search limits. The page does not say a limit is mandatory for guided local search, but always set one, since the search otherwise runs until the very large default.

## Modeling riders already en route

- Start nodes: each rider's vehicle starts at a node whose location is the rider's current position (latest GPS ping, snapped to the road graph). Pass these as the `starts` array of `RoutingIndexManager`.
- Open routes: riders do not return anywhere. Use one shared dummy end node and a transit cost of 0 into it, as in the sketch. Without this, the solver charges the drive back to the start and distorts the plan.
- Orders already picked up: model each as a drop-only node pinned to its current rider. In the Python wrapper, `SetAllowedVehiclesForIndex` rejected a plain list in my test (the C++ signature takes `absl::Span<const int>`, see [routing.h](https://github.com/google/or-tools/blob/v9.15/ortools/constraint_solver/routing.h)), so `routing.VehicleVar(index).SetValues([r])` was used instead. It worked and is a one-line equivalent.
- Orders that can still move (not yet picked up, waiting at the hub): model as a pickup node at the hub and a delivery node at the customer, linked with `AddPickupAndDelivery`, same vehicle and pickup before delivery. A rider far from the hub then pays the detour, which makes the answer realistic. If the product decision is that an already-picked-up order can also be handed over, treat it as movable and put the handover point in place of the hub. That is a product question; the model supports it with no structural change.
- Lateness: use `SetCumulVarSoftUpperBound(index, due - now, coefficient)`. The header documents the cost as 0 up to the bound and `coefficient * (cumul - bound)` beyond it, and says this is handy for tardiness when the dimension is time ([routing.h](https://github.com/google/or-tools/blob/v9.15/ortools/constraint_solver/routing.h)). The VRPTW guide only shows hard windows with `SetRange` ([VRPTW guide](https://developers.google.com/optimization/routing/vrptw)), so soft windows come from the header, not the guide. Hard windows make the model infeasible exactly when an order is already doomed, which is the case you care about. Use a lateness coefficient well above the per-second travel cost (100 vs 1 in the sketch) so the solver trades travel for punctuality.
- Dropoff service time: add a fixed per-stop dwell (45 s in the sketch) to the transit time of arcs that enter a stop.
- Travel times: precompute a matrix from the road graph for the 15 rider positions, the hub and the open orders, then use `RegisterTransitMatrix`. In my first attempt a Python lambda transit callback raised an `OverflowError` inside the solver; the matrix form avoided that and is also faster because no Python callback runs during search.
- Optional drops: with every order served, no disjunctions are needed. To allow "unserved" outcomes later, add a disjunction with a penalty.

## Bounding solve time

- `search_parameters.time_limit.FromMilliseconds(300)` as the hard bound.
- `first_solution_strategy = PARALLEL_CHEAPEST_INSERTION`.
- `local_search_metaheuristic = GUIDED_LOCAL_SEARCH`.
- `solution_limit` is available for early exit, but with guided local search the time limit is the practical control.
- Warm start: `ReadAssignmentFromRoutes(routes, True)` then `SolveFromAssignmentWithParameters(assignment, params)` start the search from the current plan. The header warns that reading routes runs the solver to set dimension variables and "may take considerable amount of time" with slack ([routing.h](https://github.com/google/or-tools/blob/v9.15/ortools/constraint_solver/routing.h)); with zero slack it should be cheap. I did not benchmark the warm start. Given that a cold solve converges in 100-200 ms, skip it for the hackathon.
- Failure path: if `SolveWithParameters` returns `None`, emit no suggestion and keep the current plan.

## Turning the solution into a suggestion

Compute the current plan (everything pinned to today's riders) and the optimized plan, both as `{order: (rider, eta)}`. For every order whose rider changed and whose lateness dropped by at least a threshold (120 s in the sketch), emit "move O12 from R3 to R7, saves 6 min", where the saving is the old lateness minus the new lateness. Orders late in both plans get no suggestion. The sketch below returns exactly this string; running it on a synthetic instance produced `move O32 from R3 to R6, saves 5 min`.

Check side effects before showing a suggestion: total lateness across all riders should go down, not just for the moved order, otherwise you are hurting another rider's orders. Sum lateness over both plans and require an improvement.

## How often to solve

- Trigger only when the ETA stage marks at least one order at risk (predicted arrival later than promise minus a margin). No at-risk order means no solve.
- Debounce per hub: solve at most once every 5-10 s (a single worker, last write wins). Rider positions arrive every few seconds, and suggestions that flip on every ping are unusable.
- Add hysteresis: do not re-suggest the same move unless the saving changes by more than a minute, and drop a suggestion once the order is picked up.
- One solve covers all at-risk orders at once; do not run one solve per order.
- A solve blocks its calling thread for the full limit (300 ms). At one solve per several seconds this is fine inside a Kafka consumer, but run it in a worker thread if the handler must keep acking messages quickly.

## Wheel size, Python versions, container

From the PyPI metadata for [ortools 9.15.6755](https://pypi.org/project/ortools/):

- Python 3.9 to 3.14 (CPython), `requires_python >= 3.9`; free-threaded 3.13t and 3.14t wheels exist.
- Wheel sizes: Linux x86_64 about 29.8 MB, Linux aarch64 about 27.6 MB, Windows amd64 about 23.9 MB, macOS 22-24 MB.
- Linux wheels are `manylinux_2_27`/`manylinux_2_28` (glibc 2.27 or newer); there are no musl wheels, so avoid Alpine and use a Debian-slim or Ubuntu base image.
- Install footprint in a fresh Windows venv: `ortools` 82 MB, plus `numpy` 34 MB, `pandas` 75 MB, `protobuf`, `absl-py`, `immutabledict` pulled in as dependencies. Expect roughly 200-250 MB of site-packages. I did not measure the Linux layout.
- `pip install -i https://pypi.tuna.tsinghua.edu.cn/simple ortools` worked and resolved 9.15.6755.
- The [official install page](https://developers.google.com/optimization/install/python) recommends pip and does not list versions; the numbers above come from PyPI, not that page.

## Code sketch

Tested; 52 lines.

```python
from ortools.constraint_solver import pywrapcp, routing_enums_pb2

def resolve(starts, pinned, free, hub, travel, now, due, ms=300, stop=45, late_w=100):
    R = len(starts); locs = list(starts); pin, dl, oid, pairs = {}, {}, {}, []
    for r, ds in pinned.items():
        for o, loc in ds:
            n = len(locs); locs.append(loc); pin[n] = r; dl[n] = due[o]; oid[n] = o
    for o, loc in free:
        p = len(locs); locs += [hub, loc]; pairs.append((p, p + 1)); dl[p + 1] = due[o]; oid[p + 1] = o
    END = len(locs); locs.append(None); N = len(locs)
    mgr = pywrapcp.RoutingIndexManager(N, R, list(range(R)), [END] * R)
    rt = pywrapcp.RoutingModel(mgr)
    M = [[0 if END in (i, j) else int(travel(locs[i], locs[j])) + (stop if j >= R else 0)
          for j in range(N)] for i in range(N)]
    cb = rt.RegisterTransitMatrix(M)
    rt.SetArcCostEvaluatorOfAllVehicles(cb)
    rt.AddDimension(cb, 0, 7200, False, "T"); T = rt.GetDimensionOrDie("T")
    for n, r in pin.items():
        rt.VehicleVar(mgr.NodeToIndex(n)).SetValues([r])
    for p, d in pairs:
        ip, idl = mgr.NodeToIndex(p), mgr.NodeToIndex(d)
        rt.AddPickupAndDelivery(ip, idl)
        rt.solver().Add(rt.VehicleVar(ip) == rt.VehicleVar(idl))
        rt.solver().Add(T.CumulVar(ip) <= T.CumulVar(idl))
    for n, t in dl.items():
        T.SetCumulVarSoftUpperBound(mgr.NodeToIndex(n), int(t - now), late_w)
    sp = pywrapcp.DefaultRoutingSearchParameters()
    sp.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PARALLEL_CHEAPEST_INSERTION
    sp.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    sp.time_limit.FromMilliseconds(ms)
    sol = rt.SolveWithParameters(sp)
    if not sol: return None
    eta = {}
    for r in range(R):
        i = rt.Start(r)
        while not rt.IsEnd(i):
            n = mgr.IndexToNode(i)
            if n in oid: eta[oid[n]] = (r, now + sol.Min(T.CumulVar(i)))
            i = sol.Value(rt.NextVar(i))
    return eta

def suggestions(current, new, due, min_gain=120):
    out = []
    for o, (r1, e1) in current.items():
        r2, e2 = new[o]
        g = max(0, e1 - due[o]) - max(0, e2 - due[o])
        if r2 != r1 and g >= min_gain:
            out.append(f"move {o} from R{r1} to R{r2}, saves {round(g/60)} min")
    return out
```

Usage: `current = resolve(starts, pinned_with_free_on_current_rider, [], ...)` for today's plan, `new = resolve(starts, pinned, free, ...)` for the optimized plan, then `suggestions(current, new, due)`. Times are in seconds; `now` and `due` share an epoch, and `travel(a, b)` returns seconds between location ids.

## Caveats

- Benchmarks used straight-line distances on synthetic points, not a road graph; real matrices change the numbers but not the problem size. Building the matrix from the road graph is outside this note and may dominate the 1 s budget if computed on demand, so precompute or cache it.
- Only one machine and Python 3.13 were measured.
- The soft-bound and `VehicleVar` details come from the C++ header and a working test, not the narrative guides.

## Sources

- OR-Tools Python install: https://developers.google.com/optimization/install/python
- Routing options (search parameters): https://developers.google.com/optimization/routing/routing_options
- VRP with time windows: https://developers.google.com/optimization/routing/vrptw
- Pickup and delivery: https://developers.google.com/optimization/routing/pickup_delivery
- Routing model header (soft bounds, allowed vehicles, solve from assignment): https://github.com/google/or-tools/blob/v9.15/ortools/constraint_solver/routing.h
- PyPI release metadata (versions, wheel sizes, Python support): https://pypi.org/project/ortools/
