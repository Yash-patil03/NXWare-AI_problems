"""Named inspection tools. User questions never become command strings."""

from __future__ import annotations

import json
import os
import platform
import socket

from hardqa.facts import HardwareFacts
from hardqa.parsers import (
    as_list,
    parse_dmidecode_memory,
    parse_free_bytes,
    parse_lsblk_json,
    parse_lscpu,
    parse_lspci,
    parse_meminfo,
)
from hardqa.safety import LINUX_BINARIES, WINDOWS_PS, ToolError, run_argv, run_powershell

# Public tool names the LLM is allowed to request.
TOOL_CATALOG = [
    {
        "name": "inspect_cpu",
        "description": "Read CPU model, cores, threads (lscpu / Win32_Processor).",
    },
    {
        "name": "inspect_memory",
        "description": "Read installed RAM size and usage (free, /proc/meminfo, Win32).",
    },
    {
        "name": "inspect_memory_slots",
        "description": "Read DIMM slots and max capacity. Linux needs dmidecode (often root).",
    },
    {
        "name": "inspect_disks",
        "description": "Block devices, rotational vs NVMe/SATA (lsblk / Win32_DiskDrive).",
    },
    {
        "name": "inspect_gpu",
        "description": "Graphics adapters from lspci or Win32_VideoController.",
    },
]


def _try_linux(facts: HardwareFacts, name: str) -> None:
    argv = LINUX_BINARIES[name]
    binary = argv[0]
    if not os.path.exists(binary) and not os.path.exists(argv[-1] if name in {"meminfo", "cpuinfo"} else binary):
        # /proc paths
        if name in {"meminfo", "cpuinfo"} and os.path.exists(argv[1]):
            text = open(argv[1], encoding="utf-8", errors="replace").read()
        else:
            raise ToolError(name, f"missing {binary}")
    else:
        if name in {"meminfo", "cpuinfo"} and os.path.exists(argv[1]):
            text = open(argv[1], encoding="utf-8", errors="replace").read()
        else:
            text = run_argv(argv)
    if name == "lscpu":
        cpu = parse_lscpu(text)
        facts.cpu_model = cpu.get("Model name") or facts.cpu_model
        if cpu.get("CPU(s)"):
            facts.cpu_threads = int(cpu["CPU(s)"].split()[0])
        if cpu.get("Core(s) per socket") and cpu.get("Socket(s)"):
            facts.cpu_cores = int(cpu["Core(s) per socket"]) * int(cpu["Socket(s)"])
    elif name == "meminfo":
        mem = parse_meminfo(text)
        facts.ram_total_bytes = mem.get("MemTotal", facts.ram_total_bytes)
        if "MemTotal" in mem and "MemAvailable" in mem:
            facts.ram_used_bytes = mem["MemTotal"] - mem["MemAvailable"]
    elif name == "free":
        mapping = parse_free_bytes(text)
        if "total" in mapping:
            facts.ram_total_bytes = mapping["total"]
        if "used" in mapping:
            facts.ram_used_bytes = mapping["used"]
    elif name == "lsblk":
        for dev in parse_lsblk_json(text):
            if dev.get("type") != "disk":
                continue
            facts.disks.append(
                {
                    "name": dev.get("name"),
                    "size": dev.get("size"),
                    "rota": dev.get("rota"),
                    "tran": dev.get("tran"),
                    "model": dev.get("model"),
                    "nvme": str(dev.get("name") or "").startswith("nvme")
                    or str(dev.get("tran") or "").lower() == "nvme",
                }
            )
    elif name == "lspci":
        facts.pci = parse_lspci(text)
        facts.gpus = [ln for ln in facts.pci if "VGA" in ln or "3D" in ln or "Display" in ln]
    elif name == "dmidecode_memory":
        parsed = parse_dmidecode_memory(text)
        facts.ram_max_capacity = parsed.get("max_capacity")
        facts.ram_slots_total = parsed.get("number_of_devices")
        facts.ram_slots_used = len(parsed.get("populated") or [])
        facts.ram_modules = parsed.get("populated") or []
    elif name == "cpuinfo" and not facts.cpu_model:
        for line in text.splitlines():
            if line.lower().startswith("model name"):
                facts.cpu_model = line.split(":", 1)[1].strip()
                break


