# Certain Last Mile

Real-time operations view for a quick-commerce hub, letting one dispatcher keep every order inside its promise while riders are on the road.

## Language

### People

**Dispatcher**:
The person at a hub who watches live operations and decides reassignments.
_Avoid_: Operator, admin, manager

**Rider**:
A two-wheeler delivery person assigned orders from a hub.
_Avoid_: Driver, courier, agent, delivery boy

**Customer**:
The person who placed an order and receives it at a drop.
_Avoid_: User, client

### Places

**Hub**:
The dark store where orders are packed and riders start and return.
_Avoid_: Warehouse, depot, store

**Drop**:
The customer location where an order is handed over.
_Avoid_: Destination, address, stop

### Work

**Order**:
One customer purchase to be carried from the hub to its drop.
_Avoid_: Delivery, job, parcel

**Promise**:
The delivery deadline committed to the customer when the order is placed.
_Avoid_: SLA, delivery window, deadline

**At-Risk Order**:
An order whose predicted arrival falls after its promise.
_Avoid_: Late order, delayed order

**Reassignment**:
Moving an order from one rider to another rider.
_Avoid_: Transfer, handover

**Reassignment Suggestion**:
A proposed reassignment shown to the dispatcher for acceptance.
_Avoid_: Recommendation, auto-reassign

### Simulation

**Scenario**:
A real-world disruption pattern injected into the simulated city, such as rain or a traffic jam.
_Avoid_: Chaos, event, test case

### Fleet

**Vehicle**:
The carrier a rider uses: bike, EV scooter or cargo three-wheeler.
_Avoid_: Truck, van, bike (as a generic word)

**Capacity**:
The most weight and volume a vehicle may carry at once.
_Avoid_: Limit, size

**Load**:
The total weight and volume of orders a rider currently carries.
_Avoid_: Cargo, payload

**Overload**:
A load that exceeds the rider's vehicle capacity.
_Avoid_: Overweight, overfull

**Bulk Order**:
An order heavy or large enough that only a cargo three-wheeler can carry it.
_Avoid_: Big order, heavy order

### Dispatch

**Dispatch Mode**:
Whether assignments are proposed for the dispatcher (Suggest) or applied automatically (Auto).
_Avoid_: Autopilot, manual mode

**Rescue**:
A reassignment where a nearby rider takes the carried orders of a stuck rider.
_Avoid_: Handover, swap

**Split**:
A reassignment that moves part of an overloaded rider's orders to another rider.
_Avoid_: Offload, rebalance
