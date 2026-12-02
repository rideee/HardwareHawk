"""Self-contained HTML report (also used as the source for PDF export)."""

from __future__ import annotations

import datetime as dt
from html import escape

from .. import APP_NAME, REPO_URL, __version__
from .. import formatting as fmt
from ..hardware.models import SystemInfo
from ..i18n import language, tr
from ..ui import icons, theme
from ..upgrade.advisor import Analysis, Suggestion
from ..hardware import gpu_probe
from ..hardware.cpuz import top_timings
from ..upgrade import gpu_specs
from ..upgrade.explain import explain

CSS = f"""
:root {{ --accent:{theme.ACCENT}; --accent2:{theme.ACCENT_2}; --bg:{theme.BG}; --surface:{theme.SURFACE};
        --surface2:{theme.SURFACE_2}; --border:{theme.BORDER}; --text:{theme.TEXT}; --muted:{theme.MUTED};
        --faint:{theme.FAINT}; --warn:{theme.WARN}; --danger:{theme.DANGER}; --info:{theme.INFO}; }}
* {{ box-sizing:border-box; -webkit-print-color-adjust:exact; print-color-adjust:exact; }}
html, body {{ margin:0; background:var(--bg); color:var(--text);
        font-family:"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif; font-size:13px; line-height:1.5; }}
.wrap {{ max-width:1040px; margin:0 auto; padding:32px 28px 40px; }}
header {{ display:flex; align-items:center; gap:16px; padding-bottom:22px; border-bottom:1px solid var(--border); }}
header h1 {{ margin:0; font-size:26px; letter-spacing:.3px; }}
header h1 span {{ color:var(--accent); }}
header .meta {{ margin-left:auto; text-align:right; color:var(--muted); font-size:12px; }}
h2 {{ break-after:avoid; page-break-after:avoid; font-size:13px; letter-spacing:1.6px; text-transform:uppercase; color:var(--muted); margin:30px 0 12px; }}
.hero {{ display:grid; grid-template-columns:200px 1fr 1fr; gap:26px; align-items:center; margin-top:24px;
        padding:22px 24px; border:1px solid var(--border); border-radius:16px;
        background:linear-gradient(135deg,#13201F 0%,var(--surface) 45%); }}
.hero .big {{ font-size:16px; font-weight:600; margin:4px 0; }}
.hero .big b {{ color:var(--accent); font-weight:600; margin-right:8px; }}
.chip {{ display:inline-block; padding:2px 9px; border-radius:9px; font-size:11px; font-weight:600;
        background:rgba(29,233,182,.13); color:var(--accent); margin:2px 4px 2px 0; }}
.chip.warn {{ background:rgba(255,181,71,.13); color:var(--warn); }}
.chip.danger {{ background:rgba(255,92,122,.13); color:var(--danger); }}
.chip.info {{ background:rgba(90,184,255,.13); color:var(--info); }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
.card {{ background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:16px 18px;
        break-inside:avoid; page-break-inside:avoid; }}
.card h3 {{ margin:0 0 10px; font-size:12px; letter-spacing:1.4px; text-transform:uppercase; color:var(--muted);
        display:flex; align-items:center; gap:8px; }}
.card .name {{ font-size:15px; font-weight:600; margin-bottom:8px; }}
table.kv {{ width:100%; border-collapse:collapse; }}
table.kv td {{ padding:3px 0; vertical-align:top; }}
table.kv td:first-child {{ color:var(--muted); width:42%; padding-right:10px; }}
.bar {{ height:8px; border-radius:4px; background:{theme.SURFACE_3}; overflow:hidden; margin:4px 0 10px; }}
.bar > i {{ display:block; height:100%; border-radius:4px; background:linear-gradient(90deg,{theme.ACCENT_DIM},var(--accent)); }}
.barlabel {{ display:flex; justify-content:space-between; color:var(--muted); font-size:12px; }}
.barlabel b {{ color:var(--text); }}
.fps-row {{ display:grid; grid-template-columns:110px 1fr 70px; gap:10px; align-items:center; margin:6px 0; }}
.fps-row small {{ display:block; color:var(--faint); font-size:10px; }}
.fps-row .v {{ text-align:right; font-weight:700; }}
.sg {{ display:grid; grid-template-columns:1fr 170px; gap:16px; background:var(--surface); border:1px solid var(--border);
        border-left:3px solid var(--accent); border-radius:12px; padding:14px 18px; margin-bottom:12px;
        break-inside:avoid; page-break-inside:avoid; }}
.sg h4 {{ margin:0 0 4px; font-size:15px; }}
.sg p {{ margin:4px 0; color:var(--muted); }}
.sg .change {{ margin-top:6px; }}
.sg .change b {{ color:var(--accent); }}
.sg .side {{ text-align:right; }}
.sg .gain {{ color:var(--accent); font-size:18px; font-weight:700; }}
.sg .cost {{ font-size:15px; font-weight:600; margin-top:6px; }}
.sg .lbl {{ color:var(--faint); font-size:11px; }}
table.opts {{ width:100%; border-collapse:collapse; margin-top:8px; font-size:12px; }}
table.opts th {{ text-align:left; color:var(--faint); font-weight:600; font-size:10px; letter-spacing:1px;
        text-transform:uppercase; padding:4px 6px; border-bottom:1px solid var(--border); }}
table.opts td {{ padding:5px 6px; border-bottom:1px solid {theme.SURFACE_2}; }}
table.opts tr.rec td {{ color:var(--accent); font-weight:600; }}
table.opts tr.grp td {{ color:var(--accent2); font-weight:700; padding-top:10px; border-bottom:none; }}
.note {{ color:var(--faint); font-size:11px; margin-top:8px; }}
.hint {{ color:var(--muted); margin:-6px 0 12px; }}
ul.why {{ margin:8px 0 0; padding-left:18px; color:var(--text); }}
ul.why li {{ margin:3px 0; }}
ul.why li.caution {{ color:var(--warn); }}
.how {{ background:var(--surface2); border:1px solid var(--border); border-radius:8px; padding:8px 12px; margin-top:8px; }}
ul.src {{ margin:0; padding-left:18px; }} ul.src a {{ color:var(--accent); text-decoration:none; }}
footer {{ margin-top:34px; padding-top:16px; border-top:1px solid var(--border); color:var(--faint); font-size:11px;
        display:flex; justify-content:space-between; }}
footer a {{ color:var(--accent); text-decoration:none; }}
@media (max-width: 760px) {{ .hero, .grid, .sg {{ grid-template-columns:1fr; }} .sg .side {{ text-align:left; }} }}
@page {{ size:A4; margin:0; }}
@media print {{ .wrap {{ padding:22px 22px 26px; }} }}
"""

