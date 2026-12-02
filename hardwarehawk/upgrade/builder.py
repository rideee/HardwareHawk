"""Builds the local benchmark & price database from web sources.

Pipeline
1. Tom's Hardware GPU / CPU hierarchies -> gaming performance (measured FPS, scores, specs).
2. PassMark lists -> scores for hardware Tom's Hardware no longer tests (only used for the
   user's own parts when nothing else knows them).
3. Seed catalog -> metadata (VRAM, PSU, socket, notes) and calibrated fallback indexes.
4. Polish shops (x-kom, Morele, Komputronik, Ceneo) -> lowest current price in PLN and whether a
   product is still sold. Only for the Polish market; elsewhere manufacturer MSRPs are shown.
5. NBP exchange rate -> manufacturer MSRP (USD) converted to PLN incl. 23% VAT, so shop prices can
   be compared with the suggested price.
6. Performance-model constants are fitted to the downloaded measurements.

Scales of the resulting database: GPU index = % of the fastest card at 1440p Ultra,
CPU index = % of the fastest gaming CPU (both from Tom's Hardware).
"""

from __future__ import annotations

import datetime as dt
import logging
import math
import re
import statistics
import threading
import time
import urllib.error
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from . import gpu_specs, sources
from .database import SCHEMA_VERSION, HardwareDatabase, _find, cpu_key, gpu_key, key_matches, normalize, vram_from_name

log = logging.getLogger(__name__)

Progress = Callable[[str, float], None]


class BuildError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def infer_socket(name: str, architecture: str = "") -> str:
    text = f"{name} {architecture}".lower()
    if "zen 5" in text or "zen 4" in text:
        return "AM5"
    if "zen 3" in text or "zen 2" in text or "zen+" in text:
        return "AM4"
    if "arrow lake" in text or re.search(r"ultra [579] 2\d\d", text):
        return "LGA1851"
    if "raptor lake" in text or "alder lake" in text or re.search(r"i[3579][- ]1[234]\d{3}", text):
        return "LGA1700"
    if re.search(r"i[3579][- ]1[01]\d{3}", text):
        return "LGA1200"
    if re.search(r"i[3579][- ][6-9]\d{3}", text):
        return "LGA1151"
    if re.search(r"i[3579][- ][45]\d{3}", text):
        return "LGA1150"
    if re.search(r"i[3579][- ][23]\d{3}", text):
        return "LGA1155"
    match = re.search(r"ryzen [3579] (\d)\d{3}", text)
    if match:
        return "AM5" if match.group(1) in "789" else "AM4"
    return ""


def memory_for_socket(socket: str) -> str:
    return {"AM5": "DDR5", "LGA1851": "DDR5", "LGA1700": "DDR4/DDR5", "LGA1150": "DDR3", "LGA1155": "DDR3"}.get(socket, "DDR4")


def _median_ratio(pairs: list[tuple[float, float]], default: float) -> float:
    ratios = [a / b for a, b in pairs if a and b]
    return statistics.median(ratios) if len(ratios) >= 3 else default


def _soft_min_inverse(total: float, gpu_cap: float, power: float = 4.0) -> float | None:
    """Solve combine(gpu_cap, x) == total for x (the CPU limit)."""
    rest = total ** -power - gpu_cap ** -power
    return rest ** (-1.0 / power) if rest > 0 else None


def _price_sanity(prices: list[float]) -> list[float]:
    """Drop suspicious offers far below the typical price (accessories, typos)."""
    if len(prices) < 3:
        return prices
    median = statistics.median(prices)
    return [p for p in prices if p >= median * 0.6]


