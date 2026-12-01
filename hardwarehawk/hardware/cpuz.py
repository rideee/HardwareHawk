"""Optional CPU-Z integration for data that needs a kernel driver (memory timings, SPD, voltages).

* HardwareHawk never asks for administrator rights on its own. Only when the user presses
  "Read exact data", CPU-Z is started with the `runas` verb, Windows shows the UAC prompt,
  CPU-Z writes a text report (`-txt`) and exits.
* If CPU-Z is not installed, the official portable ZIP can be downloaded from cpuid.com -
  only after the user agrees. The executable's Authenticode signature must be valid and
  issued to CPUID, otherwise it is deleted and never started.
* The downloaded copy lives in %APPDATA%/HardwareHawk/tools/cpu-z and can be updated or removed.

CPU-Z is freeware by CPUID ("you can freely use it and distribute it" - CPU-Z EULA).
"""

from __future__ import annotations

import ctypes
import datetime as dt
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import zipfile
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from ..paths import user_data_dir
from ..upgrade.sources import USER_AGENT, fetch

log = logging.getLogger(__name__)

PAGE_URL = "https://www.cpuid.com/softwares/cpu-z.html"
DOWNLOAD_URL = "https://download.cpuid.com/cpu-z/cpu-z_{version}-en.zip"
EULA_URL = "https://www.cpuid.com/softwares/cpu-z.html#eula"
INSTALLED_PATHS = [
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "CPUID" / "CPU-Z" / "cpuz.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "CPUID" / "CPU-Z" / "cpuz.exe",
]
ERROR_CANCELLED = 1223


class CpuzError(RuntimeError):
    pass


class UacCancelled(CpuzError):
    pass


# ---------------------------------------------------------------------------
# Locating / versions
# ---------------------------------------------------------------------------
def tools_dir() -> Path:
    return user_data_dir() / "tools" / "cpu-z"


def portable_exe() -> Path | None:
    exe = tools_dir() / "cpuz_x64.exe"
    return exe if exe.exists() else None


def installed_exe() -> Path | None:
    return next((p for p in INSTALLED_PATHS if p.exists()), None)


def active_exe() -> Path | None:
    """The downloaded copy (kept up to date by HardwareHawk) wins over a system installation."""
    return portable_exe() or installed_exe()


def file_version(path: Path | None) -> str:
    if not path:
        return ""
    try:
        import win32api

        info = win32api.GetFileVersionInfo(str(path), "\\")
        ms, ls = info["FileVersionMS"], info["FileVersionLS"]
        # CPUID stores version 2.16 as 2.1.6.0 and 3.02 as 3.0.2.0 - rebuild the public number.
        major, minor, patch = ms >> 16, ms & 0xFFFF, ls >> 16
        return f"{major}.{minor}{patch}"
    except Exception:  # noqa: BLE001
        return ""


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in re.findall(r"\d+", version))


def is_newer(candidate: str, current: str) -> bool:
    return bool(candidate) and (not current or _version_key(candidate) > _version_key(current))


def latest_version() -> tuple[str, str]:
    """(version, zip url) of the newest generic English portable build on cpuid.com."""
    page = fetch(PAGE_URL, timeout=15)
    versions = set(re.findall(r"cpu-z_(\d+\.\d+(?:\.\d+)?)-en\.zip", page))
    if not versions:
        raise CpuzError("no version found on cpuid.com")
    version = max(versions, key=_version_key)
    return version, DOWNLOAD_URL.format(version=version)


# ---------------------------------------------------------------------------
# Download / verify / remove
# ---------------------------------------------------------------------------
def signature_ok(exe: Path) -> tuple[bool, str]:
    """Authenticode check via PowerShell: status must be Valid and the signer must be CPUID."""
    command = (
        f"$s = Get-AuthenticodeSignature -LiteralPath '{exe}'; "
        "Write-Output ($s.Status.ToString() + '|' + $s.SignerCertificate.Subject)"
    )
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True, text=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    status, _, subject = result.stdout.strip().partition("|")
    return status == "Valid" and "CPUID" in subject.upper(), f"{status} {subject}".strip()


