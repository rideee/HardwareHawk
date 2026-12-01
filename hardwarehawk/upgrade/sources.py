"""Web sources used to build the benchmark & price database.

* Tom's Hardware GPU hierarchy  - measured gaming FPS (1080p / 1440p / 4K, raster and ray tracing)
* Tom's Hardware CPU hierarchy  - gaming score, street price, architecture, cores, clocks, power
* PassMark (videocardbenchmark.net / cpubenchmark.net) - fallback scores for older hardware
* x-kom.pl, morele.net, komputronik.pl - current shop prices in PLN with stock status
* Ceneo.pl - price comparison across Polish shops (skipped automatically when it asks for a bot check)
* Allegro.pl - blocks automated reading (captcha), so it is only offered as a search link
* NBP (Narodowy Bank Polski) - USD/PLN exchange rate used to convert manufacturer MSRPs

Every parser is tolerant: if a page layout changes, the function returns an empty
result and the builder falls back to the bundled catalog.
"""

from __future__ import annotations

import html
import json
import logging
import re
import statistics
import time
import urllib.request
from dataclasses import dataclass, field
from urllib.parse import quote_plus

from .. import __version__

log = logging.getLogger(__name__)

TH_GPU_URL = "https://www.tomshardware.com/reviews/gpu-hierarchy,4388.html"
TH_CPU_URL = "https://www.tomshardware.com/reviews/cpu-hierarchy,4312.html"
PASSMARK_GPU_URL = "https://www.videocardbenchmark.net/gpu_list.php"
PASSMARK_CPU_URL = "https://www.cpubenchmark.net/singleThread.html"
XKOM_SEARCH_URL = "https://www.x-kom.pl/szukaj?q={query}"
XKOM_BASE_URL = "https://www.x-kom.pl"
CENEO_SEARCH_URL = "https://www.ceneo.pl/;szukaj-{query}"
CENEO_PRODUCT_URL = "https://www.ceneo.pl/{pid}"
MORELE_SEARCH_URL = "https://www.morele.net/wyszukiwarka/?q={query}"
KOMPUTRONIK_SEARCH_URL = "https://www.komputronik.pl/search/category/1?query={query}"
KOMPUTRONIK_BASE_URL = "https://www.komputronik.pl"
ALLEGRO_SEARCH_URL = "https://allegro.pl/listing?string={query}"
NBP_USD_URL = "https://api.nbp.pl/api/exchangerates/rates/a/usd/?format=json"
VAT_PL = 0.23

# A regular browser user agent - several sites reject the default Python one.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    f"Chrome/131.0 Safari/537.36 HardwareHawk/{__version__}"
)


