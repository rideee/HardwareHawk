"""Human friendly number formatting shared by the UI and the report."""

import re

from . import i18n

GIB = 1024 ** 3


def gib(value_bytes: int) -> float:
    return value_bytes / GIB


def size(value_bytes: int) -> str:
    """Format bytes as GB / TB (decimal for disks feels natural to users)."""
    if value_bytes >= 1000 ** 4:
        return f"{value_bytes / 1000 ** 4:.1f} TB"
    if value_bytes < 1000 ** 3:
        return f"{value_bytes / 1000 ** 2:.0f} MB"
    return f"{value_bytes / 1000 ** 3:.0f} GB"


def mem_size(value_bytes: int) -> str:
    """Format memory (binary units, shown as GB like Windows does)."""
    gb = value_bytes / GIB
    return f"{gb:.0f} GB" if gb >= 1 else f"{value_bytes / 1024 ** 2:.0f} MB"


def money(amount: float | None, currency: str) -> str:
    if not amount:
        return "—"
    if currency == "PLN":
        return f"{amount:,.0f} zł".replace(",", " ")
    return f"${amount:,.0f}"


def money_range(low: float | None, high: float | None, currency: str) -> str:
    if low and high and abs(high - low) > 1:
        return f"{money(low, currency)} – {money(high, currency)}"
    return money(low or high, currency)


def percent(value: float, signed: bool = True) -> str:
    sign = "+" if signed and value > 0 else ""
    return f"{sign}{value * 100:.0f}%"


def mhz(value: int) -> str:
    return f"{value / 1000:.2f} GHz" if value >= 1000 else f"{value} MHz"


def resolution(width: int, height: int) -> str:
    return f"{width}×{height}"


_MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
_MONTHS_PL = ["styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień"]


def month_year(text: str) -> str:
    """'April 13, 2023' / 'Sep 6, 2023' -> 'kwiecień 2023' (PL) or 'April 2023'; 'Q2 2022' stays as it is."""
    year = re.search(r"\b(19|20)\d{2}\b", text or "")
    month = next((i for i, name in enumerate(_MONTHS_EN) if re.search(rf"\b{name[:3]}", text or "", re.I)), None)
    if not year:
        return text or ""
    if month is None:
        return text.strip()
    months = _MONTHS_PL if i18n.language() == "pl" else _MONTHS_EN
    return f"{months[month]} {year.group()}"


def yes_no(value: bool) -> str:
    return i18n.tr("common.yes") if value else i18n.tr("common.no")


def msrp_text(entry: dict, fx: dict) -> str:
    """'$599 ≈ 3 004 zł' (PLN equivalent incl. VAT when an exchange rate is known)."""
    usd = entry.get("msrp_usd")
    if not usd:
        return ""
    if entry.get("msrp_pln") and fx:
        return f"{money(usd, 'USD')} ≈ {money(entry['msrp_pln'], 'PLN')}"
    return money(usd, "USD")


def deviation(value: float | None) -> str:
    """Signed percentage of a price vs the suggested price, e.g. '+48%' / '−5%'."""
    if value is None:
        return "—"
    return f"+{value * 100:.0f}%" if value >= 0 else f"\u2212{abs(value) * 100:.0f}%"