def download(url: str, progress: Callable[[float], None] | None = None) -> str:
    """Download + extract + verify the portable build. Returns the installed version."""
    target = tools_dir()
    staging = Path(tempfile.mkdtemp(prefix="hh_cpuz_"))
    archive = staging / "cpu-z.zip"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response, open(archive, "wb") as handle:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            while chunk := response.read(64 * 1024):
                handle.write(chunk)
                done += len(chunk)
                if progress and total:
                    progress(done / total)
        extracted = staging / "files"
        with zipfile.ZipFile(archive) as zipped:
            for member in zipped.namelist():  # refuse paths escaping the folder
                if member.startswith(("/", "\\")) or ".." in Path(member).parts:
                    raise CpuzError(f"unsafe path in archive: {member}")
            zipped.extractall(extracted)
        exe = extracted / "cpuz_x64.exe"
        if not exe.exists():
            raise CpuzError("cpuz_x64.exe missing in the archive")
        ok, details = signature_ok(exe)
        if not ok:
            raise CpuzError(f"invalid signature: {details}")
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(extracted), str(target))
        return file_version(target / "cpuz_x64.exe")
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def remove_portable() -> None:
    shutil.rmtree(tools_dir(), ignore_errors=True)


# ---------------------------------------------------------------------------
# Elevated report
# ---------------------------------------------------------------------------
class _ShellExecuteInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
        ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
        ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
        ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE),
    ]


def _report_dir() -> Path:
    """A writable folder whose path has no spaces.

    CPU-Z does not accept quotes in `-txt=` (it silently writes nothing), so the path must be
    usable unquoted: the temp folder, its 8.3 short form, or the public documents folder.
    """
    temp = tempfile.gettempdir()
    if " " not in temp:
        return Path(temp)
    try:
        import win32api

        short = win32api.GetShortPathName(temp)
        if " " not in short:
            return Path(short)
    except Exception:  # noqa: BLE001
        pass
    public = Path(os.environ.get("PUBLIC", "C:/Users/Public")) / "Documents" / "HardwareHawk"
    public.mkdir(parents=True, exist_ok=True)
    return public