def inspect_linux(tool: str) -> HardwareFacts:
    facts = HardwareFacts(os_name="Linux", hostname=socket.gethostname())
    mapping = {
        "inspect_cpu": ["lscpu", "cpuinfo"],
        "inspect_memory": ["meminfo", "free"],
        "inspect_memory_slots": ["dmidecode_memory"],
        "inspect_disks": ["lsblk"],
        "inspect_gpu": ["lspci"],
    }
    for name in mapping[tool]:
        try:
            _try_linux(facts, name)
        except ToolError as exc:
            msg = str(exc)
            facts.errors.append(f"{name}: {msg}")
            if "dmidecode" in name:
                facts.notes.append("DIMM slot data needs dmidecode; run with sudo or skip.")
    return facts


def inspect_windows(tool: str) -> HardwareFacts:
    facts = HardwareFacts(os_name="Windows", hostname=socket.gethostname())
    try:
        if tool == "inspect_cpu":
            data = json.loads(run_powershell(WINDOWS_PS["cpu"], "cpu") or "{}")
            row = as_list(data)[0] if as_list(data) else {}
            facts.cpu_model = row.get("Name")
            facts.cpu_cores = row.get("NumberOfCores")
            facts.cpu_threads = row.get("NumberOfLogicalProcessors")
        elif tool == "inspect_memory":
            data = json.loads(run_powershell(WINDOWS_PS["computer"], "computer") or "{}")
            facts.ram_total_bytes = int(data.get("TotalPhysicalMemory") or 0) or None
        elif tool == "inspect_memory_slots":
            data = as_list(json.loads(run_powershell(WINDOWS_PS["memory"], "memory") or "[]"))
            facts.ram_modules = [
                {
                    "locator": r.get("DeviceLocator"),
                    "capacity": r.get("Capacity"),
                    "speed": r.get("Speed"),
                    "manufacturer": r.get("Manufacturer"),
                }
                for r in data
            ]
            facts.ram_slots_used = len(facts.ram_modules)
            facts.notes.append("Windows CIM does not always expose empty slots or board max capacity.")
        elif tool == "inspect_disks":
            data = as_list(json.loads(run_powershell(WINDOWS_PS["disks"], "disks") or "[]"))
            for r in data:
                iface = str(r.get("InterfaceType") or "")
                media = str(r.get("MediaType") or "")
                facts.disks.append(
                    {
                        "model": r.get("Model"),
                        "size": r.get("Size"),
                        "interface": iface,
                        "media": media,
                        "nvme": "nvme" in (iface + media + str(r.get("Model") or "")).lower(),
                    }
                )
        elif tool == "inspect_gpu":
            data = as_list(json.loads(run_powershell(WINDOWS_PS["gpu"], "gpu") or "[]"))
            facts.gpus = [str(r.get("Name")) for r in data if r.get("Name")]
    except ToolError as exc:
        facts.errors.append(str(exc))
    return facts


def run_tool(name: str) -> HardwareFacts:
    if name not in {t["name"] for t in TOOL_CATALOG}:
        raise ToolError(name, "tool is not allow-listed")
    system = platform.system()
    if system == "Linux":
        return inspect_linux(name)
    if system == "Windows":
        return inspect_windows(name)
    facts = HardwareFacts(os_name=system)
    facts.notes.append(f"{system} collector not implemented; parsers still accept Linux fixtures.")
    return facts


def merge(base: HardwareFacts, extra: HardwareFacts) -> HardwareFacts:
    data = base.to_dict()
    for key, value in extra.to_dict().items():
        if key in {"notes", "errors", "disks", "gpus", "pci", "ram_modules"}:
            data[key] = list(data.get(key) or []) + list(value or [])
        elif value not in (None, "", [], {}):
            data[key] = value
    data["os_name"] = extra.os_name or base.os_name
    return HardwareFacts(**data)
