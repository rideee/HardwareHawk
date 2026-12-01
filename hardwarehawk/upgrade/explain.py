"""Human readable reasoning, specs, benchmark rows and source links for one upgrade option.

Used by the product detail window and by the report, so both explain recommendations
the same way.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import quote_plus

from .. import formatting as fmt
from ..i18n import language, tr
from . import sources
from .advisor import Analysis, PerformanceModel, Suggestion, UpgradeOption, combine


@dataclass
class Explanation:
    reasons: list[str] = field(default_factory=list)
    cautions: list[str] = field(default_factory=list)
    about: str = ""
    specs: list[tuple[str, str]] = field(default_factory=list)
    bench: list[tuple[str, float | None, float | None]] = field(default_factory=list)  # label, current, proposed
    bench_unit: str = "FPS"
    links: list[tuple[str, str, str]] = field(default_factory=list)  # group, label, url
    cost_parts: list[tuple[str, float]] = field(default_factory=list)


def price_search_url(query: str) -> str:
    """Price comparison search: Ceneo for Polish users, Google Shopping otherwise."""
    if language() == "pl":
        return f"https://www.ceneo.pl/;szukaj-{quote_plus(query)}"
    return f"https://www.google.com/search?tbm=shop&q={quote_plus(query)}"


def benchmark_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(query + ' benchmark')}"


def _pp(value: float) -> str:
    return f"{value * 100:.0f}"


def explain(analysis: Analysis, suggestion: Suggestion, option: UpgradeOption) -> Explanation:
    if option.kind == "gpu":
        return _explain_gpu(analysis, suggestion, option)
    return _explain_cpu(analysis, suggestion, option)


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------
def _value_reasons(analysis: Analysis, suggestion: Suggestion, option: UpgradeOption, out: Explanation) -> None:
    options = suggestion.options
    currency = analysis.currency
    if option.recommended and len(options) > 1:
        out.reasons.append(tr("why.best_value", count=len(options)))
    by_price = sorted(options, key=lambda o: o.price)
    position = by_price.index(option)

    # A cheaper option that is (practically) as fast makes this one a poor buy - say so plainly.
    as_fast = [o for o in by_price[:position] if o.gain >= option.gain - 0.015]
    if as_fast:
        cheapest = as_fast[0]
        out.cautions.append(tr("why.cheaper_better", other=cheapest.name, cost=fmt.money(option.price - cheapest.price, currency)))
    elif position > 0:
        cheaper = by_price[position - 1]
        diff_gain = option.gain - cheaper.gain
        out.reasons.append(tr("why.vs_cheaper", other=cheaper.name, pp=_pp(diff_gain), cost=fmt.money(option.price - cheaper.price, currency)))

    # The next meaningfully faster option: how much more it would cost per extra point.
    faster = [o for o in by_price[position + 1:] if o.gain - option.gain >= 0.02]
    if faster:
        pricier = faster[0]
        diff_gain, diff_price = pricier.gain - option.gain, pricier.price - option.price
        per = fmt.money(diff_price / (diff_gain * 100), currency)
        out.reasons.append(tr("why.vs_pricier", other=pricier.name, pp=_pp(diff_gain), cost=fmt.money(diff_price, currency), per=per))


def _msrp_lines(analysis: Analysis, entry: dict, out: Explanation) -> None:
    """Compare the shop price with the manufacturer's suggested price (PLN market only)."""
    if analysis.currency != "PLN" or entry.get("price_vs_msrp") is None:
        return
    deviation = entry["price_vs_msrp"]
    msrp = fmt.msrp_text(entry, analysis.fx)
    if deviation > 0.10:
        out.cautions.append(tr("why.msrp_above", pct=fmt.deviation(deviation), msrp=msrp))
    elif deviation < -0.02:
        out.reasons.append(tr("why.msrp_below", pct=fmt.deviation(deviation), msrp=msrp))
    else:
        out.reasons.append(tr("why.msrp_near", msrp=msrp))