IMPACT_COLORS = {"big": theme.ACCENT, "medium": theme.ACCENT_2, "small": theme.INFO}
KIND_COLORS = {"fix": theme.WARN, "tip": theme.INFO, "ok": theme.ACCENT_DIM}


def _e(value) -> str:
    return escape(str(value if value is not None else ""))


def _kv(rows: list[tuple[str, str]]) -> str:
    body = "".join(f"<tr><td>{_e(k)}</td><td>{_e(v)}</td></tr>" for k, v in rows if v not in (None, "", 0, "0"))
    return f"<table class='kv'>{body}</table>"


def _bar(title: str, fraction: float, value: str, color: str | None = None) -> str:
    style = f"background:{color};" if color else ""
    width = max(2.0, min(100.0, fraction * 100))
    return (
        f"<div class='barlabel'><span>{_e(title)}</span><b>{_e(value)}</b></div>"
        f"<div class='bar'><i style='width:{width:.1f}%;{style}'></i></div>"
    )


def _gauge(score: int) -> str:
    """SVG ring gauge equivalent to the in-app widget."""
    radius, stroke = 70, 12
    circumference = 2 * 3.14159 * radius
    arc = circumference * 0.75
    filled = arc * score / 100
    return f"""
<svg width="180" height="180" viewBox="0 0 180 180">
 <defs><linearGradient id="gg" x1="0" y1="1" x2="1" y2="0">
  <stop offset="0" stop-color="{theme.ACCENT}"/><stop offset="1" stop-color="{theme.ACCENT_2}"/></linearGradient></defs>
 <g transform="rotate(135 90 90)">
  <circle cx="90" cy="90" r="{radius}" fill="none" stroke="{theme.SURFACE_3}" stroke-width="{stroke}"
    stroke-linecap="round" stroke-dasharray="{arc:.1f} {circumference:.1f}"/>
  <circle cx="90" cy="90" r="{radius}" fill="none" stroke="url(#gg)" stroke-width="{stroke}"
    stroke-linecap="round" stroke-dasharray="{filled:.1f} {circumference:.1f}"/>
 </g>
 <text x="90" y="92" text-anchor="middle" fill="{theme.TEXT}" font-size="42" font-weight="700">{score}</text>
 <text x="90" y="118" text-anchor="middle" fill="{theme.ACCENT}" font-size="11" font-weight="600"
   letter-spacing="1.2">{_e(tr("overview.score").upper())}</text>
</svg>"""


