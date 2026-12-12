from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class HardwareFacts:
    os_name: str
    hostname: str | None = None
    cpu_model: str | None = None
    cpu_cores: int | None = None
    cpu_threads: int | None = None
    ram_total_bytes: int | None = None
    ram_used_bytes: int | None = None
    ram_slots_total: int | None = None
    ram_slots_used: int | None = None
    ram_max_capacity: str | None = None
    ram_modules: list[dict[str, Any]] = field(default_factory=list)
    disks: list[dict[str, Any]] = field(default_factory=list)
    gpus: list[str] = field(default_factory=list)
    pci: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def ram_gb(self) -> float | None:
        if self.ram_total_bytes is None:
            return None
        return round(self.ram_total_bytes / (1024**3), 2)
