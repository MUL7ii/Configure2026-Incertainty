import pytest
from support import at, ev, load_app


@pytest.fixture
def guard():
    return load_app("load-guard").LoadGuard()


def register(guard, rider="R1", vehicle="bike", cap_kg=12, cap_l=40):
    return guard.handle(
        ev("rider.registered", 0, rider, vehicle=vehicle, cap_kg=cap_kg, cap_l=cap_l)
    )


def place(guard, order, kg, litres, bulk=False):
    guard.handle(
        ev(
            "order.placed",
            1,
            order=order,
            drop={"lat": 13.04, "lon": 80.23},
            promise_ts=at(1800).isoformat(),
            weight_kg=kg,
            volume_l=litres,
            bulk=bulk,
        )
    )


def assign(guard, order, rider="R1", t=2):
    return guard.handle(ev("order.assigned", t, order=order, rider_id=rider, by="naive"))


def load_of(events, rider="R1"):
    loads = [e for e in events if e.type == "rider.load" and e.rider_id == rider]
    return loads[-1].data if loads else None


def test_registration_announces_empty_load(guard):
    out = register(guard)
    assert [e.type for e in out] == ["rider.load"]
    assert out[0].data == {"kg": 0, "l": 0, "cap_kg": 12, "cap_l": 40, "overloaded": False}


def test_assignment_adds_to_load(guard):
    register(guard)
    place(guard, "O1", 4.5, 10)
    out = assign(guard, "O1")
    assert load_of(out) == {"kg": 4.5, "l": 10, "cap_kg": 12, "cap_l": 40, "overloaded": False}
    assert [e.type for e in out] == ["rider.load"]


def test_unchanged_load_emits_nothing(guard):
    register(guard)
    place(guard, "O1", 4.5, 10)
    assign(guard, "O1")
    assert assign(guard, "O1") == []
    assert register(guard) == []


def test_over_weight_emits_overloaded_with_excess(guard):
    register(guard)
    place(guard, "O1", 8, 10)
    place(guard, "O2", 7, 12)
    assign(guard, "O1")
    out = assign(guard, "O2", t=3)
    assert [e.type for e in out] == ["rider.load", "rider.overloaded"]
    assert load_of(out)["overloaded"] is True
    over = out[1]
    assert over.rider_id == "R1"
    assert over.data == {"kg_over": 3, "l_over": 0, "orders": ["O1", "O2"]}


def test_over_volume_counts_too(guard):
    register(guard)
    place(guard, "O1", 1, 45)
    out = assign(guard, "O1")
    assert out[1].data["l_over"] == 5
    assert out[1].data["kg_over"] == 0


def test_bulk_order_on_non_cargo_vehicle_is_overload(guard):
    register(guard)
    place(guard, "O1", 5, 20, bulk=True)
    out = assign(guard, "O1")
    assert [e.type for e in out] == ["rider.load", "rider.overloaded"]
    assert out[1].data["orders"] == ["O1"]


def test_bulk_order_on_cargo_vehicle_is_fine(guard):
    register(guard, "R14", "cargo_3w", 300, 800)
    place(guard, "O1", 120, 400, bulk=True)
    out = assign(guard, "O1", "R14")
    assert [e.type for e in out] == ["rider.load"]
    assert load_of(out, "R14")["overloaded"] is False


def test_delivery_clears_overload_without_extra_alert(guard):
    register(guard)
    place(guard, "O1", 8, 10)
    place(guard, "O2", 7, 12)
    assign(guard, "O1")
    assign(guard, "O2", t=3)
    out = guard.handle(ev("order.delivered", 9, "R1", "O1"))
    assert [e.type for e in out] == ["rider.load"]
    assert load_of(out) == {"kg": 7, "l": 12, "cap_kg": 12, "cap_l": 40, "overloaded": False}


def test_failed_attempt_also_releases_load(guard):
    register(guard)
    place(guard, "O1", 8, 10)
    assign(guard, "O1")
    out = guard.handle(ev("order.attempt_failed", 9, "R1", "O1", reason="customer_not_home"))
    assert load_of(out)["kg"] == 0


def test_reassignment_moves_load_between_riders(guard):
    register(guard, "R1")
    register(guard, "R2")
    place(guard, "O1", 4, 10)
    assign(guard, "O1", "R1")
    out = assign(guard, "O1", "R2", t=5)
    assert load_of(out, "R1")["kg"] == 0
    assert load_of(out, "R2")["kg"] == 4


def test_orders_seen_before_registration_are_counted_on_registration(guard):
    place(guard, "O1", 4, 10)
    assert assign(guard, "O1") == []
    out = register(guard)
    assert load_of(out)["kg"] == 4
