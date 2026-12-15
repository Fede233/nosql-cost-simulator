"""Resource volumes for sequential operators on a parallel cluster."""

from dataclasses import dataclass

from . import constants as c


@dataclass(frozen=True)
class Cost:
    external: float = 0
    internal: float = 0
    ram_total: float = 0
    ram_critical: float = 0

    @property
    def seconds(self) -> float:
        return (self.internal + self.external) / c.BANDWIDTH + self.ram_critical / c.RAM_SPEED

    @property
    def kg_co2e(self) -> float:
        return (self.internal + self.external) * c.NETWORK_CARBON + self.ram_total * c.RAM_CARBON

    @property
    def euros(self) -> float:
        return self.external * c.NETWORK_PRICE

    def __add__(self, other: "Cost") -> "Cost":
        return Cost(
            self.external + other.external,
            self.internal + other.internal,
            self.ram_total + other.ram_total,
            self.ram_critical + other.ram_critical,
        )

    def __mul__(self, times: float) -> "Cost":
        return Cost(
            self.external * times,
            self.internal * times,
            self.ram_total * times,
            self.ram_critical * times,
        )


@dataclass(frozen=True)
class Stage:
    """One physical operation. Counts describe a single iteration."""

    operation: str
    collection: str
    shard: tuple[str, ...]
    index: tuple[str, ...]
    contacted: int
    workers: float
    documents_read: float
    rows_sent: float
    request_bytes: float
    message_bytes: float
    cost: Cost
    iterations: float = 1
    local_groups: float = 0
    shuffle_messages: float = 0

    @property
    def description(self) -> str:
        access = "index " + ",".join(self.index) if self.index else "scan"
        label = f"{self.operation} on {self.collection} #{','.join(self.shard)} ({access})"
        if self.local_groups:
            label += f" shuffle={self.shuffle_messages:,.0f}"
        if self.iterations != 1:
            label += f" x{self.iterations:,.0f}"
        return label


@dataclass(frozen=True)
class Plan:
    """Final logical result and the physical operations needed to produce it."""

    rows: float
    row_bytes: float
    stages: tuple[Stage, ...]
    note: str = ""

    @property
    def cost(self) -> Cost:
        return sum((s.cost * s.iterations for s in self.stages), Cost())

    @property
    def description(self) -> str:
        steps = " -> ".join(s.description for s in self.stages)
        return f"{steps} [{self.note}]" if self.note else steps
