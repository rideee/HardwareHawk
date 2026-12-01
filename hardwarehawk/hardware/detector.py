"""Windows hardware detection based on WMI, the registry, WinAPI and psutil.

Every probe is isolated so a single failing WMI class never breaks the scan.
The module is safe to run in a worker thread (COM is initialised per call).
"""

from __future__ import annotations

import ctypes
import datetime as dt
import gc
import logging
import math
import os
import platform
import re
import socket
import winreg
from collections import defaultdict
from typing import Callable, TypeVar

import psutil
import pythoncom
import win32api
import win32con
import wmi

from . import details as hardware_details
from .models import (
    BoardInfo,
    CpuInfo,
    DiskInfo,
    DisplayInfo,
    GpuInfo,
    OsInfo,
    RamInfo,
    RamModule,
    SystemInfo,
    VolumeInfo,
)

log = logging.getLogger(__name__)
T = TypeVar("T")

GPU_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"

MEMORY_TYPES = {
    20: "DDR", 21: "DDR2", 24: "DDR3", 26: "DDR4", 27: "LPDDR", 28: "LPDDR2",
    29: "LPDDR3", 30: "LPDDR4", 34: "DDR5", 35: "LPDDR5",
}
BUS_TYPES = {
    1: "SCSI", 3: "ATA", 6: "Fibre", 7: "USB", 8: "RAID", 9: "iSCSI",
    10: "SAS", 11: "SATA", 12: "SD", 13: "MMC", 15: "File", 17: "NVMe",
}
MEDIA_TYPES = {3: "HDD", 4: "SSD", 5: "SCM"}
PCI_VENDORS = {"10DE": "NVIDIA", "1002": "AMD", "1022": "AMD", "8086": "Intel"}

# Typical retail memory speeds; used to read the rated (XMP/EXPO) speed from part numbers.
_RAM_SPEED_RE = re.compile(
    r"(?<!\d)(2133|2400|2666|2933|3000|3200|3466|3600|3733|3866|4000|4133|4266|4400|4600|"
    r"4800|5200|5600|6000|6200|6400|6600|6800|7000|7200|7600|8000|8200|8400)(?!\d)"
)
_CHIPSET_RE = re.compile(r"\b(TRX\d{2}|WRX\d{2}|[ABHXZQ]\d{3}[EMI]?)\b", re.IGNORECASE)


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _int(value, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _wmi_date(value) -> str:
    """Convert a CIM datetime ('20240322000000.000000+000') to ISO 'YYYY-MM-DD'."""
    text = str(value or "")
    if len(text) >= 8 and text[:8].isdigit():
        return f"{text[0:4]}-{text[4:6]}-{text[6:8]}"
    return ""


def _safe(probe: Callable[[], T], default: T) -> T:
    try:
        return probe()
    except Exception:  # noqa: BLE001 - one broken probe must not stop the scan
        log.exception("Hardware probe %s failed", getattr(probe, "__name__", probe))
        return default


# ---------------------------------------------------------------------------
# CPU
# ---------------------------------------------------------------------------
def detect_cpu(conn) -> CpuInfo:
    proc = conn.Win32_Processor()[0]
    freq = psutil.cpu_freq()
    return CpuInfo(
        name=_clean(proc.Name),
        manufacturer="AMD" if "AMD" in _clean(proc.Manufacturer).upper() else _clean(proc.Manufacturer).replace("GenuineIntel", "Intel"),
        cores=_int(proc.NumberOfCores),
        threads=_int(proc.NumberOfLogicalProcessors),
        base_clock_mhz=_int(proc.MaxClockSpeed),
        current_clock_mhz=int(freq.current) if freq else 0,
        l2_kb=_int(proc.L2CacheSize),
        l3_kb=_int(proc.L3CacheSize),
        socket=_clean(proc.SocketDesignation),
        architecture=platform.machine(),
    )


# ---------------------------------------------------------------------------
# GPU
# ---------------------------------------------------------------------------
def _read_vram_from_registry() -> dict[str, int]:
    """Win32_VideoController.AdapterRAM is a 32-bit value (max 4 GB), so read the
    64-bit `HardwareInformation.qwMemorySize` written by the display driver."""
    result: dict[str, int] = {}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, GPU_CLASS_KEY) as root:
        index = 0
        while True:
            try:
                sub_name = winreg.EnumKey(root, index)
            except OSError:
                break
            index += 1
            if not sub_name.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub_name) as key:
                    desc = _clean(winreg.QueryValueEx(key, "DriverDesc")[0])
                    memory = None
                    for value_name in ("HardwareInformation.qwMemorySize", "HardwareInformation.MemorySize"):
                        try:
                            memory = winreg.QueryValueEx(key, value_name)[0]
                            break
                        except OSError:
                            continue
                    if isinstance(memory, bytes):
                        memory = int.from_bytes(memory, "little")
                    if memory:
                        result[desc] = max(result.get(desc, 0), int(memory))
            except OSError:
                continue
    return result


