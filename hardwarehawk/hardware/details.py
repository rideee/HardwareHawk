"""Detailed, CPU-Z style information that Windows exposes without a kernel driver.

Sources: CPUID (py-cpuinfo), GetLogicalProcessorInformationEx (caches), WMI / SMBIOS
(board, BIOS, memory modules), PCI device IDs (chipset, GPU), nvidia-smi (NVIDIA GPUs)
and Windows performance counters (live clock). Values that need a kernel driver -
voltages, multipliers, live memory timings, SPD contents - come from the optional
CPU-Z reading (see cpuz.py).
"""

from __future__ import annotations

import ctypes
import logging
import re
import shutil
import struct
import subprocess
from ctypes import wintypes

log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# CPU codename tables (family, model range) -> (codename, microarchitecture, process)
# ---------------------------------------------------------------------------
_AMD_CODENAMES = [
    (0x17, 0x01, 0x01, "Summit Ridge", "Zen", "14 nm"),
    (0x17, 0x08, 0x08, "Pinnacle Ridge", "Zen+", "12 nm"),
    (0x17, 0x11, 0x11, "Raven Ridge", "Zen", "14 nm"),
    (0x17, 0x18, 0x18, "Picasso", "Zen+", "12 nm"),
    (0x17, 0x31, 0x31, "Castle Peak", "Zen 2", "7 nm"),
    (0x17, 0x60, 0x60, "Renoir", "Zen 2", "7 nm"),
    (0x17, 0x68, 0x68, "Lucienne", "Zen 2", "7 nm"),
    (0x17, 0x71, 0x71, "Matisse", "Zen 2", "7 nm"),
    (0x17, 0x90, 0x90, "Van Gogh", "Zen 2", "7 nm"),
    (0x19, 0x20, 0x2F, "Vermeer", "Zen 3", "7 nm"),
    (0x19, 0x40, 0x4F, "Rembrandt", "Zen 3+", "6 nm"),
    (0x19, 0x50, 0x5F, "Cezanne", "Zen 3", "7 nm"),
    (0x19, 0x60, 0x6F, "Raphael", "Zen 4", "5 nm"),
    (0x19, 0x70, 0x7F, "Phoenix", "Zen 4", "4 nm"),
    (0x1A, 0x20, 0x2F, "Strix Point", "Zen 5", "4 nm"),
    (0x1A, 0x40, 0x4F, "Granite Ridge", "Zen 5", "4 nm"),
    (0x1A, 0x60, 0x7F, "Krackan Point", "Zen 5", "4 nm"),
]
_INTEL_CODENAMES = {
    0x3C: ("Haswell", "22 nm"), 0x3D: ("Broadwell", "14 nm"), 0x5E: ("Skylake", "14 nm"),
    0x8E: ("Kaby Lake / Whiskey Lake", "14 nm"), 0x9E: ("Coffee Lake", "14 nm"), 0xA5: ("Comet Lake", "14 nm"),
    0xA6: ("Comet Lake", "14 nm"), 0xA7: ("Rocket Lake", "14 nm"), 0x7E: ("Ice Lake", "10 nm"),
    0x8C: ("Tiger Lake", "10 nm SuperFin"), 0x8D: ("Tiger Lake", "10 nm SuperFin"), 0x97: ("Alder Lake", "Intel 7"),
    0x9A: ("Alder Lake", "Intel 7"), 0xB7: ("Raptor Lake", "Intel 7"), 0xBA: ("Raptor Lake", "Intel 7"),
    0xBF: ("Raptor Lake", "Intel 7"), 0xAA: ("Meteor Lake", "Intel 4"), 0xAC: ("Meteor Lake", "Intel 4"),
    0xBD: ("Lunar Lake", "TSMC N3B"), 0xC5: ("Arrow Lake", "TSMC N3B"), 0xC6: ("Arrow Lake", "TSMC N3B"),
}

# Interesting CPUID flags in the order CPU-Z shows them, with display names.
_FLAG_NAMES = [
    ("mmx", "MMX"), ("sse", "SSE"), ("sse2", "SSE2"), ("pni", "SSE3"), ("ssse3", "SSSE3"), ("sse4_1", "SSE4.1"),
    ("sse4_2", "SSE4.2"), ("sse4a", "SSE4A"), ("lm", "x86-64"), ("aes", "AES"), ("avx", "AVX"), ("avx2", "AVX2"),
    ("avx512f", "AVX-512F"), ("avx_vnni", "AVX-VNNI"), ("fma", "FMA3"), ("fma4", "FMA4"), ("sha", "SHA"),
    ("vaes", "VAES"), ("f16c", "F16C"), ("bmi1", "BMI1"), ("bmi2", "BMI2"), ("vmx", "VT-x"), ("svm", "AMD-V"),
]

