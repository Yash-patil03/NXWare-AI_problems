"""Hard constraints: named tools only, read-only, timeouts, no shell strings."""

from __future__ import annotations

import os
import subprocess
from typing import Sequence

TIMEOUT_SEC = 6

# Absolute binaries we are willing to exec. Never interpolated with user text.
LINUX_BINARIES = {
    "lscpu": ["/usr/bin/lscpu"],
    "lsblk": ["/usr/bin/lsblk", "-J", "-o", "NAME,SIZE,TYPE,ROTA,TRAN,MODEL"],
    "free": ["/usr/bin/free", "-b"],
    "lspci": ["/usr/bin/lspci"],
    "meminfo": ["/usr/bin/cat", "/proc/meminfo"],
    "cpuinfo": ["/usr/bin/cat", "/proc/cpuinfo"],
    "dmidecode_memory": ["/usr/sbin/dmidecode", "-t", "memory"],
    "dmidecode_baseboard": ["/usr/sbin/dmidecode", "-t", "baseboard"],
}

WINDOWS_PS = {
    "computer": "Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory,NumberOfLogicalProcessors,Model,Manufacturer | ConvertTo-Json",
    "memory": "Get-CimInstance Win32_PhysicalMemory | Select-Object BankLabel,Capacity,Speed,Manufacturer,DeviceLocator | ConvertTo-Json",
    "disks": "Get-CimInstance Win32_DiskDrive | Select-Object Model,Size,InterfaceType,MediaType,SerialNumber | ConvertTo-Json",
    "gpu": "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion | ConvertTo-Json",
    "cpu": "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed | ConvertTo-Json",
}


class ToolError(Exception):
    def __init__(self, tool: str, message: str, need_root: bool = False):
        super().__init__(message)
        self.tool = tool
        self.need_root = need_root


def run_argv(argv: Sequence[str]) -> str:
    """Execute a frozen argv list. Callers must never pass user-controlled tokens."""
    if not argv or not os.path.isabs(argv[0]):
        raise ToolError("exec", "refusing non-absolute binary")
    try:
        proc = subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SEC,
            check=False,
            shell=False,
            env={"PATH": "", "LC_ALL": "C"},
        )
    except FileNotFoundError as exc:
        raise ToolError(argv[0], f"tool missing: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ToolError(argv[0], "timeout") from exc
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "failed").strip()
        need_root = proc.returncode == 1 and "dmidecode" in argv[0]
        raise ToolError(argv[0], err[:400], need_root=need_root)
    return proc.stdout


def run_powershell(script: str, name: str) -> str:
    if script not in WINDOWS_PS.values():
        raise ToolError(name, "powershell script is not on the allow-list")
    exe = os.environ.get("WINDIR", r"C:\Windows") + r"\System32\WindowsPowerShell\v1.0\powershell.exe"
    argv = [exe, "-NoProfile", "-NonInteractive", "-Command", script]
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SEC,
            check=False,
            shell=False,
        )
    except Exception as exc:
        raise ToolError(name, str(exc)) from exc
    if proc.returncode != 0:
        raise ToolError(name, (proc.stderr or "failed")[:400])
    return proc.stdout
