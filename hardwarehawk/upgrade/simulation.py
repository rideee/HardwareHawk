"""Simulated hardware: build a virtual `SystemInfo` from components chosen by the user.

The upgrade advisor receives it exactly like a real scan, so the "Potential upgrade" tab
shows what HardwareHawk would recommend for that computer.
"""

from __future__ import annotations

import copy
import re

from ..hardware.models import DiskInfo, DisplayInfo, GpuInfo, RamModule, SystemInfo, VolumeInfo
from ..upgrade.database import HardwareDatabase

GIB = 1024 ** 3
JEDEC_SPEED = {"DDR3": 1333, "DDR4": 2133, "DDR5": 4800}
RAM_SPEEDS = {
    "DDR3": [1333, 1600, 1866, 2133],
    "DDR4": [2133, 2400, 2666, 3000, 3200, 3600, 4000],
    "DDR5": [4800, 5200, 5600, 6000, 6400, 7200, 8000],
}
RESOLUTIONS = [
    (1366, 768), (1600, 900), (1920, 1080), (2560, 1080), (2560, 1440), (3440, 1440),
    (3840, 1080), (3840, 2160), (5120, 1440), (5120, 2160),
]
REFRESH_RATES = [60, 75, 100, 120, 144, 165, 180, 240, 360]


def default_config(info: SystemInfo, db: HardwareDatabase) -> dict:
    """Start from the real computer, mapped onto database entries."""
    gpu = info.primary_gpu
    gpu_entry = db.match_gpu(gpu.name, round(gpu.vram_bytes / GIB) or None)
    cpu_entry = db.match_cpu(info.cpu.name)
    display = info.primary_display
    system = next((d for d in info.disks if d.is_system), info.disks[0] if info.disks else None)
    free = sum(v.free_bytes for d in info.disks for v in d.volumes) / 1000 ** 3
    ram_type = info.ram.memory_type if info.ram.memory_type in RAM_SPEEDS else "DDR4"
    return {
        "cpu": (cpu_entry or {}).get("name") or (db.cpus[0]["name"] if db.cpus else ""),
        "gpu": (gpu_entry or {}).get("name") or (db.gpus[0]["name"] if db.gpus else ""),
        "ram_gb": max(4, round((info.ram.installed_bytes or info.ram.usable_bytes) / GIB)),
        "ram_type": ram_type,
        "ram_speed": info.ram.rated_mhz or info.ram.configured_mhz or JEDEC_SPEED[ram_type],
        "ram_modules": max(1, len(info.ram.modules) or 2),
        "xmp": not (info.ram.rated_mhz and info.ram.configured_mhz and info.ram.rated_mhz > info.ram.configured_mhz + 150),
        "width": display.width or 1920,
        "height": display.height or 1080,
        "refresh": display.refresh_hz or 60,
        "storage": "hdd" if system and system.media == "HDD" else "nvme" if system and system.bus == "NVMe" else "sata",
        "free_gb": round(free),
    }


def _threads(entry: dict) -> tuple[int, int]:
    """(cores, threads) from Tom's Hardware's "8 / 16" style field; a sensible guess otherwise."""
    match = re.match(r"\s*(\d+)\s*/\s*(\d+)", str(entry.get("cores", "")))
    if match:
        return int(match.group(1)), int(match.group(2))
    name = entry.get("name", "").lower()
    if "x3d" in name or re.search(r"\b(9700|7700|5800|5700)", name):
        return 8, 16
    return 6, 12


def build_info(real: SystemInfo, config: dict, db: HardwareDatabase) -> SystemInfo:
    info = copy.deepcopy(real)
    info.os.hostname = "SIMULATION"

    cpu_entry = db.cpu_by_name(config.get("cpu", "")) or {}
    cores, threads = _threads(cpu_entry)
    info.cpu.name = cpu_entry.get("name", config.get("cpu", "CPU"))
    info.cpu.manufacturer = "AMD" if "ryzen" in info.cpu.name.lower() else "Intel"
    info.cpu.cores, info.cpu.threads = cores, threads
    info.cpu.socket = cpu_entry.get("socket", "")
    info.cpu.base_clock_mhz = info.cpu.current_clock_mhz = 0
    info.cpu.l2_kb = info.cpu.l3_kb = 0

    gpu_entry = db.gpu_by_name(config.get("gpu", "")) or {}
    gpu_name = gpu_entry.get("name", config.get("gpu", "GPU"))
    vendor = "NVIDIA" if re.search(r"geforce|rtx|gtx", gpu_name, re.I) else "Intel" if "arc" in gpu_name.lower() or "intel" in gpu_name.lower() else "AMD"
    info.gpus = [GpuInfo(name=gpu_name, vendor=vendor, vram_bytes=int((gpu_entry.get("vram_gb") or 0) * GIB),
                         integrated="igpu" in gpu_name.lower())]

    ram_type = config.get("ram_type", "DDR4")
    speed = int(config.get("ram_speed", JEDEC_SPEED.get(ram_type, 2133)))
    running = speed if config.get("xmp", True) else JEDEC_SPEED.get(ram_type, speed)
    modules = max(1, int(config.get("ram_modules", 2)))
    size = int(config.get("ram_gb", 16)) * GIB // modules
    info.ram.modules = [
        RamModule(capacity_bytes=size, speed_mhz=running, configured_mhz=running, rated_mhz=speed,
                  memory_type=ram_type, slot=f"DIMM {i + 1}") for i in range(modules)
    ]
    info.ram.installed_bytes = info.ram.usable_bytes = size * modules
    info.ram.memory_type, info.ram.configured_mhz, info.ram.rated_mhz = ram_type, running, speed
    info.ram.total_slots = max(4, modules)

    width, height, refresh = int(config.get("width", 1920)), int(config.get("height", 1080)), int(config.get("refresh", 60))
    info.displays = [DisplayInfo(name="Simulated monitor", width=width, height=height, refresh_hz=refresh,
                                 max_refresh_hz=refresh, max_width=width, max_height=height, primary=True)]

    storage = config.get("storage", "nvme")
    free = int(config.get("free_gb", 500)) * 1000 ** 3
    total = max(free * 2, 1000 * 1000 ** 3)
    info.disks = [DiskInfo(model={"hdd": "HDD", "sata": "SATA SSD", "nvme": "NVMe SSD"}[storage], size_bytes=total,
                           media="HDD" if storage == "hdd" else "SSD", bus="NVMe" if storage == "nvme" else "SATA",
                           is_system=True, volumes=[VolumeInfo(letter="C", total_bytes=total, free_bytes=free)])]
    # Driver age is not part of the simulation - avoid an unrelated "update driver" tip.
    for gpu in info.gpus:
        gpu.driver_date = ""
    return info