def _details_html(info: SystemInfo, cpuz_reading: dict | None, hide_serials: bool) -> str:
    """CPU-Z style detail section (processor, mainboard, memory, SPD, graphics)."""
    d = info.details or {}
    if not d:
        return ""
    cpu, board = d.get("cpu", {}), d.get("board", {})
    caches = ", ".join(
        f"L{c['level']} {tr('cache.type_' + c['type'].lower())}: {c['count']} × "
        f"{(str(c['size_kb'] // 1024) + ' MB') if c['size_kb'] >= 1024 else (str(c['size_kb']) + ' KB')} ({tr('cache.ways_value', ways=c['ways'])})"
        for c in cpu.get("caches", [])
    )
    cards = [
        f"<div class='card'><h3>{_e(tr('details.cpu.title'))}</h3>" + _kv([
            (tr("details.cpu.codename"), cpu.get("codename", "")),
            (tr("details.cpu.arch"), cpu.get("microarchitecture", "")),
            (tr("details.cpu.technology"), cpu.get("technology", "")),
            (tr("details.cpu.cpuid"), f"{cpu.get('family')} / {cpu.get('model')} / {cpu.get('stepping')}" if cpu.get("family") else ""),
            (tr("details.cpu.instructions"), ", ".join(cpu.get("instructions", []))),
            (tr("details.cpu.cache"), caches),
        ]) + "</div>",
    ]
    nvidia = next((g.get("nvidia") for g in d.get("gpus", []) if g.get("nvidia")), {}) or {}
    chipset = (cpuz_reading or {}).get("chipset", {})
    cards.append(f"<div class='card'><h3>{_e(tr('details.board.title'))}</h3>" + _kv([
        (tr("board.chipset"), " ".join(filter(None, [board.get("chipset_vendor"), info.board.chipset]))),
        (tr("details.board.southbridge"), chipset.get("Southbridge") or board.get("southbridge", "")),
        (tr("details.board.bios"), f"{board.get('bios_brand', '')} {board.get('bios_version', '')} ({board.get('bios_date', '')})".strip()),
        (tr("details.board.pcie_max"), f"PCIe {nvidia['pcie.link.gen.max']}.0 x{nvidia['pcie.link.width.max']}" if nvidia.get("pcie.link.gen.max") else ""),
    ]) + "</div>")

    memory = (cpuz_reading or {}).get("memory", {})
    modules = d.get("modules", [])
    if memory:
        timing_keys = [("CAS# latency (CL)", "CL"), ("RAS# to CAS# delay (tRCD)", "tRCD"), ("RAS# Precharge (tRP)", "tRP"),
                       ("Cycle Time (tRAS)", "tRAS"), ("Command Rate (CR)", "CR")]
        timings = "-".join(memory[k].replace(".0", "") for k, _ in timing_keys if k in memory)
        timing_text = f"{timings} ({tr('details.exact')})"
    else:
        part = next((m["part_timings"] for m in modules if m.get("part_timings")), {})
        timing_text = f"CL{part['cl']} ({tr('details.estimated')})" if part else ""
    cards.append(f"<div class='card'><h3>{_e(tr('details.memory.title'))}</h3>" + _kv([
        (tr("details.memory.channels"), tr("details.memory.channels_value", count=d.get("channels", 0)) if d.get("channels") else ""),
        (tr("details.memory.transfer"), f"{info.ram.configured_mhz} MT/s"),
        (tr("details.memory.timings"), timing_text),
    ]) + "</div>")

    gpu_rows = []
    specs = gpu_specs.load()
    for gpu in d.get("gpus", []):
        live = gpu.get("nvidia") or {}
        probe = gpu.get("probe") or {}
        spec = specs.match(gpu["name"], gpu.get("device_id", ""), probe.get("mem_type", "")) or {}
        chip = spec.get("codename") or gpu_specs.chip_from_pci_name(specs.pci_name(gpu.get("device_id", "")))
        architecture = probe.get("architecture") or spec.get("architecture", "")
        memory = " · ".join(x for x in (
            probe.get("mem_type") or spec.get("mem_type", ""), probe.get("mem_vendor", ""),
            f"{probe.get('bus_width') or spec.get('bus_width')} bit" if probe.get("bus_width") or spec.get("bus_width") else "",
        ) if x)
        link = probe.get("pcie") or {}
        gpu_rows += [
            (gpu["name"], f"{gpu['device_id']} · {tr('details.gpu.board_vendor')}: {gpu['board_vendor']}"),
            (tr("details.gpu.chip"), f"{chip} ({architecture})" if chip and architecture else chip or architecture),
            (tr("details.gpu.mem_type"), memory),
            (tr("details.gpu.link"), f"PCIe {gpu_probe.PCIE_GEN.get(link.get('gen', 0), '?')} x{link['width']}" if link.get("width") else ""),
            ("Resizable BAR", "" if probe.get("rebar") is None else tr("common.enabled") if probe["rebar"] else tr("common.disabled")),
            ("VBIOS", live.get("vbios_version") or probe.get("vbios") or probe.get("bios") or ""),
            (tr("details.gpu.max_clock"), f"{live['clocks.max.gr']} MHz" if live.get("clocks.max.gr") else ""),
            (tr("details.gpu.power_limit"), f"{float(live['power.default_limit']):.0f} W" if live.get("power.default_limit") else ""),
        ]
    cards.append(f"<div class='card'><h3>{_e(tr('details.gpu.title'))}</h3>" + _kv(gpu_rows) + "</div>")

    spd = (cpuz_reading or {}).get("spd", [])
    rows = ""
    for index, m in enumerate(modules):
        exact = spd[index] if index < len(spd) else None
        profiles = "; ".join(f"{k}: {v}" for k, v in top_timings((exact or {}).get("timings", [])) if k.startswith(("XMP", "EXPO")))
        serial = tr("common.hidden") if hide_serials else m["serial"]
        rows += (
            f"<tr><td>{_e(m['slot'])}</td><td>{m['size_gb']:.0f} GB</td><td>{_e(m['manufacturer'])} {_e(m['part_number'])}"
            f"<br><span class='lbl'>{_e(tr('details.spd.serial'))}: {_e(serial)}</span></td><td>{m['speed']} / {m['configured']} MT/s</td>"
            f"<td>{_e(profiles) or '—'}</td></tr>"
        )
    spd_table = (
        f"<table class='opts'><tr><th>{_e(tr('details.spd.slot', slot=''))}</th><th>{_e(tr('details.spd.size'))}</th>"
        f"<th>{_e(tr('details.spd.part'))}</th><th>{_e(tr('details.spd.configured'))}</th><th>XMP / EXPO</th></tr>{rows}</table>"
    )
    return (
        f"<h2>{_e(tr('report.details'))}</h2><div class='grid'>{''.join(cards)}</div>"
        f"<h2>{_e(tr('details.spd.title'))}</h2><div class='card'>{spd_table}</div>"
    )


