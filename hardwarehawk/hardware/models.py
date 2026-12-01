"""Plain data containers describing the detected hardware."""

from dataclasses import asdict, dataclass, field


@dataclass
class CpuInfo:
    name: str = "Unknown CPU"
    manufacturer: str = ""
    cores: int = 0
    threads: int = 0
    base_clock_mhz: int = 0
    current_clock_mhz: int = 0
    l2_kb: int = 0
    l3_kb: int = 0
    socket: str = ""
    architecture: str = ""


@dataclass
class GpuInfo:
    name: str = "Unknown GPU"
    vendor: str = ""
    vram_bytes: int = 0
    driver_version: str = ""
    driver_date: str = ""
    integrated: bool = False


@dataclass
class RamModule:
    capacity_bytes: int = 0
    speed_mhz: int = 0
    configured_mhz: int = 0
    rated_mhz: int = 0
    manufacturer: str = ""
    part_number: str = ""
    memory_type: str = ""
    slot: str = ""


@dataclass
class RamInfo:
    installed_bytes: int = 0
    usable_bytes: int = 0
    memory_type: str = ""
    configured_mhz: int = 0
    rated_mhz: int = 0
    total_slots: int = 0
    modules: list[RamModule] = field(default_factory=list)

    @property
    def channel_mode(self) -> str:
        count = len(self.modules)
        if count >= 2:
            return "dual"
        return "single" if count == 1 else "unknown"


@dataclass
class BoardInfo:
    manufacturer: str = ""
    product: str = ""
    chipset: str = ""
    bios_version: str = ""
    bios_date: str = ""


@dataclass
class VolumeInfo:
    letter: str = ""
    total_bytes: int = 0
    free_bytes: int = 0


@dataclass
class DiskInfo:
    model: str = ""
    size_bytes: int = 0
    media: str = "Unknown"  # SSD / HDD / Unknown
    bus: str = ""  # NVMe / SATA / USB ...
    is_system: bool = False
    volumes: list[VolumeInfo] = field(default_factory=list)


@dataclass
class DisplayInfo:
    name: str = "Display"
    width: int = 0
    height: int = 0
    refresh_hz: int = 0
    max_refresh_hz: int = 0
    max_width: int = 0
    max_height: int = 0
    bits_per_pixel: int = 0
    diagonal_in: float = 0.0
    scale_pct: int = 100
    primary: bool = False


@dataclass
class OsInfo:
    name: str = ""
    version: str = ""
    build: str = ""
    architecture: str = ""
    hostname: str = ""
    boot_time: float = 0.0


@dataclass
class SystemInfo:
    cpu: CpuInfo = field(default_factory=CpuInfo)
    gpus: list[GpuInfo] = field(default_factory=list)
    ram: RamInfo = field(default_factory=RamInfo)
    board: BoardInfo = field(default_factory=BoardInfo)
    disks: list[DiskInfo] = field(default_factory=list)
    displays: list[DisplayInfo] = field(default_factory=list)
    os: OsInfo = field(default_factory=OsInfo)
    scanned_at: str = ""
    details: dict = field(default_factory=dict)  # CPU-Z style details, see hardware/details.py

    @property
    def primary_gpu(self) -> GpuInfo:
        """The dedicated GPU if present, otherwise the first adapter."""
        dedicated = [gpu for gpu in self.gpus if not gpu.integrated]
        if dedicated:
            return max(dedicated, key=lambda gpu: gpu.vram_bytes)
        return self.gpus[0] if self.gpus else GpuInfo()

    @property
    def primary_display(self) -> DisplayInfo:
        for display in self.displays:
            if display.primary:
                return display
        return self.displays[0] if self.displays else DisplayInfo(width=1920, height=1080, refresh_hz=60)

    def to_dict(self) -> dict:
        return asdict(self)