def _is_integrated(name: str, vendor: str) -> bool:
    lowered = name.lower()
    if vendor == "Intel":
        return "arc" not in lowered or bool(re.search(r"arc\(tm\) graphics|arc graphics|\b1[34]0[vt]\b", lowered))
    if vendor == "AMD":
        return bool(re.search(r"radeon\(tm\) graphics|radeon graphics|vega \d+ graphics|\b(6[0-9]0|7[0-9]0|8[0-9]0)m\b", lowered))
    return False


def detect_gpus(conn) -> list[GpuInfo]:
    vram_map = _safe(_read_vram_from_registry, {})
    gpus: list[GpuInfo] = []
    for adapter in conn.Win32_VideoController():
        name = _clean(adapter.Name)
        pnp = str(adapter.PNPDeviceID or "").upper()
        # Skip virtual adapters (remote desktop, streaming tools, basic display driver).
        if not name or not pnp.startswith("PCI\\") or "Microsoft Basic" in name:
            continue
        match = re.search(r"VEN_([0-9A-F]{4})", pnp)
        vendor = PCI_VENDORS.get(match.group(1), "") if match else ""
        vram = vram_map.get(name, 0)
        if not vram and adapter.AdapterRAM:
            vram = _int(adapter.AdapterRAM) & 0xFFFFFFFF
        gpus.append(
            GpuInfo(
                name=name,
                vendor=vendor,
                vram_bytes=vram,
                driver_version=_clean(adapter.DriverVersion),
                driver_date=_wmi_date(adapter.DriverDate),
                integrated=_is_integrated(name, vendor),
            )
        )
    return gpus


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------
def detect_ram(conn) -> RamInfo:
    modules: list[RamModule] = []
    for stick in conn.Win32_PhysicalMemory():
        part = _clean(stick.PartNumber)
        rated_match = _RAM_SPEED_RE.search(part.replace("-", " "))
        mem_type = MEMORY_TYPES.get(_int(stick.SMBIOSMemoryType)) or MEMORY_TYPES.get(_int(stick.MemoryType), "")
        speed = _int(stick.Speed)
        configured = _int(getattr(stick, "ConfiguredClockSpeed", 0)) or speed
        modules.append(
            RamModule(
                capacity_bytes=_int(stick.Capacity),
                speed_mhz=speed,
                configured_mhz=configured,
                rated_mhz=max(speed, int(rated_match.group(1)) if rated_match else 0),
                manufacturer=_clean(stick.Manufacturer),
                part_number=part,
                memory_type=mem_type,
                slot=" / ".join(filter(None, [_clean(stick.BankLabel), _clean(stick.DeviceLocator)])),
            )
        )
    slots = sum(_int(array.MemoryDevices) for array in conn.Win32_PhysicalMemoryArray())
    return RamInfo(
        installed_bytes=sum(m.capacity_bytes for m in modules),
        usable_bytes=psutil.virtual_memory().total,
        memory_type=next((m.memory_type for m in modules if m.memory_type), ""),
        configured_mhz=min((m.configured_mhz for m in modules if m.configured_mhz), default=0),
        rated_mhz=min((m.rated_mhz for m in modules if m.rated_mhz), default=0),
        total_slots=max(slots, len(modules)),
        modules=modules,
    )


