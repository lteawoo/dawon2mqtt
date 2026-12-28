"""Model and endpoint definitions. Only verified wire layouts belong in MODELS."""

import re
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType


@dataclass(frozen=True)
class Capability:
    device_class: str | None
    unit: str | None
    raw_limit: int | None


CAPABILITIES = {
    "relay": Capability(None, None, None),
    "power": Capability("power", "W", 100000),
    "voltage": Capability("voltage", "V", 500),
    "current": Capability("current", "A", 100),
    "factor": Capability("power_factor", "%", 1),
}


@dataclass(frozen=True)
class Field:
    id: str
    channel: str | None = None
    path: str | None = None

    def __post_init__(self):
        if self.id not in CAPABILITIES or (
            self.channel is not None and not re.fullmatch("[a-z0-9]{1,24}", self.channel)
        ):
            raise ValueError("invalid endpoint")

    @property
    def key(self):
        return f"{self.channel}:{self.id}" if self.channel else self.id

    @property
    def capability(self):
        return CAPABILITIES[self.id]

    @property
    def topic(self):
        return self.key.replace(":", "/")


@dataclass(frozen=True)
class Profile:
    kind: str
    fields: tuple[Field, ...]
    experimental_firmware: str | None = None

    def __post_init__(self):
        if not self.fields or len(self.by_key) != len(self.fields):
            raise ValueError("empty or duplicate endpoint")
        if self.paths and len(self.paths) != len(self.fields):
            raise ValueError("wire paths must be complete and unique")

    @cached_property
    def by_key(self):
        return MappingProxyType({item.key: item for item in self.fields})

    @cached_property
    def paths(self):
        return MappingProxyType({item.path: item for item in self.fields if item.path})


B5 = Profile(
    "plug",
    (
        Field("relay", path="/100/0/31"),
        Field("power", path="/100/0/11"),
        Field("voltage", path="/100/0/1"),
        Field("current", path="/100/0/2"),
        Field("factor", path="/100/0/3"),
    ),
)
MODELS = {
    "B530_W": B5,
    "B530_WE": B5,
    "B540_W": Profile("plug", B5.fields, "1.01.24"),
    "B540_WE": B5,
}

# These are UI fixtures, never accepted by the MQTT adapter or device inventory.
DEMO_PROFILES = {
    "strip": Profile("strip", (Field("power"), *(Field("relay", str(i)) for i in range(1, 5)))),
    "switch": Profile("switch", (Field("relay", "1"), Field("relay", "2"))),
    "meter": Profile("meter", tuple(Field(k) for k in ("power", "voltage", "current", "factor"))),
}
