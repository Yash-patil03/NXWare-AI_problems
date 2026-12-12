import pytest

from hardqa.brain import grounded_answer, plan_tools
from hardqa.collectors import run_tool
from hardqa.facts import HardwareFacts
from hardqa.parsers import parse_dmidecode_memory, parse_lsblk_json, parse_meminfo
from hardqa.safety import ToolError, run_argv


MEMINFO = """MemTotal:       16384000 kB
MemAvailable:   8192000 kB
"""

DMIDECODE = """
Maximum Capacity: 64 GB
Number Of Devices: 2

Memory Device
	Size: 16 GB
	Locator: DIMM0

Memory Device
	Size: No Module Installed
	Locator: DIMM1
"""

LSBLK = """
{"blockdevices":[{"name":"nvme0n1","size":"512G","type":"disk","rota":false,"tran":"nvme","model":"Samsung SSD"}]}
"""


def test_meminfo_to_bytes():
    parsed = parse_meminfo(MEMINFO)
    assert parsed["MemTotal"] == 16384000 * 1024


def test_dmidecode_slots():
    parsed = parse_dmidecode_memory(DMIDECODE)
    assert parsed["max_capacity"] == "64 GB"
    assert parsed["number_of_devices"] == 2
    assert len(parsed["populated"]) == 1
    assert parsed["empty_slots"] == 1


def test_nvme_from_lsblk():
    disks = parse_lsblk_json(LSBLK)
    assert disks[0]["tran"] == "nvme"


def test_plan_follow_up_gpu():
    tools = plan_tools("and what about the GPU?", ["how much RAM do I have?"])
    assert "inspect_gpu" in tools


def test_grounded_ram_upgrade_story():
    facts = HardwareFacts(
        os_name="Linux",
        ram_total_bytes=16 * 1024**3,
        ram_slots_total=2,
        ram_slots_used=1,
        ram_max_capacity="64 GB",
    )
    answer = grounded_answer("Can I add more RAM, and how much?", facts)
    assert "16" in answer
    assert "2" in answer
    assert "64 GB" in answer
    assert "invent" in answer.lower() or "will not invent" in answer.lower()


def test_unknown_without_facts():
    answer = grounded_answer("what is my GPU?", HardwareFacts(os_name="Linux"))
    assert "will not assume" in answer.lower() or "don't" in answer.lower() or "No GPU" in answer


def test_refuse_relative_binary():
    with pytest.raises(ToolError):
        run_argv(["ls"])


def test_unknown_tool_rejected():
    with pytest.raises(ToolError):
        run_tool("rm_rf")
