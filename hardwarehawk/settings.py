"""Persistent user preferences backed by QSettings (Windows registry)."""

from PySide6.QtCore import QByteArray, QSettings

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

    # -- simulator ------------------------------------------------------------
    @property
    def sim_config(self) -> dict | None:
        """Last components chosen on the Simulator tab (the simulation itself is never on at start)."""
        import json

        try:
            data = json.loads(str(self._store.value("sim_config", "")))
            return data if isinstance(data, dict) else None
        except ValueError:
            return None

    @sim_config.setter
    def sim_config(self, value: dict) -> None:
        import json

        self._store.setValue("sim_config", json.dumps(value))

    # -- interface scale ---------------------------------------------------
    @property
    def ui_scale(self) -> int:
        """Interface scale in percent (applied at start through QT_SCALE_FACTOR)."""
        try:
            return int(self._store.value("ui_scale", 100))
        except (TypeError, ValueError):
            return 100

    @ui_scale.setter
    def ui_scale(self, value: int) -> None:
        self._store.setValue("ui_scale", int(value))

    # -- main window --------------------------------------------------------
    @property
    def window_geometry(self) -> QByteArray | None:
        """Size, position and maximized state of the main window (QWidget.saveGeometry)."""
        value = self._store.value("window_geometry")
        return value if isinstance(value, QByteArray) and not value.isEmpty() else None

    @window_geometry.setter
    def window_geometry(self, value: QByteArray) -> None:
        self._store.setValue("window_geometry", value)

    def sync(self) -> None:
        self._store.sync()

    # -- CPU-Z --------------------------------------------------------------
    @property
    def cpuz_consent(self) -> bool:
        """The user agreed to download CPU-Z (enables update checks)."""
        return bool(self._store.value("cpuz_consent", False, type=bool))

    @cpuz_consent.setter
    def cpuz_consent(self, value: bool) -> None:
        self._store.setValue("cpuz_consent", bool(value))

    # -- privacy ----------------------------------------------------------
    @property
    def hide_pc_name(self) -> bool:
        return bool(self._store.value("hide_pc_name", False, type=bool))

    @hide_pc_name.setter
    def hide_pc_name(self, value: bool) -> None:
        self._store.setValue("hide_pc_name", bool(value))
