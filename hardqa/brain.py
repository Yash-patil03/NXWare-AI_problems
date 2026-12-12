"""Grounded answering: never invent specs that tools did not return."""

from __future__ import annotations

import json
import os
import re

import httpx

from hardqa.facts import HardwareFacts

UNKNOWN = "I don't know from this machine's tools — I will not guess the spec."


def _gb(n: int | None) -> str | None:
    if n is None:
        return None
    return f"{round(n / (1024**3), 2)} GB"


def grounded_answer(question: str, facts: HardwareFacts) -> str:
    q = question.lower()
    bits: list[str] = []

    if any(w in q for w in ("ram", "memory", "dimm", "slot")):
        if facts.ram_total_bytes:
            bits.append(f"Installed RAM is {_gb(facts.ram_total_bytes)}.")
        if facts.ram_slots_total is not None and facts.ram_slots_used is not None:
            free = facts.ram_slots_total - facts.ram_slots_used
            bits.append(
                f"{facts.ram_slots_used} of {facts.ram_slots_total} slots are filled ({free} free)."
            )
        if facts.ram_max_capacity:
            bits.append(f"Board maximum capacity is reported as {facts.ram_max_capacity}.")
            if facts.ram_total_bytes and facts.ram_slots_total:
                bits.append(
                    "I can only compute remaining capacity from dmidecode/CIM; "
                    "I will not invent a DIMM SKU."
                )
        if not bits:
            bits.append(
                "RAM size is unknown. On Linux I need /proc/meminfo; slot maps often need sudo dmidecode."
            )

    if any(w in q for w in ("ssd", "nvme", "hdd", "disk", "drive", "storage")):
        if not facts.disks:
            bits.append("No disk inventory yet.")
        else:
            for d in facts.disks:
                nvme = d.get("nvme")
                kind = "NVMe" if nvme else ("HDD" if d.get("rota") in {1, "1", True} else "SSD/other")
                label = d.get("model") or d.get("name") or "disk"
                size = d.get("size")
                bits.append(f"{label}: {size or '?'} · {kind} · {d.get('tran') or d.get('interface') or ''}".strip())

    if any(w in q for w in ("cpu", "processor", "core", "thread")):
        if facts.cpu_model:
            bits.append(f"CPU: {facts.cpu_model}.")
        else:
            bits.append("CPU model not collected.")
        if facts.cpu_cores:
            bits.append(f"Cores: {facts.cpu_cores}.")
        if facts.cpu_threads:
            bits.append(f"Threads: {facts.cpu_threads}.")

    if any(w in q for w in ("gpu", "graphics", "video")):
        if facts.gpus:
            bits.append("GPU: " + "; ".join(facts.gpus))
        else:
            bits.append("No GPU string from lspci/CIM. I will not assume an iGPU model.")

    if facts.notes:
        bits.extend(facts.notes)
    if facts.errors:
        bits.append("Tool errors: " + "; ".join(facts.errors[:4]))

    if not bits:
        return (
            "I only answer from inspection tools. Ask about RAM, CPU, disks/NVMe, or GPU, "
            f"or I have to say: {UNKNOWN}"
        )
    return " ".join(bits)


def plan_tools(question: str, history: list[str]) -> list[str]:
    blob = " ".join([question] + history[-4:]).lower()
    tools: list[str] = []
    if re.search(r"ram|memory|dimm|slot|upgrade", blob):
        tools += ["inspect_memory", "inspect_memory_slots"]
    if re.search(r"ssd|nvme|hdd|disk|drive|storage", blob):
        tools.append("inspect_disks")
    if re.search(r"cpu|processor|core|thread", blob):
        tools.append("inspect_cpu")
    if re.search(r"gpu|graphics|video", blob):
        tools.append("inspect_gpu")
    if not tools:
        tools = ["inspect_cpu", "inspect_memory", "inspect_disks"]
    # unique preserve order
    seen = set()
    out = []
    for t in tools:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def maybe_llm_answer(question: str, facts: HardwareFacts) -> str | None:
    if os.getenv("HARDQA_LOCAL_ONLY", "0") == "1":
        return None
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not key:
        return None
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    payload = {
        "model": model,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a local hardware assistant. Answer ONLY using the JSON facts. "
                    "If a field is null, say you don't know. Never invent RAM slot counts, "
                    "max capacity, or NVMe vs SATA. Keep the answer short."
                ),
            },
            {
                "role": "user",
                "content": json.dumps({"question": question, "facts": facts.to_dict()}, default=str),
            },
        ],
    }
    try:
        r = httpx.post(
            f"{base}/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json=payload,
            timeout=20.0,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except Exception:
        return None