def _shop_links(analysis: Analysis, entry: dict, query: str, out: Explanation) -> None:
    """Polish market: offers found plus comparison links. Elsewhere no shop prices are searched."""
    if analysis.currency != "PLN":
        return
    group = tr("src.group_shops")
    if entry.get("price_url"):
        shop = entry.get("price_shop") or "shop"
        out.links.append((group, tr("src.cheapest_offer", shop=shop, price=fmt.money(entry.get("price_pln"), "PLN")), entry["price_url"]))
    for link in entry.get("shop_links", []):
        if link.get("min"):
            out.links.append((group, tr("src.shop_search", shop=link["shop"], price=fmt.money(link["min"], "PLN")), link["url"]))
    out.links.append((group, tr("src.compare_prices"), price_search_url(query)))
    out.links.append((group, tr("src.allegro"), sources.ALLEGRO_SEARCH_URL.format(query=quote_plus(query))))


# ---------------------------------------------------------------------------
# GPU
# ---------------------------------------------------------------------------
def _explain_gpu(analysis: Analysis, suggestion: Suggestion, option: UpgradeOption) -> Explanation:
    entry, out = option.entry, Explanation()
    res = fmt.resolution(analysis.width, analysis.height)
    model = PerformanceModel(analysis.model)

    out.reasons.append(tr("why.gpu.fps", res=res, fps=round(analysis.fps), new_fps=round(option.fps), gain=fmt.percent(option.gain)))
    _value_reasons(analysis, suggestion, option, out)

    vram, current_vram = entry.get("vram_gb") or 0, round(analysis.gpu_vram_gb)
    if vram and current_vram and vram > current_vram:
        out.reasons.append(tr("why.gpu.vram_more", vram=vram, current=current_vram))
    if vram and vram < 12 and analysis.width * analysis.height >= 2560 * 1440:
        out.cautions.append(tr("why.gpu.vram_low", vram=vram, res=res))

    current_bench = (analysis.gpu_entry or {}).get("bench") or {}
    bench = entry.get("bench") or {}
    if bench.get("rt_rel_1440") and current_bench.get("rt_rel_1440"):
        rt_gain = bench["rt_rel_1440"] / current_bench["rt_rel_1440"] - 1
        out.reasons.append(tr("why.gpu.rt", gain=fmt.percent(rt_gain)))

    new_gpu_cap = model.gpu_cap(float(entry["index"]), analysis.width, analysis.height)
    if analysis.cpu_cap > new_gpu_cap * 1.1:
        out.reasons.append(tr("why.gpu.cpu_ok", cpu=analysis.cpu_name, cpu_fps=round(analysis.cpu_cap), gpu_fps=round(new_gpu_cap)))
    else:
        out.cautions.append(tr("why.gpu.cpu_limit", cpu=analysis.cpu_name, cpu_fps=round(analysis.cpu_cap)))
    if entry.get("psu_w"):
        out.cautions.append(tr("why.gpu.psu", psu=entry["psu_w"]))
    if entry.get("offers"):
        out.reasons.append(tr("why.offers", count=entry["offers"], shop=entry.get("price_shop", "")))
    _msrp_lines(analysis, entry, out)

    out.about = entry.get("notes_pl" if language() == "pl" else "notes_en", "")
    out.specs = [
        (tr("spec.vram"), f"{vram} GB" if vram else "—"),
        (tr("spec.psu"), f"≥ {entry['psu_w']} W" if entry.get("psu_w") else "—"),
        (tr("spec.index"), f"{entry['index']:.1f} / 100"),
    ]
    if bench.get("rt_rel_1440"):
        out.specs.append((tr("spec.rt_index"), f"{bench['rt_rel_1440']:.1f} / 100"))
    if entry.get("msrp_usd"):
        out.specs.append((tr("spec.msrp"), fmt.msrp_text(entry, analysis.fx)))
    out.specs.append((tr("spec.data_source"), tr(f"src.perf_{entry.get('perf_source', 'catalog')}")))

    # Measured results (Tom's Hardware, Ultra settings) next to the estimate at the user's resolution.
    for label, key in (("1080p Ultra", "fps_1080"), ("1440p Ultra", "fps_1440"), ("4K Ultra", "fps_4k"), ("1440p Ray Tracing", "rt_fps_1440")):
        if bench.get(key):
            out.bench.append((label, current_bench.get(key), bench.get(key)))
    current_native = combine(model.gpu_cap(analysis.gpu_index, analysis.width, analysis.height), analysis.cpu_cap)
    out.bench.append((tr("why.bench_native", res=res), current_native, option.fps))

    name, current = entry["name"], analysis.gpu_name
    bench_group = tr("src.group_bench")
    out.links += [
        (bench_group, tr("src.th_gpu"), sources.TH_GPU_URL),
        (bench_group, tr("src.passmark", name=name), f"https://www.videocardbenchmark.net/video_lookup.php?gpu={quote_plus(name)}"),
        (bench_group, tr("src.tpu_review", name=name), f"https://www.google.com/search?q={quote_plus(name + ' review site:techpowerup.com')}"),
        (bench_group, tr("src.yt_compare", current=current, name=name), benchmark_search_url(f"{current} vs {name}")),
        (bench_group, tr("src.reviews", name=name), f"https://www.google.com/search?q={quote_plus(name + ' review')}"),
    ]
    _shop_links(analysis, entry, name, out)
    return out