def fetch(url: str, timeout: float = 20.0, retries: int = 1) -> str:
    """Download a page as text (raises on failure after `retries` extra attempts)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.8,pl;q=0.6"})
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8", errors="replace")
        except Exception as error:  # noqa: BLE001 - retried, then re-raised
            last_error = error
            time.sleep(1.5 * (attempt + 1))
    raise last_error  # type: ignore[misc]


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def _table_rows(table_html: str) -> list[list[str]]:
    rows = []
    for row in re.findall(r"<tr.*?</tr>", table_html, re.S | re.I):
        rows.append([_text(cell) for cell in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S | re.I)])
    return rows


def _number(text: str) -> float | None:
    match = re.search(r"\d[\d,]*\.?\d*", text or "")
    return float(match.group(0).replace(",", "")) if match else None


def _fps(cell: str) -> float | None:
    match = re.search(r"\(([\d.]+)\)", cell)
    return float(match.group(1)) if match else None


def _percent(cell: str) -> float | None:
    match = re.search(r"([\d.]+)\s*%", cell)
    return float(match.group(1)) if match else None


# ---------------------------------------------------------------------------
# Tom's Hardware
# ---------------------------------------------------------------------------
def parse_th_gpus(page: str) -> list[dict]:
    """Rows: name, msrp_usd, rel_1080/1440/4k (% of the fastest card), fps_1080/1440/4k,
    plus rt_rel_1440 / rt_fps_1440 from the ray tracing table when present."""
    tables = re.findall(r"<table.*?</table>", page, re.S | re.I)
    if not tables:
        return []
    results: dict[str, dict] = {}
    for table_index, table in enumerate(tables[:2]):
        rows = _table_rows(table)
        if not rows or "1440p" not in " ".join(rows[0]):
            continue
        header = [h.lower() for h in rows[0]]
        try:
            col_1080 = next(i for i, h in enumerate(header) if "1080p" in h)
            col_1440 = next(i for i, h in enumerate(header) if "1440p" in h)
            col_4k = next(i for i, h in enumerate(header) if "4k" in h)
        except StopIteration:
            continue
        msrp_col = next((i for i, h in enumerate(header) if "msrp" in h or "price" in h), None)
        for row in rows[1:]:
            if len(row) <= col_4k or not row[0]:
                continue
            name = row[0]
            if table_index == 0:
                results[name] = {
                    "name": name,
                    "msrp_usd": _number(row[msrp_col]) if msrp_col is not None else None,
                    "rel_1080": _percent(row[col_1080]),
                    "rel_1440": _percent(row[col_1440]),
                    "rel_4k": _percent(row[col_4k]),
                    "fps_1080": _fps(row[col_1080]),
                    "fps_1440": _fps(row[col_1440]),
                    "fps_4k": _fps(row[col_4k]),
                }
            elif name in results:
                results[name]["rt_rel_1440"] = _percent(row[col_1440])
                results[name]["rt_fps_1440"] = _fps(row[col_1440])
    return [r for r in results.values() if r.get("rel_1440")]


def parse_th_cpus(page: str) -> list[dict]:
    """Rows from the gaming ranking: name, msrp/street price, gaming score and specs."""
    for table in re.findall(r"<table.*?</table>", page, re.S | re.I):
        rows = _table_rows(table)
        if not rows:
            continue
        header = [h.lower() for h in rows[0]]
        score_col = next((i for i, h in enumerate(header) if "gaming score" in h), None)
        if score_col is None:
            continue
        street_col = next((i for i, h in enumerate(header) if "street" in h), None)
        arch_col = next((i for i, h in enumerate(header) if "architecture" in h), None)
        cores_col = next((i for i, h in enumerate(header) if "cores" in h), None)
        clock_col = next((i for i, h in enumerate(header) if "clock" in h), None)
        power_col = next((i for i, h in enumerate(header) if "tdp" in h or "power" in h), None)
        results = []
        for row in rows[1:]:
            if len(row) <= score_col or not row[0]:
                continue
            msrp = re.search(r"\(\$([\d,]+)\)", row[0])
            name = re.sub(r"\s*\(\$[\d,]+\)\s*", "", row[0]).strip()
            street = row[street_col] if street_col is not None else ""
            results.append(
                {
                    "name": name,
                    "score": _percent(row[score_col]),
                    "msrp_usd": float(msrp.group(1).replace(",", "")) if msrp else None,
                    "street_usd": _number(street) if "$" in street else None,
                    "in_stock_us": "out of stock" not in street.lower(),
                    "architecture": row[arch_col] if arch_col is not None and len(row) > arch_col else "",
                    "cores": row[cores_col] if cores_col is not None and len(row) > cores_col else "",
                    "clocks": row[clock_col] if clock_col is not None and len(row) > clock_col else "",
                    "power": row[power_col] if power_col is not None and len(row) > power_col else "",
                }
            )
        if results:
            return [r for r in results if r["score"]]
    return []


# ---------------------------------------------------------------------------
# PassMark
# ---------------------------------------------------------------------------
def parse_passmark_gpus(page: str) -> dict[str, float]:
    """name -> G3D Mark."""
    result = {}
    for name, score in re.findall(r'<tr id="gpu\d+"[^>]*>\s*<td><a[^>]*>([^<]+)</a></td>\s*<td>([\d,]+)</td>', page, re.I):
        result[html.unescape(name).strip()] = float(score.replace(",", ""))
    return result


def parse_passmark_cpus(page: str) -> dict[str, float]:
    """name -> single-thread rating."""
    result = {}
    for name, score in re.findall(r'<span class="prdname">([^<]+)</span>.*?<span class="count">([\d,]+)</span>', page, re.S):
        result[html.unescape(name).strip()] = float(score.replace(",", ""))
    return result


# ---------------------------------------------------------------------------
# Ceneo
# ---------------------------------------------------------------------------
class ShopBlocked(RuntimeError):
    """The shop answered with an anti-bot / verification page instead of results."""


@dataclass
class ShopProduct:
    name: str  # category + full product name, lower-cased checks use this
    price: float
    url: str
    shop: str = ""


@dataclass
class PriceResult:
    shop: str
    query: str
    search_url: str
    products: list[ShopProduct] = field(default_factory=list)

    @property
    def cheapest(self) -> ShopProduct | None:
        return min(self.products, key=lambda p: p.price) if self.products else None

    def typical(self, quantile: float = 0.25) -> float | None:
        """Lower-quartile price - robust against single suspicious offers for generic items."""
        prices = sorted(p.price for p in self.products)
        if not prices:
            return None
        if len(prices) < 4:
            return prices[0]
        return statistics.quantiles(prices, n=100)[int(quantile * 100) - 1]


def ceneo_search(query: str) -> PriceResult:
    """Search Ceneo and return every listed product with its lowest offer price."""
    url = CENEO_SEARCH_URL.format(query=quote_plus(query))
    page = fetch(url)
    result = PriceResult(shop="Ceneo", query=query, search_url=url)
    for match in re.finditer(r'<div class="\s*cat-prod-row\s[^"]*"([^>]*)>', page):
        attrs = {k.lower(): v for k, v in re.findall(r'data-([\w-]+)="([^"]*)"', match.group(1))}
        pid = attrs.get("pid") or attrs.get("productid")
        price = attrs.get("productminprice") or attrs.get("price")
        if not pid or not price:
            continue
        # The data attribute holds a truncated name; the product link title has the full one.
        title = re.search(r'title="([^"]+)"', page[match.end(): match.end() + 2500])
        name = html.unescape(title.group(1) if title else attrs.get("productname", "")).strip()
        try:
            result.products.append(ShopProduct(name=name, price=float(price), url=CENEO_PRODUCT_URL.format(pid=pid), shop="Ceneo"))
        except ValueError:
            continue
    if not result.products and len(page) < 60000 and "cat-prod" not in page:
        raise ShopBlocked("Ceneo returned a verification page")
    return result


def _xkom_products(page: str) -> dict:
    """Find the search-results product map inside x-kom's embedded application state."""
    decoder = json.JSONDecoder()
    start = page.find('"searchText"')
    for match in re.finditer(r'"products":\{', page[start if start > 0 else 0:]):
        position = (start if start > 0 else 0) + match.end() - 1
        try:
            data, _ = decoder.raw_decode(page, position)
        except ValueError:
            continue
        if isinstance(data, dict) and data and all(isinstance(v, dict) and "price" in v for v in data.values()):
            return data
    return {}