# ---------------------------------------------------------------------------
# Motherboard
# ---------------------------------------------------------------------------
def detect_board(conn) -> BoardInfo:
    board = conn.Win32_BaseBoard()[0]
    bios = conn.Win32_BIOS()[0]
    product = _clean(board.Product)
    chipset = _CHIPSET_RE.search(product)
    return BoardInfo(
        manufacturer=_clean(board.Manufacturer),
        product=product,
        chipset=chipset.group(1).upper() if chipset else "",
        bios_version=_clean(bios.SMBIOSBIOSVersion),
        bios_date=_wmi_date(bios.ReleaseDate),
    )


# ---------------------------------------------------------------------------
# Storage
# ---------------------------------------------------------------------------
def _drive_letter(value) -> str:
    if isinstance(value, int):
        return chr(value) if value else ""
    text = str(value or "").strip("\x00 ")
    return text[:1].upper() if text else ""


def detect_disks() -> list[DiskInfo]:
    storage = wmi.WMI(namespace=r"root\Microsoft\Windows\Storage")
    physical = {str(disk.DeviceId): disk for disk in storage.MSFT_PhysicalDisk()}
    letters: dict[int, list[str]] = defaultdict(list)
    for partition in storage.MSFT_Partition():
        letter = _drive_letter(partition.DriveLetter)
        if letter:
            letters[_int(partition.DiskNumber)].append(letter)

    system_letter = os.environ.get("SystemDrive", "C:")[:1].upper()
    disks: list[DiskInfo] = []
    for disk in storage.MSFT_Disk():
        number = _int(disk.Number)
        phys = physical.get(str(number))
        bus = BUS_TYPES.get(_int(disk.BusType), "")
        media = MEDIA_TYPES.get(_int(phys.MediaType), "Unknown") if phys else "Unknown"
        if media == "Unknown" and bus == "NVMe":
            media = "SSD"
        volumes = []
        for letter in sorted(letters.get(number, [])):
            try:
                usage = psutil.disk_usage(f"{letter}:\\")
                volumes.append(VolumeInfo(letter=letter, total_bytes=usage.total, free_bytes=usage.free))
            except OSError:
                continue
        disks.append(
            DiskInfo(
                model=_clean(phys.FriendlyName if phys else disk.FriendlyName),
                size_bytes=_int(disk.Size),
                media=media,
                bus=bus,
                is_system=system_letter in letters.get(number, []),
                volumes=volumes,
            )
        )
    disks.sort(key=lambda d: (not d.is_system, d.model))
    return disks


# ---------------------------------------------------------------------------
# Displays
# ---------------------------------------------------------------------------
def _monitor_names() -> dict[str, list[tuple[str, float]]]:
    """Map PnP monitor code (e.g. 'SAM74AE') -> [(friendly name, diagonal inches)]."""
    result: dict[str, list[tuple[str, float]]] = defaultdict(list)
    wmi_root = wmi.WMI(namespace=r"root\wmi")
    sizes = {}
    for params in wmi_root.WmiMonitorBasicDisplayParams():
        width_cm, height_cm = _int(params.MaxHorizontalImageSize), _int(params.MaxVerticalImageSize)
        sizes[params.InstanceName] = math.hypot(width_cm, height_cm) / 2.54 if width_cm and height_cm else 0.0
    for monitor in wmi_root.WmiMonitorID():
        name = "".join(chr(c) for c in (monitor.UserFriendlyName or []) if c).strip()
        parts = str(monitor.InstanceName).split("\\")
        code = parts[1].upper() if len(parts) > 1 else ""
        result[code].append((name, round(sizes.get(monitor.InstanceName, 0.0), 1)))
    return result