def build_html(info: SystemInfo, analysis: Analysis, hide_pc_name: bool = False, cpuz_reading: dict | None = None) -> str:
    a = analysis
    host = tr("common.hidden") if hide_pc_name else info.os.hostname
    generated = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    ram = info.ram
    accent = theme.ACCENT

    def card(title: str, icon: str, name: str, inner: str, chips: str = "") -> str:
        return (
            f"<div class='card'><h3>{icons.svg_markup(icon, accent, 16)} {_e(title)} {chips}</h3>"
            f"<div class='name'>{_e(name)}</div>{inner}</div>"
        )

    # -- hero ------------------------------------------------------------------
    verdict_cls = "warn" if a.bottleneck != "balanced" else ""
    fps_rows = "".join(
        f"<div class='fps-row'><div>{_e(name)}<small>{fmt.resolution(w, h)}</small></div>"
        f"<div class='bar' style='margin:0'><i style='width:{min(100, fps / max(165, a.fps * 1.05) * 100):.1f}%;"
        f"background:{theme.fps_color(fps)}'></i></div>"
        f"<div class='v' style='color:{theme.fps_color(fps)}'>~{fps:.0f} FPS</div></div>"
        for name, w, h, fps in a.fps_by_resolution
    )
    hero = f"""
<section class="hero">
  <div style="text-align:center">{_gauge(a.score)}<br>
    <span class="chip {verdict_cls}">{_e(tr(f"bottleneck.{a.bottleneck}_short"))}</span></div>
  <div>
    <div class="big"><b>CPU</b>{_e(info.cpu.name)}</div>
    <div class="big"><b>GPU</b>{_e(info.primary_gpu.name)}</div>
    <div class="big"><b>RAM</b>{_e(fmt.mem_size(ram.installed_bytes or ram.usable_bytes))} {_e(ram.memory_type)} @ {ram.configured_mhz} MT/s</div>
    <div class="big"><b>{_e(tr("comp.display_short"))}</b>{_e(fmt.resolution(a.width, a.height))} @ {a.refresh} Hz</div>
  </div>
  <div><h2 style="margin:0 0 8px">{_e(tr("overview.fps_title"))}</h2>{fps_rows}
    <div class="note">{_e(tr("overview.fps_note"))}</div></div>
</section>"""

    # -- components -------------------------------------------------------------
    cpu = info.cpu
    cards = [
        card(
            tr("comp.cpu"), "cpu", cpu.name,
            _bar(tr("perf.gaming_index"), a.cpu_index / 100, f"{a.cpu_index:.0f} / 100")
            + _kv([
                (tr("cpu.cores"), tr("cpu.cores_value", cores=cpu.cores, threads=cpu.threads)),
                (tr("cpu.base_clock"), fmt.mhz(cpu.base_clock_mhz)),
                (tr("cpu.l3"), f"{cpu.l3_kb / 1024:.0f} MB" if cpu.l3_kb else ""),
                (tr("cpu.socket"), cpu.socket),
                (tr("perf.cpu_limit"), f"~{a.cpu_cap:.0f} FPS"),
            ]),
        )
    ]
    for gpu in info.gpus:
        inner = ""
        if gpu is info.primary_gpu:
            inner += _bar(tr("perf.gaming_index"), a.gpu_index / 100, f"{a.gpu_index:.0f} / 100")
        inner += _kv([
            (tr("gpu.vendor"), gpu.vendor),
            (tr("gpu.vram"), fmt.mem_size(gpu.vram_bytes) if gpu.vram_bytes else ""),
            (tr("gpu.driver"), f"{gpu.driver_version} ({gpu.driver_date})" if gpu.driver_date else gpu.driver_version),
            (tr("perf.gpu_limit"), f"~{a.gpu_cap:.0f} FPS" if gpu is info.primary_gpu else ""),
        ])
        kind = tr("gpu.integrated") if gpu.integrated else tr("gpu.dedicated")
        cards.append(card(tr("comp.gpu"), "gpu", gpu.name, inner, f"<span class='chip'>{_e(kind)}</span>"))

    ram_rows = [
        (tr("ram.speed"), f"{ram.configured_mhz} MT/s"),
        (tr("ram.rated"), f"{ram.rated_mhz} MT/s" if ram.rated_mhz != ram.configured_mhz else ""),
        (tr("ram.slots"), tr("ram.slots_value", used=len(ram.modules), total=ram.total_slots)),
        (tr("ram.channels"), tr("ram.channel_" + ram.channel_mode)),
    ]
    for module in ram.modules:
        ram_rows.append((module.slot or tr("ram.module"), f"{fmt.mem_size(module.capacity_bytes)} · {module.manufacturer} {module.part_number}"))
    cards.append(card(tr("comp.ram"), "ram", f"{fmt.mem_size(ram.installed_bytes or ram.usable_bytes)} {ram.memory_type}", _kv(ram_rows)))

    display_inner = ""
    for d in info.displays:
        primary = f" <span class='chip'>{_e(tr('display.primary'))}</span>" if d.primary else ""
        display_inner += f"<div class='name' style='font-size:14px'>{_e(d.name)}{primary}</div>" + _kv([
            (tr("display.resolution"), fmt.resolution(d.width, d.height)),
            (tr("display.refresh"), f"{d.refresh_hz} Hz" + (f" ({tr('display.max')} {d.max_refresh_hz} Hz)" if d.max_refresh_hz > d.refresh_hz else "")),
            (tr("display.size"), f'{d.diagonal_in:.1f}"' if d.diagonal_in else ""),
            (tr("display.scale"), f"{d.scale_pct}%"),
        ])
    cards.append(card(tr("comp.display"), "monitor", tr("display.count", count=len(info.displays)), display_inner))

    storage_inner = ""
    for disk in info.disks:
        chips = f"<span class='chip {'danger' if disk.media == 'HDD' else ''}'>{_e(disk.media)}</span>"
        if disk.bus:
            chips += f"<span class='chip info'>{_e(disk.bus)}</span>"
        if disk.is_system:
            chips += f"<span class='chip'>{_e(tr('storage.system'))}</span>"
        storage_inner += f"<div style='margin-top:6px'><b>{_e(disk.model)}</b> {chips}</div>"
        for volume in disk.volumes:
            used = (volume.total_bytes - volume.free_bytes) / volume.total_bytes if volume.total_bytes else 0
            color = theme.DANGER if used > 0.9 else theme.WARN if used > 0.8 else None
            storage_inner += _bar(f"{volume.letter}:  {fmt.size(volume.total_bytes)}", used, tr("storage.free", free=fmt.size(volume.free_bytes)), color)
    total_storage = fmt.size(sum(d.size_bytes for d in info.disks))
    cards.append(card(tr("comp.storage"), "disk", total_storage, storage_inner))

    board = info.board
    cards.append(card(tr("comp.board"), "board", board.product, _kv([
        (tr("board.manufacturer"), board.manufacturer),
        (tr("board.chipset"), board.chipset),
        (tr("board.bios"), f"{board.bios_version} ({board.bios_date})" if board.bios_date else board.bios_version),
    ])))
    cards.append(card(tr("comp.os"), "os", info.os.name, _kv([
        (tr("os.version"), info.os.version),
        (tr("os.arch"), info.os.architecture),
        (tr("report.pc_name"), host),
    ])))

    # -- suggestions --------------------------------------------------------------
    def suggestion_html(sg: Suggestion) -> str:
        color = IMPACT_COLORS.get(sg.impact) if sg.kind == "upgrade" else KIND_COLORS.get(sg.kind, accent)
        chip_text = tr(f"impact.{sg.impact}") if sg.kind == "upgrade" else tr(f"kindlabel.{sg.kind}")
        change = ""
        if sg.current or sg.proposed:
            change = f"<div class='change'>{_e(tr('upgrade.now'))}: {_e(sg.current)}"
            change += f" &nbsp;➜&nbsp; <b>{_e(sg.proposed)}</b></div>" if sg.proposed else "</div>"
        extra = ""
        if sg.how_to:
            extra += f"<div class='how'><b>{_e(tr('upgrade.how_to'))}:</b> {_e(sg.how_to)}</div>"
        if sg.options:
            pln = a.currency == "PLN"

            def msrp_cell(o) -> str:
                if not pln:
                    return ""
                dev = o.entry.get("price_vs_msrp") if o.kind != "cpu_platform" else None
                return f"<td>{_e(fmt.deviation(dev))}<br><span class='lbl'>{_e(fmt.msrp_text(o.entry, a.fx)) if dev is not None else ''}</span></td>"

            rows = "".join(
                f"<tr class='{'rec' if o.recommended else ''}'><td>{_e(o.name)}{' ★' if o.recommended else ''}"
                f"<br><span class='lbl'>{_e(o.note)}</span></td><td>~{o.fps:.0f}</td>"
                f"<td>{fmt.percent(o.gain)}</td><td>{_e(fmt.money(o.price, a.currency))}</td>{msrp_cell(o)}</tr>"
                for o in sg.options
            )
            price_header = tr("opt.price") if pln else tr("opt.msrp")
            msrp_header = f"<th>{_e(tr('opt.vs_msrp'))}</th>" if pln else ""
            extra += (
                f"<table class='opts'><tr><th>{_e(tr('opt.model'))}</th><th>{_e(tr('opt.fps'))}</th>"
                f"<th>{_e(tr('opt.gain'))}</th><th>{_e(price_header)}</th>{msrp_header}</tr>{rows}</table>"
            )
            best = sg.recommended
            if best:
                why = explain(a, sg, best)
                items = "".join(f"<li>{_e(r)}</li>" for r in why.reasons) + "".join(f"<li class='caution'>{_e(c)}</li>" for c in why.cautions)
                extra += f"<div style='margin-top:8px'><b>{_e(tr('report.why', name=best.name))}</b><ul class='why'>{items}</ul></div>"
        side = ""
        if sg.gain_text:
            side += f"<div class='gain'>{_e(sg.gain_text)}</div><div class='lbl'>{_e(tr('upgrade.expected_gain'))}</div>"
        if sg.cost_min:
            cost_note = tr("upgrade.approx_cost") if a.currency == "PLN" else tr("upgrade.msrp_cost")
            side += f"<div class='cost'>{_e(fmt.money_range(sg.cost_min, sg.cost_max, a.currency))}</div><div class='lbl'>{_e(cost_note)}</div>"
        return f"""
<div class="sg" style="border-left-color:{color}">
  <div><h4>{_e(sg.title)} <span class="chip" style="color:{color}">{_e(chip_text)}</span></h4>
    <p>{_e(sg.body)}</p>{change}{extra}</div>
  <div class="side">{side}</div>
</div>"""

    suggestions = ""
    for kind in ("fix", "upgrade", "tip"):
        items = a.of_kind(kind)
        if items:
            hint = tr("report.upgrade_hint") if kind == "upgrade" else tr(f"section.{kind}_hint")
            suggestions += f"<h2>{_e(tr(f'section.{kind}'))}</h2><div class='hint'>{_e(hint)}</div>"
            suggestions += "".join(suggestion_html(sg) for sg in items)
    fine = a.of_kind("ok")
    if fine:
        rows = "".join(f"<tr><td>{_e(sg.title)}</td><td>{_e(sg.body)}</td></tr>" for sg in fine)
        suggestions += f"<h2>{_e(tr('section.ok'))}</h2><div class='card'><table class='kv'>{rows}</table></div>"

    if a.db_origin == "web":
        source_items = "".join(
            f"<li><a href='{_e(src.get('url', ''))}'>{_e(src['name'])}</a> - {_e(tr('settings.src_items', count=src.get('items', 0)) if src.get('ok') else (tr('settings.src_blocked') if src.get('error') == 'blocked' else src.get('error', '')))}</li>"
            for src in a.db_sources
        )
        data_sources = f"<p>{_e(tr('report.sources_web', date=a.db_built.replace('T', ' ')[:16]))}</p><ul class='src'>{source_items}</ul>"
    else:
        data_sources = f"<p>{_e(tr('db.footer_seed'))}</p>"

    res_rows = ""
    group = None
    for r in a.resolution_rows:
        if r.group != group:
            group = r.group
            res_rows += f"<tr class='grp'><td colspan='5'>{_e(tr('res.group_' + group.replace(':', '_')))}</td></tr>"
        native = f" <span class='chip'>{_e(tr('res.yours'))}</span>" if r.native else ""
        cls = "warn" if r.bottleneck != "balanced" else ""
        res_rows += (
            f"<tr class='{'rec' if r.native else ''}'><td>{_e(r.label)} <span class='lbl'>{fmt.resolution(r.width, r.height)}</span>{native}</td>"
            f"<td>~{r.cpu_cap:.0f}</td><td>~{r.gpu_cap:.0f}</td>"
            f"<td style='color:{theme.fps_color(r.fps)};font-weight:700'>~{r.fps:.0f} FPS</td>"
            f"<td><span class='chip {cls}'>{_e(tr(f'bottleneck.{r.bottleneck}_short'))}</span></td></tr>"
        )
    res_table = (
        f"<table class='opts'><tr><th>{_e(tr('res.resolution'))}</th><th>{_e(tr('res.cpu_limit'))}</th>"
        f"<th>{_e(tr('res.gpu_limit'))}</th><th>{_e(tr('res.fps'))}</th><th>{_e(tr('res.limited_by'))}</th></tr>{res_rows}</table>"
    )

    bottleneck = f"""
<div class="card">
  <p style="margin-top:0">{_e(tr(f"bottleneck.{a.bottleneck}_text", res=fmt.resolution(a.width, a.height)))}</p>
  {_bar(tr("bottleneck.cpu_bar", cpu=a.cpu_name), a.cpu_cap / max(a.cpu_cap, a.gpu_cap, 165) / 1.05, f"~{a.cpu_cap:.0f} FPS", theme.WARN if a.bottleneck == "cpu" else None)}
  {_bar(tr("bottleneck.gpu_bar", gpu=a.gpu_name, res=fmt.resolution(a.width, a.height)), a.gpu_cap / max(a.cpu_cap, a.gpu_cap, 165) / 1.05, f"~{a.gpu_cap:.0f} FPS", theme.WARN if a.bottleneck == "gpu" else None)}
  <h3 style="margin-top:14px">{_e(tr("bottleneck.table_title"))}</h3>
  {res_table}
  <p class="hint" style="margin-top:8px">{_e(tr("bottleneck.table_hint"))}</p>
  <div class="note">{_e(tr("bottleneck.disclaimer"))}</div>
</div>"""

    logo = icons.LOGO_SVG.replace("<svg ", "<svg width='46' height='46' ", 1)
    return f"""<!DOCTYPE html>
<html lang="{language()}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(tr("report.doc_title", host=host))}</title><style>{CSS}</style></head>
<body><div class="wrap">
<header>{logo}<div><h1>Hardware<span>Hawk</span></h1>
  <div style="color:var(--muted)">{_e(tr("report.heading"))}</div></div>
  <div class="meta">{_e(tr("report.generated"))}: {generated}<br>{_e(tr("report.pc_name"))}: {_e(host)}<br>{_e(info.os.name)}</div>
</header>
{hero}
<h2>{_e(tr("report.components"))}</h2>
<div class="grid">{''.join(cards)}</div>
{_details_html(info, cpuz_reading, hide_pc_name)}
<h2>{_e(tr("bottleneck.title"))}</h2>
{bottleneck}
{suggestions}
<h2>{_e(tr("report.sources"))}</h2>
<div class="card">{data_sources}</div>
<footer><span>{APP_NAME} {__version__} · {_e(tr("db.footer_short", updated=a.db_built[:10]))}</span>
<a href="{REPO_URL}">{REPO_URL.replace("https://", "")}</a></footer>
</div></body></html>"""
