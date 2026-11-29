from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from clm_shared.derive import derive
from clm_shared.envelope import Event

DEDUPE_S = 60.0
SETTLE_S = 180.0

CAUSE_WORDS = {
    "traffic": "traffic",
    "stuck": "rider stuck",
    "overload": "overload",
    "backlog": "backlog at the hub",
    "rain": "rain",
    "not_home": "customer not home",
}


@dataclass(frozen=True)
class _Draft:
    severity: str
    code: str
    ref: str
    message: str
    refs: dict
    rider_id: str | None = None
    order_id: str | None = None


def _minutes(seconds: float) -> int:
    return max(1, round(seconds / 60))


def _num(value: float) -> str:
    return f"{value:g}"


class AlertRouter:
    def __init__(self) -> None:
        self._seen: dict[tuple[str, str], datetime] = {}
        self._risk_seen: dict[str, datetime] = {}
        self._count = 0

    def handle(self, event: Event) -> list[Event]:
        draft = self._draft(event)
        if draft is None:
            return []
        key = (draft.code, draft.ref)
        if event.type == "order.recovered":
            last_risk = self._risk_seen.get(event.order_id)
            if last_risk is not None and (event.sim_ts - last_risk).total_seconds() < SETTLE_S:
                return []
        if event.type == "order.at_risk":
            self._risk_seen[event.order_id] = event.sim_ts
        if self._recent(key, event.sim_ts, SETTLE_S if draft.code == "AT_RISK" else DEDUPE_S):
            return []
        self._seen[key] = event.sim_ts
        self._count += 1
        data = {
            "alert_id": f"A{self._count}",
            "severity": draft.severity,
            "code": draft.code,
            "message": draft.message,
            "refs": draft.refs,
        }
        return [derive(event, "alert", rider_id=draft.rider_id, order_id=draft.order_id, data=data)]

    def _recent(self, key: tuple[str, str], now: datetime, window_s: float) -> bool:
        last = self._seen.get(key)
        return last is not None and (now - last).total_seconds() < window_s

    def _draft(self, event: Event) -> _Draft | None:
        rider, order, data = event.rider_id, event.order_id, event.data
        match event.type:
            case "rider.stuck":
                since = datetime.fromisoformat(data["since_ts"])
                mins = _minutes((event.sim_ts - since).total_seconds())
                place = (
                    " at a drop"
                    if data.get("where") == "drop"
                    else ", away from the hub and any drop"
                )
                text = f"Rider {rider} has not moved for {mins} min{place}"
                return _Draft("critical", "STUCK", rider, text, {"rider_id": rider}, rider_id=rider)
            case "order.at_risk":
                return _Draft(
                    "critical",
                    "AT_RISK",
                    order,
                    self._at_risk_text(order, data),
                    {"order_id": order, "rider_id": rider},
                    rider_id=rider,
                    order_id=order,
                )
            case "rider.overloaded":
                text = f"Rider {rider} is overloaded {self._excess(data)}"
                return _Draft(
                    "critical", "OVERLOAD", rider, text, {"rider_id": rider}, rider_id=rider
                )
            case "order.attempt_failed":
                text = f"Order {order}: customer not home at the drop (rider {rider})"
                refs = {"order_id": order, "rider_id": rider}
                return _Draft("info", "NOT_HOME", order, text, refs, rider_id=rider, order_id=order)
            case "dispatch.suggestion":
                return self._suggestion(data)
            case "rider.recovered":
                text = f"Rider {rider} is moving again after {_minutes(data['stuck_for_s'])} min"
                refs = {"rider_id": rider}
                return _Draft("info", "RECOVERED", f"rider:{rider}", text, refs, rider_id=rider)
            case "order.recovered":
                text = f"Order {order} is back within its promise"
                refs = {"order_id": order, "rider_id": rider}
                return _Draft(
                    "info",
                    "RECOVERED",
                    f"order:{order}",
                    text,
                    refs,
                    rider_id=rider,
                    order_id=order,
                )
        return None

    @staticmethod
    def _at_risk_text(order: str, data: dict) -> str:
        slack = data["slack_s"]
        if slack < 0:
            text = f"Order {order} will miss its promise by {_minutes(-slack)} min"
        else:
            text = f"Order {order} is within 2 min of its promise"
        causes = data.get("causes") or []
        if causes:
            text += f", mainly {CAUSE_WORDS.get(causes[0]['cause'], causes[0]['cause'])}"
        return text

    @staticmethod
    def _excess(data: dict) -> str:
        parts = []
        if data.get("kg_over"):
            parts.append(f"{_num(data['kg_over'])} kg")
        if data.get("l_over"):
            parts.append(f"{_num(data['l_over'])} L")
        if parts:
            return "by " + " and ".join(parts)
        return ": bulk order on a vehicle that cannot carry it"

    @staticmethod
    def _suggestion(data: dict) -> _Draft:
        moves = data["moves"]
        saves = _minutes(data["saves_s"])
        verb = "rescue" if data["kind"] == "rescue" else "move"
        senders, receivers = {m["from"] for m in moves}, {m["to"] for m in moves}
        if len(moves) == 1:
            m = moves[0]
            body = f"{verb} Order {m['order_id']} from Rider {m['from']} to Rider {m['to']}"
        elif len(senders) == 1 and len(receivers) == 1:
            body = (
                f"{verb} {len(moves)} orders from Rider {senders.pop()} to Rider {receivers.pop()}"
            )
        else:
            body = f"{verb} {len(moves)} orders between riders"
        refs = {"suggestion_id": data["suggestion_id"], "order_ids": [m["order_id"] for m in moves]}
        if data["kind"] == "split" and data["saves_s"] < 60:
            text = f"Suggestion: {body}, brings the vehicle back within capacity"
        else:
            text = f"Suggestion: {body}, saves {saves} min"
        return _Draft("info", "SUGGESTION", data["suggestion_id"], text, refs)