# PCI vendor IDs (GPU board makers / chipset vendors).
PCI_VENDOR_NAMES = {
    "10DE": "NVIDIA", "1002": "AMD", "1022": "AMD", "8086": "Intel", "1043": "ASUS", "1458": "Gigabyte",
    "1462": "MSI", "19DA": "Zotac", "1569": "Palit", "10B0": "Gainward", "1B4C": "KFA2 / Galax", "3842": "EVGA",
    "1682": "XFX", "1DA2": "Sapphire", "148C": "PowerColor", "1849": "ASRock", "196D": "Club 3D", "7377": "Colorful",
    "1EAE": "XFX", "174B": "Sapphire", "1B21": "ASMedia", "17AA": "Lenovo", "1028": "Dell", "103C": "HP",
}

_CACHE_TYPES = {0: "Unified", 1: "Instruction", 2: "Data", 3: "Trace"}


def _safe(func, default):
    try:
        return func()
    except Exception:  # noqa: BLE001 - every probe is optional
        log.exception("Detail probe failed: %s", getattr(func, "__name__", func))
        return default


def _clean(value) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


# ---------------------------------------------------------------------------
# CPU
# ---------------------------------------------------------------------------
def codename(vendor: str, family: int, model: int) -> tuple[str, str, str]:
    if "AMD" in vendor.upper():
        for fam, low, high, name, arch, process in _AMD_CODENAMES:
            if fam == family and low <= model <= high:
                return name, arch, process
    elif family == 6 and model in _INTEL_CODENAMES:
        name, process = _INTEL_CODENAMES[model]
        return name, name, process
    return "", "", ""


