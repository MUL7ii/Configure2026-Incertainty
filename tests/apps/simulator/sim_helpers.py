from datetime import datetime

from clm_shared.envelope import IST, Event, make_event

START = datetime(2026, 11, 29, 11, 30, tzinfo=IST)


class FakeSink:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def publish(self, topic: str, event: Event) -> None:
        self.events.append(event)


def command(type_: str, ts: datetime = START, **data) -> Event:
    return make_event(type_, ts, data=data)