def xkom_search(query: str) -> PriceResult:
    """Search x-kom; only products currently in stock are returned."""
    url = XKOM_SEARCH_URL.format(query=quote_plus(query))
    page = fetch(url)
    result = PriceResult(shop="x-kom", query=query, search_url=url)
    for item in _xkom_products(page).values():
        if str(item.get("availabilityStatus", "")).lower() not in ("available", "lowstock", "low_stock"):
            continue
        category = (item.get("category") or {}).get("singularName", "")
        name = f"{category} {item.get('fullName') or item.get('name', '')}".strip()
        try:
            price = float(item.get("price"))
        except (TypeError, ValueError):
            continue
        link = item.get("webUrl") or ""
        result.products.append(ShopProduct(name=name, price=price, url=XKOM_BASE_URL + link if link.startswith("/") else link, shop="x-kom"))
    return result


def morele_search(query: str) -> PriceResult:
    """Search morele.net - product cards carry the full name and the current gross price."""
    url = MORELE_SEARCH_URL.format(query=quote_plus(query))
    page = fetch(url)
    result = PriceResult(shop="Morele", query=query, search_url=url)
    cards = page.split('class="product-card__name-heading"')[1:]
    for card in cards:
        link = re.search(r'<a href="([^"]+)"[^>]*>\s*([^<]+?)\s*</a>', card)
        price = re.search(r'product-card__price-current"[^>]*>\s*([\d\s\u00a0]+,\d{2})', card)
        if not link or not price:
            continue
        value = float(re.sub(r"[\s\u00a0]", "", price.group(1)).replace(",", "."))
        result.products.append(ShopProduct(name=html.unescape(link.group(2)).strip(), price=value, url=link.group(1), shop="Morele"))
    return result


