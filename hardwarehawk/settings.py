"""Persistent user preferences backed by QSettings (Windows registry)."""

from PySide6.QtCore import QSettings

from . import i18n


class AppSettings:
    def __init__(self) -> None:
        self._store = QSettings("HardwareHawk", "HardwareHawk")

    # -- language ---------------------------------------------------------
    @property
    def language(self) -> str:
        return str(self._store.value("language", "auto"))

    @language.setter
    def language(self, value: str) -> None:
        self._store.setValue("language", value)

    # -- currency ---------------------------------------------------------
    @property
    def currency(self) -> str:
        return str(self._store.value("currency", "auto"))

    @currency.setter
    def currency(self, value: str) -> None:
        self._store.setValue("currency", value)

    def effective_currency(self) -> str:
        """Resolve 'auto' to PLN for Polish UI, USD otherwise."""
        if self.currency in ("PLN", "USD"):
            return self.currency
        return "PLN" if i18n.language() == "pl" else "USD"

    # -- online database --------------------------------------------------
    @property
    def auto_update_db(self) -> bool:
        return bool(self._store.value("auto_update_db", True, type=bool))

    @auto_update_db.setter
    def auto_update_db(self, value: bool) -> None:
        self._store.setValue("auto_update_db", bool(value))

    # -- privacy ----------------------------------------------------------
    @property
    def hide_pc_name(self) -> bool:
        return bool(self._store.value("hide_pc_name", False, type=bool))

    @hide_pc_name.setter
    def hide_pc_name(self, value: bool) -> None:
        self._store.setValue("hide_pc_name", bool(value))
