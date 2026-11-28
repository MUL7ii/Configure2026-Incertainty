import json
import logging

import pytest
from support import ev

from clm_shared.bus import (
    KafkaBus,
    MemoryBus,
    NatsBus,
    decode,
    encode,
    kafka_config,
    make_bus,
    topic,
)


def test_topic_applies_prefix():
    assert topic("field.events", {"TOPIC_PREFIX": "incertainty_"}) == "incertainty_field.events"
    assert topic("geo", {}) == "geo"


def test_memory_bus_delivers_in_publish_order_across_topics():
    bus = MemoryBus()
    a, b, c = (
        ev("rider.position", 0, "R1"),
        ev("order.placed", 1, order="O1"),
        ev("rider.position", 2, "R2"),
    )
    bus.publish("t1", a)
    bus.publish("t2", b)
    bus.publish("t3", c)
    assert list(bus.consume(["t1", "t2"], "g")) == [a, b]


def test_memory_bus_groups_have_independent_offsets():
    bus = MemoryBus()
    e = ev("rider.position", 0, "R1")
    bus.publish("t", e)
    assert list(bus.consume(["t"], "g1")) == [e]
    assert list(bus.consume(["t"], "g1")) == []
    assert list(bus.consume(["t"], "g2")) == [e]


def test_memory_bus_picks_up_events_published_later():
    bus = MemoryBus()
    first, second = ev("rider.position", 0, "R1"), ev("rider.position", 1, "R1")
    bus.publish("t", first)
    assert list(bus.consume(["t"], "g")) == [first]
    bus.publish("t", second)
    assert list(bus.consume(["t"], "g")) == [second]


def test_memory_bus_close_stops_consumption():
    bus = MemoryBus()
    bus.publish("t", ev("rider.position", 0, "R1"))
    bus.close()
    assert list(bus.consume(["t"], "g")) == []


def test_decode_round_trips_encode():
    e = ev("order.placed", 5, order="O9", drop={"lat": 13.0, "lon": 80.2})
    assert decode(encode(e)) == e


def test_decode_skips_garbage_with_log(caplog):
    with caplog.at_level(logging.WARNING):
        assert decode(b"not json") is None
        assert decode(json.dumps({"type": "nope"}).encode()) is None
        assert decode(None) is None
    assert "undecodable" in caplog.text


class FakeProducer:
    def __init__(self, config):
        self.config = config
        self.sent = []
        self.flushed = 0
        self.fail_first = 0

    def produce(self, topic, key=None, value=None, **kw):
        if self.fail_first:
            self.fail_first -= 1
            raise BufferError("queue full")
        self.sent.append((topic, key, value))

    def poll(self, timeout=0):
        return 0

    def flush(self, timeout=None):
        self.flushed += 1
        return 0


class FakeMessage:
    def __init__(self, value, error=None):
        self._value, self._error = value, error

    def value(self):
        return self._value

    def error(self):
        return self._error


class FakeConsumer:
    def __init__(self, config, bus, messages):
        self.config, self.bus, self.messages = config, bus, list(messages)
        self.subscribed = None
        self.closed = False

    def subscribe(self, topics):
        self.subscribed = topics

    def poll(self, timeout=None):
        if self.messages:
            return self.messages.pop(0)
        self.bus.close()
        return None

    def close(self):
        self.closed = True


ENV = {
    "KAFKA_BOOTSTRAP": "broker:9092",
    "KAFKA_USERNAME": "u",
    "KAFKA_PASSWORD": "p",
    "KAFKA_SECURITY_PROTOCOL": "SASL_PLAINTEXT",
    "KAFKA_SASL_MECHANISM": "SCRAM-SHA-512",
}


def test_kafka_config_carries_sasl_settings():
    cfg = kafka_config(ENV)
    assert cfg["bootstrap.servers"] == "broker:9092"
    assert cfg["security.protocol"] == "SASL_PLAINTEXT"
    assert cfg["sasl.mechanism"] == "SCRAM-SHA-512"
    assert cfg["sasl.username"] == "u"
    assert cfg["sasl.password"] == "p"


def test_kafka_config_without_credentials_is_plain():
    cfg = kafka_config({"KAFKA_BOOTSTRAP": "localhost:9092"})
    assert "sasl.username" not in cfg
    assert "security.protocol" not in cfg


def test_kafka_config_requires_bootstrap():
    with pytest.raises(ValueError, match="KAFKA_BOOTSTRAP"):
        kafka_config({})


def test_kafka_publish_keys_by_event_key_and_retries_full_queue():
    producers = []

    def factory(config):
        producers.append(FakeProducer(config))
        producers[0].fail_first = 1
        return producers[0]

    bus = KafkaBus(ENV, producer_factory=factory)
    e = ev("rider.position", 0, "R7")
    bus.publish("incertainty_field.events", e)
    topic_, key, value = producers[0].sent[0]
    assert (topic_, key) == ("incertainty_field.events", "R7")
    assert decode(value) == e
    cfg = producers[0].config
    assert cfg["linger.ms"] == 20
    assert cfg["enable.idempotence"] is True


def test_kafka_flush_and_close_flush_the_producer():
    producer = FakeProducer({})
    bus = KafkaBus(ENV, producer_factory=lambda cfg: producer)
    bus.publish("t", ev("rider.position", 0, "R1"))
    bus.flush()
    bus.close()
    assert producer.flushed >= 2


def test_kafka_consume_skips_undecodable_and_errors(caplog):
    good = ev("rider.position", 3, "R1")
    consumers = []

    def factory(config):
        c = FakeConsumer(
            config,
            bus,
            [FakeMessage(b"junk"), FakeMessage(None, error="boom"), FakeMessage(encode(good))],
        )
        consumers.append(c)
        return c

    bus = KafkaBus(ENV, consumer_factory=factory)
    with caplog.at_level(logging.WARNING):
        got = list(bus.consume(["a", "b"], "grp"))
    assert got == [good]
    assert consumers[0].subscribed == ["a", "b"]
    assert consumers[0].config["group.id"] == "grp"
    assert consumers[0].config["auto.offset.reset"] == "latest"
    assert consumers[0].closed


def test_make_bus_selects_by_env_and_defaults_to_kafka():
    assert isinstance(make_bus({"BUS": "memory"}), MemoryBus)
    assert isinstance(make_bus(ENV), KafkaBus)
    assert isinstance(make_bus({"BUS": "nats", "NATS_URL": "nats://localhost:4222"}), NatsBus)
    with pytest.raises(ValueError, match="BUS"):
        make_bus({"BUS": "carrier-pigeon"})


def test_nats_bus_requires_url():
    with pytest.raises(ValueError, match="NATS_URL"):
        make_bus({"BUS": "nats"})


def _group_used(env, group):
    seen = []

    def factory(config):
        seen.append(config)
        return FakeConsumer(config, bus, [])

    bus = KafkaBus(env, consumer_factory=factory)
    list(bus.consume(["t"], group))
    return seen[0]["group.id"]


def test_kafka_consumer_group_gets_topic_prefix():
    env = {**ENV, "TOPIC_PREFIX": "incertainty_"}
    assert _group_used(env, "simulator") == "incertainty_simulator"


def test_kafka_consumer_group_not_prefixed_twice():
    env = {**ENV, "TOPIC_PREFIX": "incertainty_"}
    assert _group_used(env, "incertainty_simulator") == "incertainty_simulator"


def test_kafka_consumer_group_unchanged_without_prefix():
    assert _group_used(ENV, "simulator") == "simulator"