def read_caches() -> list[dict]:
    """Per-level cache description from GetLogicalProcessorInformationEx (RelationCache)."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    length = wintypes.DWORD(0)
    kernel32.GetLogicalProcessorInformationEx(2, None, ctypes.byref(length))
    buffer = ctypes.create_string_buffer(length.value)
    if not kernel32.GetLogicalProcessorInformationEx(2, buffer, ctypes.byref(length)):
        return []
    raw, offset, found = buffer.raw, 0, {}
    while offset < length.value:
        relationship, size = struct.unpack_from("<II", raw, offset)
        if relationship == 2:
            level, associativity, line, cache_size, cache_type = struct.unpack_from("<BBHII", raw, offset + 8)
            key = (level, cache_type, cache_size, associativity, line)
            found[key] = found.get(key, 0) + 1
        offset += size or 1
    caches = []
    for (level, cache_type, cache_size, associativity, line), count in sorted(found.items()):
        caches.append({
            "level": level, "type": _CACHE_TYPES.get(cache_type, "?"), "size_kb": cache_size // 1024,
            "count": count, "ways": associativity, "line": line,
        })
    return caches


def cpu_details(conn) -> dict:
    proc = conn.Win32_Processor()[0]
    caption = _clean(proc.Caption)
    match = re.search(r"Family (\d+) Model (\d+) Stepping (\d+)", caption)
    family, model, stepping = (int(g) for g in match.groups()) if match else (0, 0, 0)
    flags: list[str] = []
    try:
        import cpuinfo

        info = cpuinfo.get_cpu_info()
        available = set(info.get("flags", []))
        flags = [label for flag, label in _FLAG_NAMES if flag in available]
        family = info.get("family", family) or family
        model = info.get("model", model) or model
        stepping = info.get("stepping", stepping) or stepping
    except Exception:  # noqa: BLE001
        log.exception("CPUID read failed")
    vendor = _clean(proc.Manufacturer)
    code, arch, process = codename(vendor, family, model)
    return {
        "name": _clean(proc.Name),
        "vendor": "AMD" if "AMD" in vendor.upper() else "Intel" if "INTEL" in vendor.upper() else vendor,
        "codename": code,
        "microarchitecture": arch,
        "technology": process,
        "socket": _clean(proc.SocketDesignation),
        "family": family,
        "model": model,
        "stepping": stepping,
        "cpuid": f"{family:X}.{model:X}.{stepping:X}" if family else "",
        "cores": int(proc.NumberOfCores or 0),
        "threads": int(proc.NumberOfLogicalProcessors or 0),
        "base_mhz": int(proc.MaxClockSpeed or 0),
        "bus_mhz": int(proc.ExtClock or 0),
        "virtualization": bool(getattr(proc, "VirtualizationFirmwareEnabled", False)),
        "instructions": flags,
        "caches": _safe(read_caches, []),
    }


# ---------------------------------------------------------------------------
# Mainboard
# ---------------------------------------------------------------------------
def board_details(conn) -> dict:
    board = conn.Win32_BaseBoard()[0]
    bios = conn.Win32_BIOS()[0]
    system = conn.Win32_ComputerSystem()[0]
    chipset_vendor, southbridge = "", ""
    for device in conn.query("SELECT Name, DeviceID FROM Win32_PnPEntity WHERE Name LIKE '%SMBus%'"):
        match = re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4}).*?REV_([0-9A-F]{2})", str(device.DeviceID).upper())
        if match:
            chipset_vendor = PCI_VENDOR_NAMES.get(match.group(1), match.group(1))
            southbridge = f"{_clean(device.Name)} (PCI {match.group(1)}:{match.group(2)}, rev. {match.group(3)})"
            break
    release = str(bios.ReleaseDate or "")
    return {
        "manufacturer": _clean(board.Manufacturer),
        "model": _clean(board.Product),
        "version": _clean(board.Version),
        "system_model": _clean(system.Model),
        "chipset_vendor": chipset_vendor,
        "southbridge": southbridge,
        "bios_brand": _clean(bios.Manufacturer),
        "bios_version": _clean(bios.SMBIOSBIOSVersion),
        "bios_date": f"{release[0:4]}-{release[4:6]}-{release[6:8]}" if len(release) >= 8 else "",
        "smbios": f"{bios.SMBIOSMajorVersion}.{bios.SMBIOSMinorVersion}" if bios.SMBIOSMajorVersion else "",
    }


# ---------------------------------------------------------------------------
# Memory / SPD (SMBIOS view)
# ---------------------------------------------------------------------------
_FORM_FACTORS = {8: "DIMM", 12: "SO-DIMM", 13: "SO-DIMM"}
_PART_TIMING = re.compile(r"(\d{2,4})\s?C(\d{2})(?!\d)", re.I)


def timings_from_part(part: str) -> dict:
    """Best-effort speed / CAS latency from a module part number (e.g. KF3600C17 -> 3600 MT/s, CL17)."""
    match = _PART_TIMING.search(part.replace("-", ""))
    if not match:
        return {}
    speed = int(match.group(1))
    if speed < 100:  # Crucial style "36C16" means 3600
        speed *= 100
    return {"speed": speed, "cl": int(match.group(2))} if 1600 <= speed <= 9000 else {}


def memory_modules(conn) -> list[dict]:
    modules = []
    for stick in conn.Win32_PhysicalMemory():
        part = _clean(stick.PartNumber)
        modules.append({
            "slot": " / ".join(filter(None, [_clean(stick.BankLabel), _clean(stick.DeviceLocator)])),
            "bank": _clean(stick.BankLabel),
            "manufacturer": _clean(stick.Manufacturer),
            "part_number": part,
            "serial": _clean(stick.SerialNumber),
            "size_gb": int(stick.Capacity or 0) / 1024 ** 3,
            "speed": int(stick.Speed or 0),
            "configured": int(getattr(stick, "ConfiguredClockSpeed", 0) or 0),
            "voltage_mv": int(getattr(stick, "ConfiguredVoltage", 0) or 0),
            "max_voltage_mv": int(getattr(stick, "MaxVoltage", 0) or 0),
            "data_width": int(stick.DataWidth or 0),
            "form_factor": _FORM_FACTORS.get(int(stick.FormFactor or 0), ""),
            "part_timings": timings_from_part(part),
        })
    return modules


def channel_count(modules: list[dict]) -> int:
    """Channels populated, from SMBIOS bank labels such as 'P0 CHANNEL A'."""
    channels = {re.search(r"CHANNEL\s*([A-H])", m["bank"].upper()).group(1) for m in modules if re.search(r"CHANNEL\s*([A-H])", m["bank"].upper())}
    if channels:
        return len(channels)
    return min(2, len(modules))


# ---------------------------------------------------------------------------
# Graphics
# ---------------------------------------------------------------------------
_NVSMI_FIELDS = [
    "name", "vbios_version", "clocks.gr", "clocks.max.gr", "clocks.mem", "clocks.max.mem", "power.draw",
    "power.limit", "power.default_limit", "power.max_limit", "temperature.gpu", "fan.speed", "utilization.gpu",
    "memory.used", "memory.total", "pcie.link.gen.current", "pcie.link.gen.max", "pcie.link.width.current",
    "pcie.link.width.max",
]


def nvidia_smi_path() -> str | None:
    return shutil.which("nvidia-smi") or (r"C:\Windows\System32\nvidia-smi.exe" if shutil.which(r"C:\Windows\System32\nvidia-smi.exe") else None)


def nvidia_smi_query() -> list[dict]:
    """Live NVIDIA data (one dict per GPU); empty when nvidia-smi is not available."""
    exe = nvidia_smi_path()
    if not exe:
        return []
    result = subprocess.run(
        [exe, f"--query-gpu={','.join(_NVSMI_FIELDS)}", "--format=csv,noheader,nounits"],
        capture_output=True, text=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    gpus = []
    for line in result.stdout.strip().splitlines():
        values = [v.strip() for v in line.split(",")]
        if len(values) == len(_NVSMI_FIELDS):
            gpus.append({k: (None if v in ("[N/A]", "N/A", "[Not Supported]") else v) for k, v in zip(_NVSMI_FIELDS, values, strict=False)})
    return gpus


def gpu_details(conn) -> list[dict]:
    gpus = []
    for adapter in conn.Win32_VideoController():
        pnp = str(adapter.PNPDeviceID or "").upper()
        if not pnp.startswith("PCI\\"):
            continue
        ids = re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})&SUBSYS_([0-9A-F]{4})([0-9A-F]{4})&REV_([0-9A-F]{2})", pnp)
        vendor_id, device_id, sub_device, sub_vendor, revision = ids.groups() if ids else ("", "", "", "", "")
        gpus.append({
            "name": _clean(adapter.Name),
            "vendor": PCI_VENDOR_NAMES.get(vendor_id, vendor_id),
            "board_vendor": PCI_VENDOR_NAMES.get(sub_vendor, f"0x{sub_vendor}") if sub_vendor else "",
            "device_id": f"{vendor_id}:{device_id}" if vendor_id else "",
            "subsystem": f"{sub_vendor}:{sub_device}" if sub_vendor else "",
            "revision": revision,
            "driver_version": _clean(adapter.DriverVersion),
            "video_processor": _clean(adapter.VideoProcessor),
            "pnp": pnp,
        })
    live = _safe(nvidia_smi_query, [])
    nvidia = [g for g in gpus if g["vendor"] == "NVIDIA"]
    for gpu, data in zip(nvidia, live, strict=False):
        gpu["nvidia"] = data
    from . import gpu_probe

    _safe(lambda: gpu_probe.enrich(gpus), None)
    return gpus


# ---------------------------------------------------------------------------
# Live CPU clock (performance counter, same method as Task Manager)
# ---------------------------------------------------------------------------
class CpuClockMonitor:
    def __init__(self) -> None:
        self.query = self.counter = None
        try:
            import win32pdh

            self._pdh = win32pdh
            self.query = win32pdh.OpenQuery()
            self.counter = win32pdh.AddEnglishCounter(self.query, r"\Processor Information(_Total)\% Processor Performance")
            win32pdh.CollectQueryData(self.query)
        except Exception:  # noqa: BLE001
            log.warning("Processor performance counter unavailable")

    def percent(self) -> float | None:
        if not self.query:
            return None
        try:
            self._pdh.CollectQueryData(self.query)
            return float(self._pdh.GetFormattedCounterValue(self.counter, self._pdh.PDH_FMT_DOUBLE)[1])
        except Exception:  # noqa: BLE001
            return None


def collect(conn) -> dict:
    """All driverless details; every part fails independently."""
    modules = _safe(lambda: memory_modules(conn), [])
    return {
        "cpu": _safe(lambda: cpu_details(conn), {}),
        "board": _safe(lambda: board_details(conn), {}),
        "modules": modules,
        "channels": channel_count(modules) if modules else 0,
        "gpus": _safe(lambda: gpu_details(conn), []),
    }
