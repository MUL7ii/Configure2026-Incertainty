from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from clm_shared.derive import derive
from clm_shared.envelope import IST, Event
from clm_shared.geo import haversine_m

STATIONARY_M = 25.0
STUCK_AFTER_S = 180.0
STUCK_AT_DROP_S = 360.0
ZONE_STATES = frozenset({"at_hub", "at_drop"})


@dataclass
class _Track:
    lat: float
    lon: float
    since: datetime
    stuck: bool = False


class StuckDetector:
    def __init__(self) -> None:
        self._tracks: dict[str, _Track] = {}
        self._state: dict[str, str] = {}

    def handle(self, event: Event) -> list[Event]:
        if event.type == "rider.state":
            previous = self._state.get(event.rider_id)
            self._state[event.rider_id] = event.data["state"]
            track = self._tracks.get(event.rider_id)
            if previous in ZONE_STATES and track is not None and not track.stuck:
                track.since = event.sim_ts
        elif event.type == "rider.position":
            return self._on_position(event)
        return []

    def _on_position(self, event: Event) -> list[Event]:
        rider_id = event.rider_id
        lat, lon = event.data["lat"], event.data["lon"]
        track = self._tracks.get(rider_id)
        if track is None:
            self._tracks[rider_id] = _Track(lat, lon, event.sim_ts)
            return []
        if haversine_m(lat, lon, track.lat, track.lon) >= STATIONARY_M:
            out = []
            if track.stuck:
                stuck_for = (event.sim_ts - track.since).total_seconds()
                out.append(
                    derive(
                        event,
                        "rider.recovered",
                        rider_id=rider_id,
                        data={"stuck_for_s": round(stuck_for)},
                    )
                )
            self._tracks[rider_id] = _Track(lat, lon, event.sim_ts)
            return out
        state = self._state.get(rider_id)
        if state == "at_hub":
            track.since = event.sim_ts
            return []
        limit = STUCK_AT_DROP_S if state == "at_drop" else STUCK_AFTER_S
        if not track.stuck and (event.sim_ts - track.since).total_seconds() >= limit:
            track.stuck = True
            data = {
                "since_ts": track.since.astimezone(IST).isoformat(),
                "lat": track.lat,
                "lon": track.lon,
                "where": "drop" if state == "at_drop" else "road",
            }
            return [derive(event, "rider.stuck", rider_id=rider_id, data=data)]
        return []
