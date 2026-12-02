"""Graphics card specification database (chip, units, memory, process, clocks).

Static facts that no driver API reports - code name, ROPs / TMUs, die size, transistor count,
launch date, reference clocks - are collected from public sources and stored locally:

* pci.ids (https://pci-ids.ucw.cz, BSD-3 / GPL) maps a PCI device ID to the chip name,
  e.g. 10de:2786 -> "AD104 [GeForce RTX 4070]".
* Wikipedia lists of NVIDIA / AMD / Intel GPUs provide per-model specifications.

The file is rebuilt together with the benchmark database ("Rebuild database") and stored in
%APPDATA%/HardwareHawk/gpu_specs.json; a bundled copy is used until then.
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import logging
import re
import urllib.request
from html.parser import HTMLParser
from typing import Callable

from .. import __version__
from ..paths import resource, user_data_dir

log = logging.getLogger(__name__)

LOCAL_FILE = "gpu_specs.json"
PCI_IDS_URL = "https://pci-ids.ucw.cz/v2.2/pci.ids"
WIKI_URL = "https://en.wikipedia.org/api/rest_v1/page/html/{title}"
WIKI_PAGES = {
    "NVIDIA": "List_of_Nvidia_graphics_processing_units",
    "AMD": "List_of_AMD_graphics_processing_units",
    "Intel": "List_of_Intel_graphics_processing_units",
}
# Wikimedia asks automated clients to identify themselves instead of posing as a browser.
WIKI_USER_AGENT = f"HardwareHawk/{__version__} (open-source PC hardware information app) Python-urllib"
GPU_VENDORS = {"10de": "NVIDIA", "1002": "AMD", "8086": "Intel"}
MIN_YEAR = 2012  # unified-shader era (Kepler / GCN / Xe); older tables use other core layouts


def fetch_text(url: str, user_agent: str = WIKI_USER_AGENT, timeout: float = 60.0) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            data = gzip.decompress(data)
    return data.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# pci.ids
# ---------------------------------------------------------------------------
def parse_pci_ids(text: str) -> dict[str, str]:
    """{"10de:2786": "AD104 [GeForce RTX 4070]"} for graphics devices of the three GPU vendors."""
    result: dict[str, str] = {}
    vendor = ""
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        if not line.startswith("\t"):
            vendor = line[:4].lower() if line[:4].lower() in GPU_VENDORS else ""
            if line.startswith("C "):
                break  # device classes follow the vendor list
            continue
        if not vendor or line.startswith("\t\t"):
            continue
        device, _, name = line.strip().partition(" ")
        name = name.strip()
        if "[" not in name or re.search(r"audio|usb|serial bus|bridge|controller|xhci|i2c|smbus|sata|ethernet", name, re.I):
            continue
        result[f"{vendor}:{device.lower()}"] = name
    return result


def chip_from_pci_name(name: str) -> str:
    """'AD104 [GeForce RTX 4070]' -> 'AD104'; 'Navi 32 [Radeon RX 7800 XT]' -> 'Navi 32'."""
    chip = name.split("[", 1)[0].strip()
    chip = re.sub(r"\s+(GL|XL|XT|XTX|PRO|LE)$", "", chip)
    return chip if len(chip) <= 24 else ""


# ---------------------------------------------------------------------------
# Wikipedia tables
# ---------------------------------------------------------------------------
class _TableParser(HTMLParser):
    """Collects every <table> as rows of cells {text, rowspan, colspan, header}."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[dict]]] = []
        self._stack: list[list[list[dict]]] = []
        self._cell: dict | None = None
        self._skip = 0
        self._sup = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "table":
            self._stack.append([])
            return
        if not self._stack:
            return
        if tag == "tr":
            self._stack[-1].append([])
        elif tag in ("td", "th") and self._stack[-1]:
            def span(name: str) -> int:
                digits = re.sub(r"\D", "", attributes.get(name) or "1")
                return max(1, min(int(digits or 1), 60))

            self._cell = {"text": "", "rs": span("rowspan"), "cs": span("colspan"), "th": tag == "th"}
        elif self._cell is not None:
            if tag == "style" or (tag == "sup" and "reference" in (attributes.get("class") or "")):
                self._skip += 1
            elif tag == "sup":
                self._cell["text"] += "^"  # exponent marker: "28.1×10^9"
            elif tag == "br":
                self._cell["text"] += " "

    def handle_endtag(self, tag):
        if tag == "table" and self._stack:
            self.tables.append(self._stack.pop())
        elif tag in ("td", "th") and self._cell is not None and self._stack and self._stack[-1]:
            self._cell["text"] = " ".join(self._cell["text"].replace("\xa0", " ").split())
            self._stack[-1][-1].append(self._cell)
            self._cell = None
        elif tag in ("style", "sup") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._cell is not None and not self._skip:
            self._cell["text"] += data


