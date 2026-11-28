import pytest

from clm_shared.speed import (
    RAIN_MULTIPLIER,
    free_flow_kmh,
    normalize_road_class,
    speed_kmh,
)

RESEARCH_TABLE = {
    0: (32, 27, 24, 18), 1: (32, 27, 24, 18), 2: (32, 27, 24, 18), 3: (32, 27, 24, 18),
    4: (32, 27, 24, 18), 5: (31, 26, 23, 18), 6: (28, 24, 21, 17), 7: (24, 21, 19, 15),
    8: (22, 18, 17, 15), 9: (22, 18, 17, 14), 10: (24, 20, 18, 15), 11: (25, 21, 19, 16),
    12: (25, 21, 20, 16), 13: (25, 21, 19, 16), 14: (25, 21, 20, 16), 15: (25, 21, 19, 16),
    16: (23, 20, 18, 15), 17: (20, 17, 16, 14), 18: (19, 16, 15, 14), 19: (19, 16, 15, 14),
    20: (21, 18, 17, 14), 21: (25, 21, 19, 16), 22: (29, 24, 22, 17), 23: (31, 26, 23, 18),
}  # fmt: skip
CLASSES = ("primary", "secondary", "tertiary", "residential")


@pytest.mark.parametrize("hour", range(24))
def test_speed_matches_research_table(hour):
    got = tuple(round(speed_kmh(c, hour)) for c in CLASSES)
    assert got == RESEARCH_TABLE[hour]


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("primary", "primary"),
        ("primary_link", "primary"),
        ("trunk", "primary"),
        ("trunk_link", "primary"),
        ("secondary", "secondary"),
        ("secondary_link", "secondary"),
        ("tertiary", "tertiary"),
        ("tertiary_link", "tertiary"),
        ("residential", "residential"),
        ("unclassified", "residential"),
        ("living_street", "other"),
        ("service", "other"),
        ("", "other"),
    ],
)
def test_normalize_road_class(tag, expected):
    assert normalize_road_class(tag) == expected


def test_normalize_is_idempotent_on_classes():
    for cls in (*CLASSES, "other"):
        assert normalize_road_class(cls) == cls


def test_free_flow_two_wheeler_speeds():
    assert [free_flow_kmh(c) for c in CLASSES] == [32, 27, 24, 18]


def test_other_class_is_sixty_percent_of_residential_min_eight():
    assert speed_kmh("other", 3) == pytest.approx(10.8)
    assert speed_kmh("other", 19) == pytest.approx(0.6 * speed_kmh("residential", 19))


def test_rain_multiplier():
    assert RAIN_MULTIPLIER == 0.7
    assert speed_kmh("primary", 12, rain=True) == pytest.approx(0.7 * speed_kmh("primary", 12))


def test_jam_factor_scales_speed():
    assert speed_kmh("secondary", 9, jam_factor=0.25) == pytest.approx(
        0.25 * speed_kmh("secondary", 9)
    )


def test_rain_and_jam_compose():
    base = speed_kmh("tertiary", 18)
    assert speed_kmh("tertiary", 18, rain=True, jam_factor=0.5) == pytest.approx(base * 0.35)


def test_raw_osm_tag_accepted():
    assert speed_kmh("primary_link", 3) == 32


def test_hour_wraps_24():
    assert speed_kmh("primary", 24) == speed_kmh("primary", 0)


def test_nonpositive_jam_factor_rejected():
    with pytest.raises(ValueError):
        speed_kmh("primary", 12, jam_factor=0)
