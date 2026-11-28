from __future__ import annotations

import asyncio
import logging
import os
import queue
import threading
from collections.abc import Callable, Iterator, Mapping
from typing import Any, Protocol

from .envelope import Event

log = logging.getLogger("clm.bus")

LOGICAL_TOPICS = (
    "field.events",
    "dispatch.commands",
    "geo",
    "stuck",
    "load",
    "eta",
    "plan",
    "ops.events",
)


class Bus(Protocol):
    def publish(self, topic: str, event: Event) -> None: ...

    def flush(self) -> None: ...

    def consume(self, topics: list[str], group: str) -> Iterator[Event]: ...

    def close(self) -> None: ...


def topic(name: str, env: Mapping[str, str] = os.environ) -> str:
    return env.get("TOPIC_PREFIX", "") + name


def encode(event: Event) -> bytes:
    return event.to_json().encode("utf-8")


def decode(raw: bytes | str | None) -> Event | None:
    try:
        if raw is None:
            raise ValueError("empty message")
        return Event.from_json(raw)
    except (ValueError, KeyError, TypeError) as exc:
        log.warning("skipping undecodable message: %s", exc)
        return None


class MemoryBus:
    def __init__(self) -> None:
        self._log: list[tuple[str, Event]] = []
        self._offsets: dict[str, int] = {}
        self._closed = False

    def publish(self, topic: str, event: Event) -> None:
        self._log.append((topic, event))

    def flush(self) -> None:
        return None

    def consume(self, topics: list[str], group: str) -> Iterator[Event]:
        wanted = set(topics)
        while not self._closed:
            pos = self._offsets.get(group, 0)
            if pos >= len(self._log):
                return
            self._offsets[group] = pos + 1
            name, event = self._log[pos]
            if name in wanted:
                yield event

    def close(self) -> None:
        self._closed = True

    def published(self, topic: str) -> list[Event]:
        return [e for name, e in self._log if name == topic]


def kafka_config(env: Mapping[str, str]) -> dict[str, Any]:
    bootstrap = env.get("KAFKA_BOOTSTRAP")
    if not bootstrap:
        raise ValueError("KAFKA_BOOTSTRAP is not set")
    cfg: dict[str, Any] = {
        "bootstrap.servers": bootstrap,
        "reconnect.backoff.ms": 100,
        "reconnect.backoff.max.ms": 5000,
    }
    optional = {
        "security.protocol": "KAFKA_SECURITY_PROTOCOL",
        "sasl.mechanism": "KAFKA_SASL_MECHANISM",
        "sasl.username": "KAFKA_USERNAME",
        "sasl.password": "KAFKA_PASSWORD",
    }
    for key, var in optional.items():
        if env.get(var):
            cfg[key] = env[var]
    return cfg


class KafkaBus:
    POLL_S = 0.5

    def __init__(
        self,
        env: Mapping[str, str],
        producer_factory: Callable[[dict[str, Any]], Any] | None = None,
        consumer_factory: Callable[[dict[str, Any]], Any] | None = None,
    ) -> None:
        self._base = kafka_config(env)
        self._prefix = env.get("TOPIC_PREFIX", "")
        self._producer_factory = producer_factory
        self._consumer_factory = consumer_factory
        self._producer: Any = None
        self._closed = threading.Event()
        self._consuming = 0

    def _new_producer(self) -> Any:
        factory = self._producer_factory
        if factory is None:
            from confluent_kafka import Producer

            factory = Producer
        return factory(
            {
                **self._base,
                "linger.ms": 20,
                "enable.idempotence": True,
                "acks": "all",
                "retries": 2_147_483_647,
                "delivery.timeout.ms": 120_000,
            }
        )

    def publish(self, topic: str, event: Event) -> None:
        if self._producer is None:
            self._producer = self._new_producer()
        while True:
            try:
                self._producer.produce(topic, key=event.key(), value=encode(event))
                break
            except BufferError:
                self._producer.poll(0.2)
        self._producer.poll(0)

    def flush(self) -> None:
        if self._producer is not None:
            self._producer.flush(10)

    def consume(self, topics: list[str], group: str) -> Iterator[Event]:
        factory = self._consumer_factory
        if factory is None:
            from confluent_kafka import Consumer

            factory = Consumer
        consumer = factory(
            {
                **self._base,
                "group.id": self._group(group),
                "auto.offset.reset": "latest",
                "enable.auto.commit": True,
            }
        )
        consumer.subscribe(topics)
        self._consuming += 1
        try:
            while not self._closed.is_set():
                msg = consumer.poll(self.POLL_S)
                if msg is None:
                    continue
                if msg.error():
                    log.warning("kafka error: %s", msg.error())
                    continue
                event = decode(msg.value())
                if event is not None:
                    yield event
        finally:
            self._consuming -= 1
            consumer.close()

    def _group(self, group: str) -> str:
        return group if group.startswith(self._prefix) else self._prefix + group

    def close(self) -> None:
        self._closed.set()
        if self._consuming == 0:
            self.flush()