def _monitor_scale(handle) -> int:
    dpi_x, dpi_y = ctypes.c_uint(), ctypes.c_uint()
    try:
        ctypes.windll.shcore.GetDpiForMonitor(int(handle), 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y))
        return round(dpi_x.value / 96 * 100) if dpi_x.value else 100
    except (OSError, AttributeError):
        return 100


def detect_displays() -> list[DisplayInfo]:
    names = _safe(_monitor_names, {})
    displays: list[DisplayInfo] = []
    for handle, _hdc, _rect in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(handle)
        device = info["Device"]
        current = win32api.EnumDisplaySettings(device, win32con.ENUM_CURRENT_SETTINGS)

        # Walk every supported mode to find the maximum resolution / refresh rate.
        max_refresh, max_w, max_h, mode_index = current.DisplayFrequency, current.PelsWidth, current.PelsHeight, 0
        while mode_index < 2000:
            try:
                mode = win32api.EnumDisplaySettings(device, mode_index)
            except win32api.error:
                break
            mode_index += 1
            if mode.PelsWidth * mode.PelsHeight > max_w * max_h:
                max_w, max_h = mode.PelsWidth, mode.PelsHeight
            if mode.PelsWidth == current.PelsWidth and mode.PelsHeight == current.PelsHeight:
                max_refresh = max(max_refresh, mode.DisplayFrequency)

        name, diagonal = "", 0.0
        try:
            monitor_device = win32api.EnumDisplayDevices(device, 0)
            parts = monitor_device.DeviceID.split("\\")
            code = parts[1].upper() if len(parts) > 1 else ""
            if names.get(code):
                name, diagonal = names[code].pop(0)
            name = name or _clean(monitor_device.DeviceString)
        except win32api.error:
            pass

        displays.append(
            DisplayInfo(
                name=name or device.replace("\\\\.\\", ""),
                width=current.PelsWidth,
                height=current.PelsHeight,
                refresh_hz=current.DisplayFrequency,
                max_refresh_hz=max_refresh,
                max_width=max_w,
                max_height=max_h,
                bits_per_pixel=current.BitsPerPel,
                diagonal_in=diagonal,
                scale_pct=_monitor_scale(handle),
                primary=bool(info.get("Flags", 0) & win32con.MONITORINFOF_PRIMARY),
            )
        )
    displays.sort(key=lambda d: not d.primary)
    return displays


# ---------------------------------------------------------------------------
# Operating system
# ---------------------------------------------------------------------------
def detect_os(conn) -> OsInfo:
    system = conn.Win32_OperatingSystem()[0]
    return OsInfo(
        name=_clean(system.Caption).replace("Microsoft ", ""),
        version=_clean(system.Version),
        build=_clean(system.BuildNumber),
        architecture=platform.machine(),
        hostname=socket.gethostname(),
        boot_time=psutil.boot_time(),
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def _scan() -> SystemInfo:
    conn = wmi.WMI()
    return SystemInfo(
        cpu=_safe(lambda: detect_cpu(conn), CpuInfo()),
        gpus=_safe(lambda: detect_gpus(conn), []),
        ram=_safe(lambda: detect_ram(conn), RamInfo()),
        board=_safe(lambda: detect_board(conn), BoardInfo()),
        disks=_safe(detect_disks, []),
        displays=_safe(detect_displays, []),
        os=_safe(lambda: detect_os(conn), OsInfo()),
        scanned_at=dt.datetime.now().isoformat(timespec="seconds"),
        details=_safe(lambda: hardware_details.collect(conn), {}),
    )


def detect_system() -> SystemInfo:
    """Run every probe and return a fully populated `SystemInfo`."""
    pythoncom.CoInitialize()
    try:
        return _scan()
    finally:
        # Release every COM proxy before tearing COM down for this thread.
        gc.collect()
        pythoncom.CoUninitialize()