# ---------------------------------------------------------------------------
# CPU
# ---------------------------------------------------------------------------
def _explain_cpu(analysis: Analysis, suggestion: Suggestion, option: UpgradeOption) -> Explanation:
    entry, out = option.entry, Explanation()
    res = fmt.resolution(analysis.width, analysis.height)
    model = PerformanceModel(analysis.model)

    out.reasons.append(tr("why.cpu.fps", res=res, fps=round(analysis.fps), new_fps=round(option.fps), gain=fmt.percent(option.gain)))
    new_cap = model.cpu_cap(float(entry["index"]))
    out.reasons.append(tr("why.cpu.limit", current=round(analysis.cpu_cap), new=round(new_cap)))
    _value_reasons(analysis, suggestion, option, out)

    if option.kind == "cpu_dropin":
        out.reasons.append(tr("why.cpu.dropin", socket=entry.get("socket", "")))
        out.cautions.append(tr("why.cpu.bios"))
    else:
        out.cost_parts = option.parts
        out.reasons.append(tr("why.cpu.platform", socket=entry.get("socket", ""), memory=entry.get("memory", "")))
        if len(option.parts) > 2:
            out.cautions.append(tr("why.cpu.new_ram"))
    if analysis.bottleneck == "gpu":
        out.cautions.append(tr("why.cpu.gpu_bound", res=res))
    if "x3d" in entry["name"].lower():
        out.reasons.append(tr("why.cpu.x3d"))
    _msrp_lines(analysis, entry, out)

    out.about = entry.get("notes_pl" if language() == "pl" else "notes_en", "")
    out.specs = [
        (tr("spec.socket"), entry.get("socket") or "—"),
        (tr("spec.memory"), entry.get("memory") or "—"),
        (tr("spec.cpu_index"), f"{entry['index']:.1f} / 100"),
    ]
    if entry.get("msrp_usd"):
        out.specs.append((tr("spec.msrp"), fmt.msrp_text(entry, analysis.fx)))
    for label_key, key in (("spec.arch", "architecture"), ("spec.cores", "cores"), ("spec.clocks", "clocks"), ("spec.power", "power")):
        if entry.get(key):
            out.specs.append((tr(label_key), entry[key]))
    out.specs.append((tr("spec.data_source"), tr(f"src.perf_{entry.get('perf_source', 'catalog')}")))

    out.bench_unit = "FPS"
    out.bench = [
        (tr("why.bench_cpu_limit"), analysis.cpu_cap, new_cap),
        (tr("why.bench_native", res=res), analysis.fps, option.fps),
    ]

    name, current = entry["name"], analysis.cpu_name
    bench_group = tr("src.group_bench")
    out.links += [
        (bench_group, tr("src.th_cpu"), sources.TH_CPU_URL),
        (bench_group, tr("src.passmark", name=name), f"https://www.cpubenchmark.net/cpu_lookup.php?cpu={quote_plus(name)}"),
        (bench_group, tr("src.yt_compare", current=current, name=name), benchmark_search_url(f"{current} vs {name} gaming")),
        (bench_group, tr("src.reviews", name=name), f"https://www.google.com/search?q={quote_plus(name + ' review gaming')}"),
    ]
    _shop_links(analysis, entry, name, out)
    return out
