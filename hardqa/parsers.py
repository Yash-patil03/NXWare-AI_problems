from __future__ import annotations

import json
import re
from typing import Any


def parse_meminfo(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        num = re.search(r"(\d+)", v)
        if num:
            out[k.strip()] = int(num.group(1)) * 1024  # kB → bytes
    return out


def parse_free_bytes(text: str) -> dict[str, int]:
    lines = [ln.split() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return {}
    header, row = lines[0], lines[1]
    mapping = {header[i].lower(): int(row[i]) for i in range(1, min(len(header), len(row)))}
    return mapping


def parse_lscpu(text: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            data[k.strip()] = v.strip()
    return data


def parse_lsblk_json(text: str) -> list[dict[str, Any]]:
    try:
        blob = json.loads(text)
    except json.JSONDecodeError:
        return []
    return list(blob.get("blockdevices") or [])


def parse_lspci(text: str) -> list[str]:
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def parse_dmidecode_memory(text: str) -> dict[str, Any]:
    devices = []
    current: dict[str, str] = {}
    max_capacity = None
    slots = 0
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("Maximum Capacity:"):
            max_capacity = s.split(":", 1)[1].strip()
        if s.startswith("Number Of Devices:"):
            slots = int(re.search(r"\d+", s).group()) if re.search(r"\d+", s) else 0
        if s.startswith("Memory Device"):
            if current:
                devices.append(current)
            current = {}
        elif ":" in s and current is not None:
            k, v = s.split(":", 1)
            current[k.strip()] = v.strip()
    if current:
        devices.append(current)
    populated = [
        d
        for d in devices
        if d.get("Size") and d.get("Size") not in {"No Module Installed", "Not Installed", "0"}
    ]
    return {
        "max_capacity": max_capacity,
        "number_of_devices": slots or len(devices),
        "populated": populated,
        "empty_slots": max(0, (slots or len(devices)) - len(populated)),
    }


def as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def bytes_to_gb(n: int | None) -> float | None:
    if n is None:
        return None
    return round(n / (1024**3), 2)