# ---------------------------------------------------------------------------
# Builder
# ---------------------------------------------------------------------------
class DatabaseBuilder:
    def __init__(
        self, progress: Progress | None = None, detected_gpus: list[str] | None = None, detected_cpu: str = "", market: str = "PL"
    ) -> None:
        self.progress = progress or (lambda _text, _fraction: None)
        self.detected_gpus = detected_gpus or []
        self.detected_cpu = detected_cpu
        self.market = market  # "PL": Polish shop prices; anything else: manufacturer MSRPs only
        self.seed = HardwareDatabase.load_seed()
        self.source_log: list[dict] = []

    def _step(self, text: str, fraction: float) -> None:
        log.info("DB build: %s", text)
        self.progress(text, fraction)

    def _download(self, label: str, url: str, parser, fraction: float):
        self._step(label, fraction)
        try:
            data = parser(sources.fetch(url))
            count = len(data)
            self.source_log.append({"name": label, "url": url, "ok": count > 0, "items": count})
            return data
        except Exception as error:  # noqa: BLE001 - one source failing must not stop the build
            log.warning("Source %s failed: %s", url, error)
            self.source_log.append({"name": label, "url": url, "ok": False, "items": 0, "error": str(error)[:200]})
            return type(parser(""))()

    # -- main ---------------------------------------------------------------
    def build(self) -> HardwareDatabase:
        th_gpus = self._download("Tom's Hardware - GPU benchmarks hierarchy", sources.TH_GPU_URL, sources.parse_th_gpus, 0.02)
        th_cpus = self._download("Tom's Hardware - CPU benchmarks hierarchy", sources.TH_CPU_URL, sources.parse_th_cpus, 0.10)
        pm_gpus = self._download("PassMark - videocard benchmarks", sources.PASSMARK_GPU_URL, sources.parse_passmark_gpus, 0.18)
        pm_cpus = self._download("PassMark - CPU single-thread benchmarks", sources.PASSMARK_CPU_URL, sources.parse_passmark_cpus, 0.24)
        if not th_gpus and not th_cpus:
            raise BuildError("benchmark sources unreachable")
        # GPU specifications (chip, units, memory) live in their own file - see gpu_specs.py.
        gpu_specs.build(self._step, (0.25, 0.29), self.source_log)

        gpus, gpu_model = self._merge_gpus(th_gpus, pm_gpus)
        cpus, cpu_k = self._merge_cpus(th_cpus, pm_cpus, gpu_model)
        extras = {key: dict(self.seed.get(key, {})) for key in ("platforms", "memory_kits", "storage", "monitor", "monitors")}
        fx = sources.nbp_usd_rate() if self.market == "PL" else None
        if fx:
            self.source_log.append({"name": "NBP - USD/PLN exchange rate", "url": sources.NBP_USD_URL, "ok": True, "items": 1})
        if self.market == "PL":
            self._fetch_prices(gpus, cpus, extras)
        else:
            self._international_availability(gpus, cpus)
        self._apply_msrp(gpus + cpus, fx)

        self._step("Saving database", 0.99)
        data = {
            "schema": SCHEMA_VERSION,
            "origin": "web",
            "built_at": dt.datetime.now().isoformat(timespec="seconds"),
            "sources": self.source_log,
            "model": {**gpu_model, "cpu_k": cpu_k},
            "market": self.market,
            "fx": {"usd_pln": fx[0], "date": fx[1], "vat": sources.VAT_PL} if fx else {},
            "scales": {
                "gpu": "Tom's Hardware GPU hierarchy, 1440p Ultra, fastest card = 100",
                "cpu": "Tom's Hardware CPU hierarchy, 1080p gaming score, fastest CPU = 100",
            },
            "gpus": gpus,
            "cpus": cpus,
            **extras,
        }
        database = HardwareDatabase(data)
        database.save()
        self._step("Done", 1.0)
        return database

    # -- GPUs ---------------------------------------------------------------
    def _merge_gpus(self, th_rows: list[dict], passmark: dict[str, float]) -> tuple[list[dict], dict]:
        seed_gpus = self.seed["gpus"]
        merged: list[dict] = []
        matched_seed: set[str] = set()
        pairs: list[tuple[float, float]] = []
        for row in th_rows:
            vram = vram_from_name(row["name"])
            seed = _find(seed_gpus, row["name"], allow_f_suffix=False, vram_gb=vram)
            if seed and vram and seed.get("vram_gb") and seed["vram_gb"] != vram:
                seed = None  # e.g. an 8 GB row must not inherit the 16 GB model's data
            if seed:
                matched_seed.add(seed["name"])
                pairs.append((row["rel_1440"], seed["index"]))
            entry = {
                "name": row["name"],
                "match": sorted({gpu_key(row["name"]), *(seed or {}).get("match", [])}),
                "index": row["rel_1440"],
                "vram_gb": vram or (seed or {}).get("vram_gb", 0),
                "psu_w": (seed or {}).get("psu_w") or self._psu_estimate(row["rel_1440"]),
                "msrp_usd": row.get("msrp_usd") or 0,
                "price_usd": row.get("msrp_usd") or (seed or {}).get("price_usd", 0),
                "price_pln": 0,
                "available": bool((seed or {}).get("available", False)),
                "perf_source": "th",
                "bench": {k: row.get(k) for k in ("rel_1080", "rel_1440", "rel_4k", "fps_1080", "fps_1440", "fps_4k", "rt_rel_1440", "rt_fps_1440")},
                "notes_en": (seed or {}).get("notes_en", ""),
                "notes_pl": (seed or {}).get("notes_pl", ""),
            }
            merged.append(entry)

        # Seed-only cards (older generations, iGPUs) recalibrated to the Tom's Hardware scale.
        ratio = _median_ratio(pairs, default=0.857)
        for seed in seed_gpus:
            if seed["name"] in matched_seed:
                continue
            merged.append({**seed, "index": round(seed["index"] * ratio, 2), "perf_source": "catalog", "price_source": "catalog"})

        # The user's own GPU, if nothing above knows it: PassMark G3D Mark regression.
        pm_pairs = []
        for row in th_rows:
            score = passmark.get(row["name"]) or passmark.get(re.sub(r"\s*\d+GB$", "", row["name"]))
            if score:
                pm_pairs.append((row["rel_1440"], score))
        pm_ratio = _median_ratio(pm_pairs, default=0.0)
        for detected in self.detected_gpus:
            if _find(merged, detected, allow_f_suffix=False) or not pm_ratio:
                continue
            key = gpu_key(detected)
            score = next((s for n, s in passmark.items() if gpu_key(n) == key), None)
            if score:
                merged.append({
                    "name": detected, "match": [key], "index": round(score * pm_ratio, 2), "vram_gb": 0,
                    "psu_w": 0, "price_usd": 0, "price_pln": 0, "available": False, "perf_source": "passmark",
                    "notes_en": "", "notes_pl": "",
                })

        # Fit the performance model to the measurements.
        top = max(th_rows, key=lambda r: r["rel_1440"], default=None)
        gpu_k = statistics.median([r["fps_1440"] / r["rel_1440"] for r in th_rows if r.get("fps_1440")]) if th_rows else 1.45
        exponents = [
            math.log(r["fps_1440"] / r["fps_4k"]) / math.log(2.25)
            for r in th_rows
            if r.get("fps_1440") and r.get("fps_4k") and 15 < r["rel_1440"] < 80
        ]
        pixel_exp = min(0.95, max(0.6, statistics.median(exponents))) if exponents else 0.8
        model = {"gpu_k": round(gpu_k, 4), "pixel_exp": round(pixel_exp, 4), "top_gpu": top["name"] if top else "",
                 "top_gpu_fps_1080": top.get("fps_1080") if top else None}
        return merged, model

    @staticmethod
    def _psu_estimate(index: float) -> int:
        return 1000 if index > 90 else 850 if index > 70 else 750 if index > 55 else 650 if index > 40 else 550

    # -- CPUs ---------------------------------------------------------------
    def _merge_cpus(self, th_rows: list[dict], passmark: dict[str, float], gpu_model: dict) -> tuple[list[dict], float]:
        seed_cpus = self.seed["cpus"]
        merged: list[dict] = []
        matched_seed: set[str] = set()
        pairs: list[tuple[float, float]] = []
        for row in th_rows:
            seed = _find(seed_cpus, row["name"], allow_f_suffix=True)
            if seed:
                matched_seed.add(seed["name"])
                pairs.append((row["score"], seed["index"]))
            socket = (seed or {}).get("socket") or infer_socket(row["name"], row.get("architecture", ""))
            merged.append({
                "name": row["name"],
                "match": sorted({cpu_key(row["name"]), *(seed or {}).get("match", [])}),
                "index": row["score"],
                "socket": socket,
                "memory": (seed or {}).get("memory") or memory_for_socket(socket),
                "msrp_usd": row.get("msrp_usd") or 0,
                "street_usd": row.get("street_usd") or 0,
                "price_usd": row.get("msrp_usd") or row.get("street_usd") or (seed or {}).get("price_usd", 0),
                "price_pln": 0,
                "available": bool((seed or {}).get("available", False)) or row.get("in_stock_us", False),
                "perf_source": "th",
                "architecture": row.get("architecture", ""),
                "cores": row.get("cores", ""),
                "clocks": row.get("clocks", ""),
                "power": row.get("power", ""),
                "notes_en": (seed or {}).get("notes_en", ""),
                "notes_pl": (seed or {}).get("notes_pl", ""),
            })

        ratio = _median_ratio(pairs, default=0.9)
        for seed in seed_cpus:
            if seed["name"] not in matched_seed:
                merged.append({**seed, "index": round(seed["index"] * ratio, 2), "perf_source": "catalog", "price_source": "catalog"})

        # Unknown user CPU: PassMark single-thread regression (non-X3D chips only, cache skews it).
        if self.detected_cpu and not _find(merged, self.detected_cpu, allow_f_suffix=True):
            pm_pairs = []
            for row in th_rows:
                if "x3d" in row["name"].lower():
                    continue
                score = next((s for n, s in passmark.items() if cpu_key(n) == cpu_key(row["name"])), None)
                if score:
                    pm_pairs.append((row["score"], score))
            pm_ratio = _median_ratio(pm_pairs, default=0.0)
            key = cpu_key(self.detected_cpu)
            score = next((s for n, s in passmark.items() if cpu_key(n) == key), None)
            if pm_ratio and score:
                socket = infer_socket(self.detected_cpu)
                merged.append({
                    "name": self.detected_cpu, "match": [key], "index": round(score * pm_ratio, 2), "socket": socket,
                    "memory": memory_for_socket(socket), "price_usd": 0, "price_pln": 0, "available": False,
                    "perf_source": "passmark", "notes_en": "", "notes_pl": "",
                })

        # CPU constant: Tom's Hardware measures GPUs with its fastest test CPU (9800X3D class), so the
        # top card's 1080p result reveals the CPU frame-rate limit.
        cpu_k = 2.25
        top_fps = gpu_model.get("top_gpu_fps_1080")
        if top_fps:
            gpu_cap = gpu_model["gpu_k"] * 100 / (0.5625 ** gpu_model["pixel_exp"])
            cpu_cap = _soft_min_inverse(top_fps, gpu_cap)
            reference = _find(merged, "Ryzen 7 9800X3D", allow_f_suffix=True)
            if cpu_cap and reference:
                cpu_k = cpu_cap / reference["index"]
        return merged, round(min(3.5, max(1.5, cpu_k)), 4)

    # -- Prices ---------------------------------------------------------------
    def _price_targets(self, gpus: list[dict], cpus: list[dict]) -> list[tuple[str, dict]]:
        """Only parts that could be an upgrade for this PC are priced (fewer shop requests)."""
        gpu_floor = cpu_floor = 0.0
        for detected in self.detected_gpus:
            match = _find(gpus, detected, allow_f_suffix=False)
            if match:
                gpu_floor = max(gpu_floor, match["index"] * 1.1)
        if self.detected_cpu:
            match = _find(cpus, self.detected_cpu, allow_f_suffix=True)
            if match:
                cpu_floor = match["index"] * 1.04
        targets = [("gpu", g) for g in gpus if g["index"] >= gpu_floor and (g["perf_source"] == "th" or g.get("available"))]
        targets += [("cpu", c) for c in cpus if c["index"] >= cpu_floor and (c["perf_source"] == "th" or c.get("available"))]
        return targets

    def _fetch_prices(self, gpus: list[dict], cpus: list[dict], extras: dict) -> None:
        # The category word keeps shop search results on desktop parts (not laptops / prebuilt PCs).
        prefixes = {"gpu": "karta graficzna", "cpu": "procesor"}
        jobs: list[dict] = [
            {"kind": kind, "entry": entry, "query": f"{prefixes[kind]} {entry['name']}"} for kind, entry in self._price_targets(gpus, cpus)
        ]
        for (key, sub), query, required in self._generic_queries(extras):
            jobs.append({"kind": "generic", "key": key, "sub": sub, "query": query, "required": required})
        # (name, search function, homepage, pause between requests in seconds)
        shops = [
            ("x-kom", sources.xkom_search, "https://www.x-kom.pl", 0.8),
            ("Morele", sources.morele_search, "https://www.morele.net", 1.0),
            ("Komputronik", sources.komputronik_search, "https://www.komputronik.pl", 2.5),
            ("Ceneo", sources.ceneo_search, "https://www.ceneo.pl", 1.5),
        ]
        shop_names = ", ".join(name for name, *_ in shops)
        results: dict[int, list[sources.PriceResult]] = defaultdict(list)
        state = {"done": 0}
        lock = threading.Lock()
        total = len(jobs) * len(shops)

        def advance(count: int = 1) -> None:
            with lock:
                state["done"] += count
                done = min(state["done"], total)
                self._step(f"Shop prices ({shop_names}) {done}/{total}", 0.3 + 0.65 * done / total)

        def run_shop(shop: str, search, homepage: str, pause: float) -> dict:
            status = {"name": f"{shop} - shop prices (PLN)", "url": homepage, "ok": False, "items": 0}
            for index, job in enumerate(jobs):
                try:
                    result = search(job["query"])
                    with lock:
                        results[index].append(result)
                    status["items"] += 1
                except (sources.ShopBlocked, urllib.error.HTTPError) as error:
                    if isinstance(error, urllib.error.HTTPError) and error.code not in (403, 429):
                        log.warning("%s search failed for %s: %s", shop, job["query"], error)
                        advance()
                        continue
                    status["error"] = "blocked"  # anti-bot page or firewall: stop asking this shop
                    advance(len(jobs) - index)
                    break
                except Exception as error:  # noqa: BLE001 - single query failures are tolerated
                    log.warning("%s search failed for %s: %s", shop, job["query"], error)
                advance()
                time.sleep(pause)  # be polite: one request per shop at a time, with a pause
            status["ok"] = status["items"] > 0
            return status

        self._step(f"Shop prices ({shop_names}) 0/{total}", 0.3)
        with ThreadPoolExecutor(max_workers=len(shops)) as pool:
            statuses = list(pool.map(lambda shop: run_shop(*shop), shops))
        self.source_log.extend(statuses)
        any_shop = any(status["ok"] for status in statuses)

        for index, job in enumerate(jobs):
            matching = [
                (result, [p for p in result.products if self._product_matches(job, p.name, gpus)])
                for result in results.get(index, [])
            ]
            products = [p for _, items in matching for p in items]
            links = [
                {"shop": result.shop, "url": result.search_url, "min": min((p.price for p in items), default=None)}
                for result, items in matching
            ]
            if job["kind"] == "generic":
                prices = sorted(_price_sanity([p.price for p in products]))
                if not prices:
                    continue
                price = prices[min(1, len(prices) - 1)]  # second cheapest: a realistic, not a one-off, offer
                target = extras[job["key"]][job["sub"]] if job["sub"] else extras[job["key"]]
                field = "board_pln" if job["key"] == "platforms" else "price_pln"
                target.update({field: round(price), "price_url": links[0]["url"] if links else "", "price_source": "shops", "shop_links": links})
                continue
            entry = job["entry"]
            prices = _price_sanity([p.price for p in products])
            if prices:
                cheapest = min((p for p in products if p.price in prices), key=lambda p: p.price)
                entry.update(
                    price_pln=round(cheapest.price), price_url=cheapest.url, price_shop=cheapest.shop,
                    offers=len(products), available=True, price_source="shops", shop_links=links,
                )
            elif any_shop:
                # Not offered by Polish shops any more - treat as no longer sold.
                entry.update(available=False, price_pln=0, shop_links=links)

        if not any_shop:
            # Shops unreachable: keep catalog prices and availability instead of marking everything unavailable.
            for entry in gpus + cpus:
                seed = _find(self.seed["gpus"] + self.seed["cpus"], entry["name"], allow_f_suffix=True)
                if seed:
                    entry.update(price_pln=seed.get("price_pln", 0), available=seed.get("available", False), price_source="catalog")

    @staticmethod
    def _apply_msrp(entries: list[dict], fx: tuple[float, str] | None) -> None:
        """Manufacturer MSRP in PLN (USD list price x NBP rate + 23% VAT) and the shop price deviation."""
        for entry in entries:
            msrp_usd = entry.get("msrp_usd")
            if not msrp_usd or not fx:
                continue
            msrp_pln = round(msrp_usd * fx[0] * (1 + sources.VAT_PL))
            entry["msrp_pln"] = msrp_pln
            if entry.get("price_pln") and entry.get("price_source") == "shops":
                entry["price_vs_msrp"] = round(entry["price_pln"] / msrp_pln - 1, 4)

    def _international_availability(self, gpus: list[dict], cpus: list[dict]) -> None:
        """Outside Poland no shop is queried: current-generation parts with an MSRP count as available."""
        current_gpu = re.compile(r"rtx 50\d0|rx 90\d0|arc b5\d0", re.I)
        for entry in gpus:
            if entry["perf_source"] == "th":
                entry["available"] = bool(entry.get("msrp_usd")) and bool(current_gpu.search(entry["name"]))
            entry["price_source"] = "msrp" if entry.get("msrp_usd") else "catalog"
        for entry in cpus:
            if entry["perf_source"] == "th":
                entry["available"] = bool(entry.get("msrp_usd") or entry.get("street_usd"))
            entry["price_source"] = "msrp" if entry.get("msrp_usd") else "catalog"
        self.source_log.append({"name": "Manufacturer MSRPs (Tom's Hardware)", "url": sources.TH_GPU_URL, "ok": True, "items": len(gpus) + len(cpus)})

    @staticmethod
    def _generic_queries(extras: dict) -> list[tuple[tuple[str, str | None], str, list[str]]]:
        queries = []
        for socket, platform in extras.get("platforms", {}).items():
            chipset = platform.get("chipset_query", "")
            if chipset:
                queries.append((("platforms", socket), f"płyta główna {chipset}", ["płyta główna", chipset.lower()]))
        queries.append((("memory_kits", "DDR5"), "pamięć DDR5 32GB 6000 CL30", ["ddr5", "32gb", "6000"]))
        queries.append((("memory_kits", "DDR4"), "pamięć DDR4 32GB 3600", ["ddr4", "32gb", "3600"]))
        queries.append((("storage", None), "dysk SSD 2TB M.2 NVMe", ["ssd", "2tb", "m.2"]))
        queries.append((("monitor", None), "monitor 27 1440p 180Hz", ["monitor", "27"]))
        return queries

    @staticmethod
    def _product_matches(job: dict, product_name: str, all_gpus: list[dict]) -> bool:
        lowered = product_name.lower()
        if job["kind"] == "generic":
            compact = re.sub(r"(\d)\s+(gb|tb|hz)\b", r"\1\2", lowered)  # "32 GB" -> "32gb"
            return all(token in compact for token in job["required"])
        entry = job["entry"]
        target = normalize(product_name)
        if job["kind"] == "gpu":
            if not lowered.startswith("karta graficzna") or "laptop" in lowered:
                return False
            if not any(key_matches(key, target) for key in entry.get("match", [])):
                return False
            # Several cards share a key (8 GB / 16 GB versions) - then the memory size must agree.
            siblings = [g for g in all_gpus if set(g.get("match", [])) & set(entry.get("match", [])) and g is not entry]
            product_vram = vram_from_name(product_name)
            if siblings and entry.get("vram_gb") and product_vram:
                return product_vram == entry["vram_gb"]
            return True
        if not lowered.startswith("procesor"):
            return False
        return any(key_matches(key, target, allow_f_suffix=True) for key in entry.get("match", []))


def build_database(
    progress: Progress | None = None, detected_gpus: list[str] | None = None, detected_cpu: str = "", market: str = "PL"
) -> HardwareDatabase:
    return DatabaseBuilder(progress, detected_gpus, detected_cpu, market).build()