_KOMPUTRONIK_CATEGORIES = {
    "karta-graficzna": "Karta graficzna",
    "procesor": "Procesor",
    "pamiec-ram": "Pamięć RAM",
    "plyta-glowna": "Płyta główna",
    "dysk-ssd": "Dysk SSD",
    "monitor": "Monitor",
}
_NUXT_WRAPPERS = {"Reactive", "ShallowReactive", "Ref", "ShallowRef", "EmptyRef", "EmptyShallowRef"}


def _nuxt_resolve(data: list, index: int, depth: int = 0):
    """Expand one value of a Nuxt 3 `__NUXT_DATA__` payload (values reference other indices)."""
    value = data[index]
    if depth > 6:
        return value
    if isinstance(value, dict):
        return {k: _nuxt_resolve(data, v, depth + 1) if isinstance(v, int) else v for k, v in value.items()}
    if isinstance(value, list):
        if len(value) == 2 and value[0] in _NUXT_WRAPPERS and isinstance(value[1], int):
            return _nuxt_resolve(data, value[1], depth)
        return [_nuxt_resolve(data, v, depth + 1) if isinstance(v, int) else v for v in value]
    return value


def komputronik_search(query: str) -> PriceResult:
    """Search komputronik.pl - products are read from the page's Nuxt application state."""
    url = KOMPUTRONIK_SEARCH_URL.format(query=quote_plus(query))
    page = fetch(url)
    result = PriceResult(shop="Komputronik", query=query, search_url=url)
    payload = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', page, re.S)
    if not payload:
        return result
    try:
        data = json.loads(payload.group(1))
    except ValueError:
        return result
    for index, value in enumerate(data):
        if not (isinstance(value, dict) and {"name", "price", "uri", "isBuyable"} <= value.keys()):
            continue
        item = _nuxt_resolve(data, index)
        if not item.get("isBuyable"):
            continue
        try:
            price = float(item["price"]["final"]["gross"]["raw"])
        except (KeyError, TypeError, ValueError):
            continue
        link = (item.get("uri") or {}).get("url", "") if isinstance(item.get("uri"), dict) else ""
        slug = link.split("/")[-1] if link else ""
        category = next((label for prefix, label in _KOMPUTRONIK_CATEGORIES.items() if slug.startswith(prefix)), "")
        result.products.append(
            ShopProduct(name=f"{category} {item['name']}".strip(), price=price, url=KOMPUTRONIK_BASE_URL + link, shop="Komputronik")
        )
    return result


def nbp_usd_rate() -> tuple[float, str] | None:
    """Current average USD/PLN rate (table A) from the National Bank of Poland."""
    try:
        data = json.loads(fetch(NBP_USD_URL, timeout=10))
        rate = data["rates"][0]
        return float(rate["mid"]), str(rate["effectiveDate"])
    except Exception as error:  # noqa: BLE001
        log.warning("NBP rate unavailable: %s", error)
        return None