def _expand(rows: list[list[dict]]) -> list[list[tuple[str, bool]]]:
    """Resolve rowspan / colspan into a rectangular grid of (text, is_header)."""
    grid: list[list[tuple[str, bool]]] = []
    pending: dict[int, tuple[str, int, bool]] = {}
    for row in rows:
        line: list[tuple[str, bool]] = []
        column, cells = 0, list(row)
        while cells or pending.get(column):
            carried = pending.get(column)
            if carried:
                text, left, header = carried
                line.append((text, header))
                pending[column] = (text, left - 1, header) if left > 1 else None  # type: ignore[assignment]
                column += 1
                continue
            cell = cells.pop(0)
            for _ in range(cell["cs"]):
                line.append((cell["text"], cell["th"]))
                if cell["rs"] > 1:
                    pending[column] = (cell["text"], cell["rs"] - 1, cell["th"])
                column += 1
        grid.append(line)
    return grid


def _num(text: str) -> float | None:
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text or "")  # "1,792" -> "1792"
    match = re.search(r"\d+(?:[.,]\d+)?", text or "")
    return float(match.group().replace(",", ".")) if match else None


def _ints(text: str) -> list[int]:
    return [int(x) for x in re.findall(r"\d+", text or "")]


def _year(text: str) -> int | None:
    match = re.search(r"\b(19|20)\d{2}\b", text or "")
    return int(match.group()) if match else None


_MEM_TYPE = re.compile(r"\b(GDDR\d[XW]?|HBM\d?E?|LPDDR\d[XY]?|DDR\d|eDRAM)\b", re.I)
_PROCESS = re.compile(r"\b(TSMC|Samsung|GlobalFoundries|GloFo|GF|Intel|UMC)\s*([A-Z]*\d+[A-Z+]*(?:\s?nm)?)", re.I)
_ARCH = re.compile(r"\b(RDNA\s?\d(?:\.\d)?|GCN\s?\d(?:\.\d)?|Vega|Polaris|Xe(?:2|3)?(?:-HPG|-LPG|-HPC)?|Alchemist|Battlemage)\b", re.I)
_NV_CHIP = re.compile(r"\b((?:G[KMPVAB]|TU|AD|GH)\d{3}[A-Z]?)(?![a-z])")
_AMD_CHIP = re.compile(r"\b(Navi\s?\d{2}|Vega\s?\d{1,2}|Polaris\s?\d{2}|Ellesmere|Baffin|Lexa|Fiji|Tonga|Hawaii|Tahiti|Pitcairn|Cape Verde|Bonaire|Antigua|Grenada|Trinidad|Tobago|Curacao)\b", re.I)
_INTEL_CHIP = re.compile(r"\b(BMG-G\d{2}|ACM-G\d{2}|DG\d(?:-\d+)?)\b", re.I)


def _column_roles(top: list[str], sub: list[str]) -> dict[str, int]:
    """Map semantic fields to column indexes using the (two-level) header text."""
    roles: dict[str, int] = {}
    for index, (upper, lower) in enumerate(zip(top, sub, strict=False)):
        both = f"{upper} | {lower}".lower()
        low = lower.lower()

        def put(role: str) -> None:
            roles.setdefault(role, index)

        if index == 0 or re.search(r"^model|branding", low):
            put("model")
        if re.search(r"branding and model", both) and index == 1:
            roles["model2"] = index
        if "launch" in both or "release date" in both:
            put("launch")
        if "code name" in both or "codename" in both:
            put("codename")
        if "transistor" in both:
            put("transistors")
        if "die size" in both:
            put("die")
        if re.search(r"\bprocess\b|\bfab\b|architecture & fab", both):
            put("process")
        if "bus interface" in both or "businterface" in both:
            put("bus_interface")
        if "core config" in both or (low == "config" and "core" in upper.lower()):
            put("config")
        if re.search(r"base\s*(core|clock)?\s*\(?mhz|^base", low) or re.search(r"base boost", low):
            put("base")
        if re.search(r"boost core|^boost", low):
            put("boost")
        if re.search(r"core clock|clock rate \(mhz\)|clock \(mhz\)", both) and "memory" not in low:
            put("core_clock")
        if "memory" in upper.lower() or "memory configuration" in upper.lower():
            if re.search(r"bus type|^type|dram type", low):
                put("mem_type")
            if "bus width" in low:
                put("bus_width")
            if "bus type & width" in low:
                put("mem_type")
                put("bus_width")
            if "bandwidth" in low:
                put("bandwidth")
        if "tdp" in both or "tbp" in both:
            put("tdp")
        if re.search(r"l2", low) and "cache" in both:
            put("l2")
    return roles