def run_elevated_report(exe: Path, timeout_s: int = 120) -> str:
    """Start CPU-Z as administrator (UAC prompt) to write a text report; returns the report text."""
    base = _report_dir() / f"hh_cpuz_{os.getpid()}"
    if " " in str(base):
        raise CpuzError(f"no folder without spaces available for the report: {base}")
    report = base.with_suffix(".txt")
    report.unlink(missing_ok=True)
    info = _ShellExecuteInfo()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = str(exe)
    info.lpParameters = f"-txt={base}"  # must NOT be quoted, see _report_dir()
    info.lpDirectory = str(exe.parent)
    info.nShow = 0  # SW_HIDE
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        error = ctypes.get_last_error()
        if error == ERROR_CANCELLED:
            raise UacCancelled("UAC prompt was cancelled")
        raise CpuzError(f"could not start CPU-Z (error {error})")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    try:
        if kernel32.WaitForSingleObject(info.hProcess, timeout_s * 1000) != 0:
            raise CpuzError("CPU-Z did not finish in time")
    finally:
        kernel32.CloseHandle(info.hProcess)
    if not report.exists():
        raise CpuzError("CPU-Z did not write a report")
    raw = report.read_bytes()
    report.unlink(missing_ok=True)
    for encoding in ("utf-8", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


# ---------------------------------------------------------------------------
# Report parsing
# ---------------------------------------------------------------------------
def _sections(text: str) -> dict[str, list[str]]:
    """Split the TXT report into sections ('Title' line followed by a dashed line)."""
    lines = text.replace("\r\n", "\n").split("\n")
    sections: dict[str, list[str]] = {}
    current = "header"
    for index, line in enumerate(lines):
        if index + 1 < len(lines) and lines[index + 1].startswith("-----") and line.strip() and not line.startswith("\t"):
            current = line.strip()
            sections.setdefault(current, [])
            continue
        if not line.startswith("-----"):
            sections.setdefault(current, []).append(line)
    return sections


def _pair(line: str) -> tuple[str, str] | None:
    parts = [p.strip() for p in re.split(r"\t+", line.strip()) if p.strip()]
    if len(parts) >= 2:
        return parts[0], " ".join(parts[1:])
    return None


def parse_report(text: str) -> dict:
    sections = _sections(text)
    result: dict = {"memory": {}, "spd": [], "cpu": {}, "chipset": {}}

    for name, lines in sections.items():
        pairs = [p for p in (_pair(line) for line in lines) if p]
        keys = {k for k, _ in pairs}
        if "Memory Frequency" in keys or "Northbridge" in keys or "Southbridge" in keys:
            for key, value in pairs:
                if key in ("Northbridge", "Southbridge", "Graphic Interface", "PCI-E Link Width", "PCI-E Link Speed"):
                    result["chipset"][key] = value
                else:
                    result["memory"][key] = value
        if name.startswith("Processors Information"):
            for key, value in pairs:
                if re.search(r"voltage|multiplier|bus|tdp|power|stepping|revision|speed|frequency", key, re.I) and not key.startswith("Clock Speed"):
                    result["cpu"][key] = value
        if name.startswith("Memory SPD"):
            module: dict | None = None
            for line in lines:
                pair = _pair(line)
                if not pair:
                    continue
                key, value = pair
                if key.startswith("DIMM #"):
                    module = {"dimm": value, "fields": {}, "timings": []}
                    result["spd"].append(module)
                elif module is not None:
                    if re.match(r"(JEDEC|XMP|EXPO|AMP|EPP)\s*#\d+", key):
                        module["timings"].append((key, value))
                    elif not key.lower().endswith("timings table"):
                        module["fields"].setdefault(key, value)
    return clean_reading(result)


def top_timings(timings: list) -> list[tuple[str, str]]:
    """Highest-frequency entry of each table (JEDEC, XMP-1, XMP-2, EXPO-1 ...) - tables are ordered by speed."""
    best: dict[str, str] = {}
    for key, value in timings:
        best[key.split("#")[0].strip()] = value
    return list(best.items())


_HEX_OFFSET = re.compile(r"^[0-9A-F]{2,3}$")
_CPU_POWER_KEEP = re.compile(r"package|ppt|cores\)", re.I)


def clean_reading(result: dict) -> dict:
    """Tidy a parsed report (also applied to readings saved by older versions).

    * the raw SPD hex dumps at the end of the report are not modules,
    * a module can carry two XMP / EXPO profiles whose tables both start at "#1" - number them,
    * per-core power and PCI bus lines are noise on the processor tab.
    """
    modules = []
    for module in result.get("spd", []):
        fields = module.get("fields", {})
        if fields and all(_HEX_OFFSET.match(key) for key in fields):
            continue
        profile: dict[str, int] = {}
        seen: set[str] = set()
        timings = []
        for key, value in module.get("timings", []):
            kind, _, number = key.partition("#")
            kind = re.sub(r"[-\s]\d+$", "", kind.strip())
            if kind in ("XMP", "EXPO"):
                if f"{kind}#{number}" in seen:
                    profile[kind] = profile.get(kind, 1) + 1
                    seen = {s for s in seen if not s.startswith(kind)}
                seen.add(f"{kind}#{number}")
                key = f"{kind}-{profile.get(kind, 1)} #{number.strip()}"
            timings.append((key, value))
        modules.append({**module, "timings": timings})
    result["spd"] = modules
    result["cpu"] = {
        key: value for key, value in result.get("cpu", {}).items()
        if not key.startswith("Secondary") and (not key.startswith("Power") or _CPU_POWER_KEEP.search(value))
    }
    return result


# ---------------------------------------------------------------------------
# Cached last reading
# ---------------------------------------------------------------------------
def _cache_file() -> Path:
    return user_data_dir() / "cpuz_last.json"


def save_reading(data: dict) -> dict:
    data = {**data, "read_at": dt.datetime.now().isoformat(timespec="seconds")}
    _cache_file().write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return data


def load_reading() -> dict | None:
    try:
        return clean_reading(json.loads(_cache_file().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