def nats_subject(topic: str) -> str:
    return topic


class NatsBus:
    """JetStream adapter. nats-py is async, so a private loop thread bridges the sync API."""

    def __init__(self, url: str, env: Mapping[str, str] | None = None) -> None:
        env = env or {}
        self._url = url
        self._stream = env.get("NATS_STREAM", "CLM")
        self._subjects = env.get("NATS_SUBJECTS", f"{env.get('TOPIC_PREFIX', '')}>")
        self._loop: asyncio.AbstractEventLoop | None = None
        self._nc: Any = None
        self._js: Any = None
        self._pending: list[Any] = []
        self._closed = threading.Event()

    def _ensure(self) -> None:
        if self._loop is not None:
            return
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True, name="nats-loop").start()
        self._run(self._connect())

    async def _connect(self) -> None:
        import nats

        self._nc = await nats.connect(self._url, max_reconnect_attempts=-1)
        self._js = self._nc.jetstream()
        try:
            await self._js.add_stream(name=self._stream, subjects=[self._subjects])
        except Exception as exc:  # stream may already exist with other settings
            log.info("nats stream setup: %s", exc)

    def _run(self, coro: Any) -> Any:
        assert self._loop is not None
        return asyncio.run_coroutine_threadsafe(coro, self._loop).result(30)

    def publish(self, topic: str, event: Event) -> None:
        self._ensure()
        assert self._loop is not None
        future = asyncio.run_coroutine_threadsafe(
            self._js.publish(nats_subject(topic), encode(event)), self._loop
        )
        self._pending.append(future)

    def flush(self) -> None:
        pending, self._pending = self._pending, []
        for future in pending:
            future.result(30)

    def consume(self, topics: list[str], group: str) -> Iterator[Event]:
        self._ensure()
        inbox: queue.Queue[bytes] = queue.Queue()

        async def subscribe() -> None:
            from nats.js.api import DeliverPolicy

            for name in topics:

                async def on_msg(msg: Any) -> None:
                    inbox.put(msg.data)
                    await msg.ack()

                await self._js.subscribe(
                    nats_subject(name),
                    queue=group,
                    cb=on_msg,
                    deliver_policy=DeliverPolicy.NEW,
                    manual_ack=True,
                )

        self._run(subscribe())
        while not self._closed.is_set():
            try:
                raw = inbox.get(timeout=0.5)
            except queue.Empty:
                continue
            event = decode(raw)
            if event is not None:
                yield event

    def close(self) -> None:
        self._closed.set()
        if self._loop is None:
            return
        try:
            self.flush()
            if self._nc is not None:
                self._run(self._nc.drain())
        finally:
            self._loop.call_soon_threadsafe(self._loop.stop)
            self._loop = None


def make_bus(env: Mapping[str, str] = os.environ) -> Bus:
    kind = env.get("BUS", "kafka").lower()
    if kind == "memory":
        return MemoryBus()
    if kind == "kafka":
        return KafkaBus(env)
    if kind == "nats":
        url = env.get("NATS_URL")
        if not url:
            raise ValueError("NATS_URL is not set")
        return NatsBus(url, env)
    raise ValueError(f"unknown BUS: {kind!r}")