def _clean_model(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\[.*?\]|\*", "", text)).strip(" ,")


def _codename(vendor: str, *texts: str) -> str:
    pattern = {"NVIDIA": _NV_CHIP, "AMD": _AMD_CHIP, "Intel": _INTEL_CHIP}[vendor]
    for text in texts:
        match = pattern.search(text or "")
        if match:
            return re.sub(r"\s+", " ", match.group(1)).replace("Navi", "Navi ").replace("  ", " ").strip()
    return ""


def _transistors(text: str, header: str) -> float | None:
    """Transistor count in billions."""
    if not text:
        return None
    exponent = re.search(r"([\d.]+)\s*[×x]\s*10\s*\^?\s*(\d+)", text)
    if exponent:
        return float(exponent.group(1)) * 10 ** int(exponent.group(2)) / 1e9
    value = _num(text)
    if value is None:
        return None
    if "million" in header.lower() or value > 500:
        return value / 1000
    return value


def parse_wikipedia(page: str, vendor: str) -> list[dict]:
    parser = _TableParser()
    parser.feed(page)
    entries: list[dict] = []
    for table in parser.tables:
        grid = _expand(table)
        header_count = 0
        for row in grid[:4]:
            if not row or sum(1 for _, th in row if th) < len(row) * 0.6:
                break
            header_count += 1
        headers = [row for row in grid[:header_count] if any(text for text, _ in row)]
        if not headers:
            continue
        top = [text for text, _ in headers[0]]
        sub = [text for text, _ in headers[-1]]
        roles = _column_roles(top, sub)
        if "config" not in roles or "model" not in roles:
            continue
        for row in grid[header_count:]:
            if not row or len(row) < len(sub) * 0.6 or all(th for _, th in row):
                continue
            cells = [text for text, _ in row]

            def get(role: str) -> str:
                index = roles.get(role)
                return cells[index] if index is not None and index < len(cells) else ""

            model = get("model")
            if roles.get("model2") is not None:
                model = f"{model} {get('model2')}"
            model = _clean_model(model)
            if vendor == "Intel":
                model = re.sub(r"^Arc\s+\d\s+", "Arc ", model)  # "Arc 7 A770 16GB" -> "Arc A770 16GB"
            year = _year(get("launch")) or _year(model)
            config = re.search(r"(\d+)\s*:\s*(\d+)\s*:\s*(\d+)", get("config"))
            if not model or not config or not year or year < MIN_YEAR:
                continue
            shaders, tmus, rops = (int(x) for x in config.groups())
            entry: dict = {
                "vendor": vendor,
                "model": model,
                "launch": get("launch").split("$")[0].strip(),
                "year": year,
                "codename": _codename(vendor, get("codename"), model),
                "shaders": shaders, "tmus": tmus, "rops": rops,
            }
            if vendor == "Intel":
                xe = re.search(r"(\d+)\s*Xe", get("config"))
                if xe:
                    entry["xe_cores"] = int(xe.group(1))
            if vendor == "AMD":
                cu = re.search(r"(\d+)\s*CU", get("config"))
                if cu:
                    entry["compute_units"] = int(cu.group(1))
            transistors = _transistors(get("transistors"), sub[roles["transistors"]] if "transistors" in roles else "")
            if transistors:
                entry["transistors_b"] = round(transistors, 2)
            die = re.search(r"(\d+(?:\.\d+)?)\s*mm", get("die") or get("transistors"))
            if die or _num(get("die")):
                entry["die_mm2"] = float(die.group(1)) if die else _num(get("die"))
            process = _PROCESS.search(get("process"))
            if process:
                entry["process"] = f"{process.group(1).replace('GloFo', 'GlobalFoundries').replace('GF', 'GlobalFoundries')} {process.group(2)}".strip()
            elif re.search(r"\d+\s*nm", get("process")):
                entry["process"] = re.search(r"\d+\s*nm", get("process")).group().replace(" ", " ")
            arch = _ARCH.search(get("process") + " " + get("codename"))
            if arch:
                entry["architecture"] = arch.group(1)
            bus = get("bus_interface").replace("×", "x").replace("�", "x")
            if bus:
                entry["bus_interface"] = re.sub(r"\s+", " ", bus)
            clocks = _clock_pair(get("base"), get("boost"), get("core_clock"))
            entry.update(clocks)
            mem_text = get("mem_type")
            mem = _MEM_TYPE.search(mem_text)
            if mem:
                entry["mem_type"] = mem.group(1).upper().replace("GDDR6X", "GDDR6X")
            width = re.search(r"(\d{2,4})\s*-?\s*bit", get("bus_width") or mem_text, re.I)
            width_value = int(width.group(1)) if width else (_ints(get("bus_width"))[:1] or [None])[0]
            if width_value and 16 <= width_value <= 8192:
                entry["bus_width"] = width_value
            bandwidth = _num(get("bandwidth"))
            if bandwidth:
                entry["bandwidth_gbs"] = bandwidth
            tdp = _num(get("tdp"))
            if tdp and tdp < 1500 and not re.search(r"\d\s*[-–]\s*\d", get("tdp")):
                entry["tdp_w"] = int(tdp)
            entries.append(entry)
    return entries


def _clock_pair(base: str, boost: str, combined: str) -> dict:
    """Reference clocks in MHz; ranges (mobile parts) are skipped."""
    result: dict = {}
    if base and "-" not in base and "–" not in base:
        numbers = _ints(base)
        if numbers:
            result["base_mhz"] = numbers[0]
            if len(numbers) > 1 and not boost:
                result["boost_mhz"] = numbers[1]  # "1920 (2475)"
    if boost and "-" not in boost and "–" not in boost and _ints(boost):
        result["boost_mhz"] = _ints(boost)[0]
    if not result and combined and "-" not in combined and "–" not in combined:
        numbers = [n for n in _ints(combined) if 100 <= n <= 5000]
        if numbers:
            result["base_mhz"] = numbers[0]
            if len(numbers) > 1:
                result["boost_mhz"] = numbers[-1]
    return result


def _fill_process(entries: list[dict]) -> None:
    """Some tables omit the process column - inherit it from another table listing the same chip."""
    by_chip: dict[str, str] = {}
    by_family: dict[str, str] = {}
    for entry in entries:
        if entry.get("process") and entry.get("codename"):
            by_chip.setdefault(entry["codename"], entry["process"])
            by_family.setdefault(_family(entry["codename"]), entry["process"])
    for entry in entries:
        if not entry.get("process") and entry.get("codename"):
            process = by_chip.get(entry["codename"]) or by_family.get(_family(entry["codename"]))
            if process:
                entry["process"] = process
        if not entry.get("architecture") and entry.get("codename"):
            family = _family(entry["codename"])
            arch = ARCHITECTURES.get(family) or ARCHITECTURES.get(family[:4])
            if arch:
                entry["architecture"] = arch


# Chip family -> architecture (NVIDIA and Intel tables have no architecture column).
ARCHITECTURES = {
    "GK": "Kepler", "GM": "Maxwell", "GP": "Pascal", "GV": "Volta", "TU": "Turing", "GA": "Ampere",
    "AD": "Ada Lovelace", "GH": "Hopper", "GB": "Blackwell",
    "ACM": "Xe-HPG (Alchemist)", "BMG": "Xe2-HPG (Battlemage)", "DG": "Xe",
    "Navi 1": "RDNA", "Navi 2": "RDNA 2", "Navi 3": "RDNA 3", "Navi 4": "RDNA 4",
}


def _family(chip: str) -> str:
    """'AD104' -> 'AD', 'Navi 32' -> 'Navi 3', 'ACM-G10' -> 'ACM'."""
    if chip.lower().startswith("navi"):
        return chip[:6]
    return re.match(r"[A-Za-z-]+", chip).group().rstrip("-") if re.match(r"[A-Za-z]", chip) else chip


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------
_NAME_NOISE = re.compile(r"\(r\)|\(tm\)|®|™|\bnvidia\b|\bamd\b|\bintel\b|\bgeforce\b|\bradeon\b|\bgraphics\b|\bgpu\b|\bcorporation\b")
_MOBILE = re.compile(r"\b(mobile|laptop|max-?q|notebook)\b|\d+m\b", re.I)


def model_key(name: str) -> str:
    text = re.sub(r"\(.*?\)", " ", name.lower())
    text = _MOBILE.sub(lambda m: " " if not m.group(0)[0].isdigit() else m.group(0)[:-1] + " ", text)
    text = _NAME_NOISE.sub(" ", text)
    text = re.sub(r"\b\d{1,2}\s?gb\b|/", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def is_mobile(name: str) -> bool:
    return bool(_MOBILE.search(name))


class GpuSpecs:
    def __init__(self, data: dict) -> None:
        self.data = data
        self.entries: list[dict] = data.get("gpus", [])
        self.pci: dict[str, str] = data.get("pci", {})
        self._by_key: dict[str, list[dict]] = {}
        for entry in self.entries:
            self._by_key.setdefault(model_key(entry["model"]), []).append(entry)

    @property
    def built_at(self) -> str:
        return self.data.get("built_at", "")

    def pci_name(self, device_id: str) -> str:
        return self.pci.get(device_id.lower(), "")

    def match(self, name: str, device_id: str = "", mem_type: str = "", vram_gb: float | None = None) -> dict | None:
        """Best specification row for a detected adapter (chip and memory type break ties)."""
        key = model_key(name)
        candidates = [e for e in self._by_key.get(key, []) if is_mobile(e["model"]) == is_mobile(name)]
        if not candidates:
            return None
        chip = chip_from_pci_name(self.pci_name(device_id)) if device_id else ""

        def score(entry: dict) -> tuple:
            return (
                bool(chip) and entry.get("codename", "").replace(" ", "").lower() == chip.replace(" ", "").lower(),
                bool(mem_type) and entry.get("mem_type", "").upper() == mem_type.upper(),
                bool(vram_gb) and str(int(vram_gb)) in entry["model"],
                sum(1 for value in entry.values() if value),
            )

        return max(candidates, key=score)


_cache: GpuSpecs | None = None


def load() -> GpuSpecs:
    """Local rebuilt copy, else the bundled one (cached until the next build)."""
    global _cache
    if _cache is not None:
        return _cache
    for path in (user_data_dir() / LOCAL_FILE, resource("data", LOCAL_FILE)):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("gpus"):
                _cache = GpuSpecs(data)
                return _cache
        except (OSError, ValueError):
            continue
    return GpuSpecs({})


def build(step: Callable[[str, float], None] | None = None, fraction: tuple[float, float] = (0.0, 1.0),
          source_log: list[dict] | None = None, save: bool = True) -> GpuSpecs:
    """Download and parse all sources; failed sources keep the data from the previous file."""
    step = step or (lambda _text, _fraction: None)
    previous = load().data
    log_entries = source_log if source_log is not None else []
    start, end = fraction
    entries: list[dict] = []
    pci: dict[str, str] = {}
    jobs = [("pci.ids - PCI device names", PCI_IDS_URL, None)] + [
        (f"Wikipedia - {vendor} GPU specifications", WIKI_URL.format(title=title), vendor) for vendor, title in WIKI_PAGES.items()
    ]
    for index, (label, url, vendor) in enumerate(jobs):
        step(label, start + (end - start) * index / len(jobs))
        try:
            text = fetch_text(url)
            if vendor is None:
                pci = parse_pci_ids(text)
                count = len(pci)
            else:
                rows = parse_wikipedia(text, vendor)
                entries.extend(rows)
                count = len(rows)
            log_entries.append({"name": label, "url": url, "ok": count > 0, "items": count})
        except Exception as error:  # noqa: BLE001 - one source failing must not stop the build
            log.warning("GPU spec source %s failed: %s", url, error)
            log_entries.append({"name": label, "url": url, "ok": False, "items": 0, "error": str(error)[:200]})
            if vendor is None:
                pci = previous.get("pci", {})
            else:
                entries.extend(e for e in previous.get("gpus", []) if e.get("vendor") == vendor)
    _fill_process(entries)
    data = {
        "built_at": dt.datetime.now().isoformat(timespec="seconds"),
        "sources": ["https://pci-ids.ucw.cz", "https://en.wikipedia.org"],
        "gpus": entries,
        "pci": pci,
    }
    specs = GpuSpecs(data)
    if save and entries:
        global _cache
        (user_data_dir() / LOCAL_FILE).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        _cache = specs
    return specs
