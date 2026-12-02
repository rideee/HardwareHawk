"""Graphics card details read from Windows and the installed graphics drivers.

Everything here is read-only, needs no administrator rights and no extra software:

* SetupAPI device properties - PCI Express link speed / width (any vendor).
* Display class registry key - video BIOS version and memory size (any vendor).
* NVML (nvml.dll, part of the NVIDIA driver) - memory bus width, CUDA cores, architecture,
  BAR1 size (= Resizable BAR state).
* NVAPI (nvapi64.dll, NVIDIA driver) - memory type and memory chip manufacturer. These two
  calls are not part of the public NVAPI SDK (same IDs as used by common tuning tools), so a
  failing call simply leaves the field empty.
* Vulkan (vulkan-1.dll) - API version and whether the CPU can map the whole VRAM (Resizable
  BAR / Smart Access Memory), vendor independent.
* AMD ADL (atiadlxx.dll) - memory type, VRAM manufacturer, visible VRAM (Smart Access Memory).
* Intel Level Zero Sysman (ze_loader.dll) - memory type and bus width of Arc cards.

Every source fails independently; a missing driver DLL just means fewer fields.
"""

from __future__ import annotations

import ctypes
import logging
import os
import re
import winreg
from ctypes import POINTER, Structure, byref, c_char, c_int, c_uint, c_uint8, c_uint32, c_ulonglong, c_void_p, sizeof
from ctypes import wintypes

log = logging.getLogger(__name__)
SYSTEM32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")


def _safe(func, default):
    try:
        return func()
    except Exception as error:  # noqa: BLE001 - every source is optional
        log.info("GPU probe %s unavailable: %s", getattr(func, "__name__", func), error)
        return default


def _dll(name: str):
    path = os.path.join(SYSTEM32, name)
    return ctypes.WinDLL(path) if os.path.exists(path) else None


def _key(vendor: int | str, device: int | str) -> str:
    """'10de:2786' (lower-case hex)."""
    if isinstance(vendor, int):
        vendor = f"{vendor:04x}"
    if isinstance(device, int):
        device = f"{device:04x}"
    return f"{vendor.lower()}:{device.lower()}"


# ---------------------------------------------------------------------------
# PCI Express link (SetupAPI device properties)
# ---------------------------------------------------------------------------
class _GUID(Structure):
    _fields_ = [("Data1", c_uint32), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort), ("Data4", c_uint8 * 8)]

    @classmethod
    def parse(cls, text: str) -> "_GUID":
        import uuid

        value = uuid.UUID(text)
        guid = cls()
        guid.Data1, guid.Data2, guid.Data3 = value.fields[0], value.fields[1], value.fields[2]
        guid.Data4[:] = list(value.bytes[8:])
        return guid


class _DevInfoData(Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", _GUID), ("DevInst", wintypes.DWORD), ("Reserved", ctypes.c_size_t)]


class _DevPropKey(Structure):
    _fields_ = [("fmtid", _GUID), ("pid", c_uint32)]


_DISPLAY_CLASS = "4d36e968-e325-11ce-bfc1-08002be10318"
_PCI_PROPS = "3ab22e31-8264-4b4e-9af5-a8d2d8e33e62"  # DEVPKEY_PciDevice_*
PCIE_GEN = {1: "1.1", 2: "2.0", 3: "3.0", 4: "4.0", 5: "5.0", 6: "6.0", 7: "7.0"}


def pcie_links() -> dict[str, dict]:
    """{"PCI\\VEN_10DE&DEV_2786&...": {"gen": 4, "width": 16, "max_gen": 4, "max_width": 16}}"""
    setupapi = ctypes.WinDLL("setupapi")
    setupapi.SetupDiGetClassDevsW.restype = c_void_p
    setupapi.SetupDiGetClassDevsW.argtypes = [POINTER(_GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    setupapi.SetupDiEnumDeviceInfo.argtypes = [c_void_p, wintypes.DWORD, POINTER(_DevInfoData)]
    setupapi.SetupDiGetDeviceInstanceIdW.argtypes = [c_void_p, POINTER(_DevInfoData), wintypes.LPWSTR, wintypes.DWORD, POINTER(wintypes.DWORD)]
    setupapi.SetupDiGetDevicePropertyW.argtypes = [
        c_void_p, POINTER(_DevInfoData), POINTER(_DevPropKey), POINTER(c_uint32), c_void_p, wintypes.DWORD, POINTER(wintypes.DWORD), wintypes.DWORD,
    ]
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [c_void_p]
    guid = _GUID.parse(_DISPLAY_CLASS)
    handle = setupapi.SetupDiGetClassDevsW(byref(guid), None, None, 0x2)  # DIGCF_PRESENT
    if not handle or handle == ctypes.c_void_p(-1).value:
        return {}
    result: dict[str, dict] = {}
    try:
        index = 0
        while True:
            data = _DevInfoData()
            data.cbSize = sizeof(_DevInfoData)
            if not setupapi.SetupDiEnumDeviceInfo(handle, index, byref(data)):
                break
            index += 1
            buffer = ctypes.create_unicode_buffer(512)
            if not setupapi.SetupDiGetDeviceInstanceIdW(handle, byref(data), buffer, 512, None):
                continue
            values = {}
            for name, pid in (("gen", 9), ("width", 10), ("max_gen", 11), ("max_width", 12)):
                key = _DevPropKey(_GUID.parse(_PCI_PROPS), pid)
                prop_type, value = c_uint32(), c_uint32()
                if setupapi.SetupDiGetDevicePropertyW(handle, byref(data), byref(key), byref(prop_type), byref(value), 4, None, 0):
                    values[name] = int(value.value)
            if values:
                result[buffer.value.upper()] = values
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(handle)
    return result


# ---------------------------------------------------------------------------
# Registry (display class key written by the driver)
# ---------------------------------------------------------------------------
def _reg_text(value) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-16-le", errors="ignore")
    return str(value or "").strip("\x00 ").strip()


def registry_info() -> dict[str, dict]:
    """{"10de:2786": {"bios": "...", "vram_bytes": ...}}"""
    result: dict[str, dict] = {}
    base = r"SYSTEM\CurrentControlSet\Control\Class\{" + _DISPLAY_CLASS + "}"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
        for index in range(64):
            try:
                name = winreg.EnumKey(root, index)
            except OSError:
                break
            if not name.isdigit():
                continue
            try:
                with winreg.OpenKey(root, name) as key:
                    def read(value_name: str):
                        try:
                            return winreg.QueryValueEx(key, value_name)[0]
                        except OSError:
                            return None

                    match = re.search(r"ven_([0-9a-f]{4})&dev_([0-9a-f]{4})", str(read("MatchingDeviceId") or ""), re.I)
                    if not match:
                        continue
                    entry = {"bios": _reg_text(read("HardwareInformation.BiosString"))}
                    memory = read("HardwareInformation.qwMemorySize") or read("HardwareInformation.MemorySize")
                    if isinstance(memory, bytes):
                        memory = int.from_bytes(memory[:8], "little")
                    if memory:
                        entry["vram_bytes"] = int(memory)
                    result.setdefault(_key(match.group(1), match.group(2)), entry)
            except OSError:
                continue
    return result


# ---------------------------------------------------------------------------
# NVIDIA: NVML
# ---------------------------------------------------------------------------
NV_ARCHITECTURES = {2: "Kepler", 3: "Maxwell", 4: "Pascal", 5: "Volta", 6: "Turing", 7: "Ampere", 8: "Ada Lovelace", 9: "Hopper", 10: "Blackwell"}


class _NvmlPci(Structure):
    _fields_ = [("busIdLegacy", c_char * 16), ("domain", c_uint), ("bus", c_uint), ("device", c_uint),
                ("pciDeviceId", c_uint), ("pciSubSystemId", c_uint), ("busId", c_char * 32)]


class _NvmlBar1(Structure):
    _fields_ = [("total", c_ulonglong), ("free", c_ulonglong), ("used", c_ulonglong)]


def nvml_info() -> dict[str, list[dict]]:
    nvml = _dll("nvml.dll")
    if nvml is None or nvml.nvmlInit_v2() != 0:
        return {}
    result: dict[str, list[dict]] = {}
    try:
        count = c_uint()
        nvml.nvmlDeviceGetCount_v2(byref(count))
        for index in range(count.value):
            handle = c_void_p()
            if nvml.nvmlDeviceGetHandleByIndex_v2(index, byref(handle)) != 0:
                continue
            pci = _NvmlPci()
            if nvml.nvmlDeviceGetPciInfo_v3(handle, byref(pci)) != 0:
                continue
            entry: dict = {}
            value = c_uint()
            if nvml.nvmlDeviceGetMemoryBusWidth(handle, byref(value)) == 0 and value.value:
                entry["bus_width"] = value.value
            if nvml.nvmlDeviceGetNumGpuCores(handle, byref(value)) == 0 and value.value:
                entry["shaders"] = value.value
            if nvml.nvmlDeviceGetArchitecture(handle, byref(value)) == 0:
                entry["architecture"] = NV_ARCHITECTURES.get(value.value, "")
            bar1 = _NvmlBar1()
            if nvml.nvmlDeviceGetBAR1MemoryInfo(handle, byref(bar1)) == 0 and bar1.total:
                entry["bar1_bytes"] = int(bar1.total)
            buffer = ctypes.create_string_buffer(96)
            if nvml.nvmlDeviceGetVbiosVersion(handle, buffer, 96) == 0:
                entry["vbios"] = buffer.value.decode(errors="ignore")
            device_id = pci.pciDeviceId
            result.setdefault(_key(device_id & 0xFFFF, device_id >> 16), []).append(entry)
    finally:
        nvml.nvmlShutdown()
    return result


# ---------------------------------------------------------------------------
# NVIDIA: NVAPI (memory type and maker)
# ---------------------------------------------------------------------------
NV_RAM_TYPES = {8: "GDDR5", 10: "GDDR5X", 11: "LPDDR3", 12: "LPDDR4", 13: "LPDDR5", 14: "GDDR6", 15: "GDDR6X", 16: "GDDR7"}
NV_RAM_MAKERS = {1: "Samsung", 2: "Qimonda", 3: "Elpida", 4: "Etron", 5: "Nanya", 6: "SK hynix", 7: "Mosel", 8: "Winbond", 9: "Elite", 10: "Micron"}


def nvapi_memory() -> dict[str, list[dict]]:
    nvapi = _dll("nvapi64.dll")
    if nvapi is None:
        return {}
    query = nvapi.nvapi_QueryInterface
    query.restype = c_void_p
    query.argtypes = [c_uint]

    def function(interface_id: int, *argtypes):
        pointer = query(interface_id)
        return ctypes.CFUNCTYPE(c_int, *argtypes)(pointer) if pointer else None

    initialize = function(0x0150E828)
    enumerate_gpus = function(0xE5AC921F, POINTER(c_void_p * 64), POINTER(c_uint))
    pci_ids = function(0x2DDFB66E, c_void_p, POINTER(c_uint), POINTER(c_uint), POINTER(c_uint), POINTER(c_uint))
    ram_type = function(0x57F7CAAC, c_void_p, POINTER(c_uint))
    ram_maker = function(0x42AEA16A, c_void_p, POINTER(c_uint))
    if not (initialize and enumerate_gpus and pci_ids) or initialize() != 0:
        return {}
    handles, count = (c_void_p * 64)(), c_uint()
    if enumerate_gpus(byref(handles), byref(count)) != 0:
        return {}
    result: dict[str, list[dict]] = {}
    for index in range(count.value):
        handle = handles[index]
        device, subsystem, revision, external = c_uint(), c_uint(), c_uint(), c_uint()
        if pci_ids(handle, byref(device), byref(subsystem), byref(revision), byref(external)) != 0:
            continue
        entry: dict = {}
        value = c_uint()
        if ram_type and ram_type(handle, byref(value)) == 0 and value.value in NV_RAM_TYPES:
            entry["mem_type"] = NV_RAM_TYPES[value.value]
        if ram_maker and ram_maker(handle, byref(value)) == 0 and value.value in NV_RAM_MAKERS:
            entry["mem_vendor"] = NV_RAM_MAKERS[value.value]
        result.setdefault(_key(device.value & 0xFFFF, device.value >> 16), []).append(entry)
    return result


# ---------------------------------------------------------------------------
# Vulkan (any vendor): API version and Resizable BAR
# ---------------------------------------------------------------------------
class _VkApplicationInfo(Structure):
    _fields_ = [("sType", c_int), ("pNext", c_void_p), ("pApplicationName", ctypes.c_char_p), ("applicationVersion", c_uint32),
                ("pEngineName", ctypes.c_char_p), ("engineVersion", c_uint32), ("apiVersion", c_uint32)]


class _VkInstanceCreateInfo(Structure):
    _fields_ = [("sType", c_int), ("pNext", c_void_p), ("flags", c_uint32), ("pApplicationInfo", POINTER(_VkApplicationInfo)),
                ("enabledLayerCount", c_uint32), ("ppEnabledLayerNames", c_void_p),
                ("enabledExtensionCount", c_uint32), ("ppEnabledExtensionNames", c_void_p)]


class _VkMemoryType(Structure):
    _fields_ = [("propertyFlags", c_uint32), ("heapIndex", c_uint32)]


class _VkMemoryHeap(Structure):
    _fields_ = [("size", c_ulonglong), ("flags", c_uint32)]


class _VkMemoryProperties(Structure):
    _fields_ = [("memoryTypeCount", c_uint32), ("memoryTypes", _VkMemoryType * 32),
                ("memoryHeapCount", c_uint32), ("memoryHeaps", _VkMemoryHeap * 16)]


def vulkan_devices() -> dict[str, list[dict]]:
    """{"10de:2786": [{"api": "1.4.357", "rebar": True}]} - discrete GPUs report rebar True / False."""
    # Overlay / capture layers are not needed for a quick query and can only cause trouble.
    os.environ.setdefault("VK_LOADER_LAYERS_DISABLE", "~implicit~")
    vulkan = _dll("vulkan-1.dll")
    if vulkan is None:
        return {}
    app = _VkApplicationInfo(0, None, b"HardwareHawk", 1, b"HardwareHawk", 1, (1 << 22) | (1 << 12))
    create = _VkInstanceCreateInfo(1, None, 0, ctypes.pointer(app), 0, None, 0, None)
    instance = c_void_p()
    if vulkan.vkCreateInstance(byref(create), None, byref(instance)) != 0:
        return {}
    result: dict[str, list[dict]] = {}
    try:
        count = c_uint32()
        vulkan.vkEnumeratePhysicalDevices(instance, byref(count), None)
        devices = (c_void_p * count.value)()
        vulkan.vkEnumeratePhysicalDevices(instance, byref(count), devices)
        for device in devices[:count.value]:
            properties = (c_uint8 * 4096)()
            vulkan.vkGetPhysicalDeviceProperties(c_void_p(device), properties)
            api, _driver, vendor, device_id, device_type = (int.from_bytes(bytes(properties[i:i + 4]), "little") for i in range(0, 20, 4))
            memory = _VkMemoryProperties()
            vulkan.vkGetPhysicalDeviceMemoryProperties(c_void_p(device), byref(memory))
            entry = {"api": f"{api >> 22}.{(api >> 12) & 0x3FF}.{api & 0xFFF}"}
            if device_type == 2:  # VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
                heaps = [memory.memoryHeaps[i] for i in range(memory.memoryHeapCount)]
                vram = max((h.size for h in heaps if h.flags & 1), default=0)
                mappable = [heaps[t.heapIndex].size for t in memory.memoryTypes[:memory.memoryTypeCount]
                            if t.propertyFlags & 0x3 == 0x3 and t.heapIndex < len(heaps)]
                if vram:
                    entry["rebar"] = any(size >= vram * 0.9 for size in mappable)
            result.setdefault(_key(vendor, device_id), []).append(entry)
    finally:
        vulkan.vkDestroyInstance(instance, None)
    return result


# ---------------------------------------------------------------------------
# AMD: ADL
# ---------------------------------------------------------------------------
class _AdlAdapterInfo(Structure):
    _fields_ = [("iSize", c_int), ("iAdapterIndex", c_int), ("strUDID", c_char * 256), ("iBusNumber", c_int), ("iDeviceNumber", c_int),
                ("iFunctionNumber", c_int), ("iVendorID", c_int), ("strAdapterName", c_char * 256), ("strDisplayName", c_char * 256),
                ("iPresent", c_int), ("iExist", c_int), ("strDriverPath", c_char * 256), ("strDriverPathExt", c_char * 256),
                ("strPNPString", c_char * 256), ("iOSDisplayIndex", c_int)]


class _AdlMemoryInfo2(Structure):
    _fields_ = [("iMemorySize", ctypes.c_longlong), ("strMemoryType", c_char * 256), ("iMemoryBandwidth", ctypes.c_longlong),
                ("iHyperMemorySize", ctypes.c_longlong), ("iInvisibleMemorySize", ctypes.c_longlong), ("iVisibleMemorySize", ctypes.c_longlong)]


AMD_VRAM_VENDORS = {1: "Samsung", 2: "Infineon", 3: "Elpida", 4: "Etron", 5: "Nanya", 6: "SK hynix", 7: "Mosel", 8: "Winbond", 9: "ESMT", 15: "Micron"}
_ADL_MALLOC = ctypes.CFUNCTYPE(c_void_p, c_int)
_adl_buffers: list = []


@_ADL_MALLOC
def _adl_malloc(size: int) -> int:
    buffer = ctypes.create_string_buffer(size)
    _adl_buffers.append(buffer)  # ADL keeps using the memory - never freed during the process lifetime
    return ctypes.addressof(buffer)


def adl_info() -> dict[str, list[dict]]:
    adl = _dll("atiadlxx.dll")
    if adl is None:
        return {}
    context = c_void_p()
    if adl.ADL2_Main_Control_Create(_adl_malloc, 1, byref(context)) != 0:
        return {}
    result: dict[str, list[dict]] = {}
    try:
        count = c_int()
        adl.ADL2_Adapter_NumberOfAdapters_Get(context, byref(count))
        if count.value <= 0:
            return {}
        adapters = (_AdlAdapterInfo * count.value)()
        if adl.ADL2_Adapter_AdapterInfo_Get(context, adapters, sizeof(adapters)) != 0:
            return {}
        seen: set[int] = set()
        for adapter in adapters:
            if adapter.iBusNumber in seen or adapter.iVendorID not in (0x1002, 1002):
                continue
            seen.add(adapter.iBusNumber)
            match = re.search(rb"DEV_([0-9A-F]{4})", adapter.strPNPString, re.I)
            if not match:
                continue
            entry: dict = {}
            memory = _AdlMemoryInfo2()
            if hasattr(adl, "ADL2_Adapter_MemoryInfo2_Get") and adl.ADL2_Adapter_MemoryInfo2_Get(context, adapter.iAdapterIndex, byref(memory)) == 0:
                kind = memory.strMemoryType.decode(errors="ignore").strip()
                if kind:
                    entry["mem_type"] = kind.upper()
                if memory.iMemorySize and memory.iVisibleMemorySize:
                    entry["rebar"] = memory.iVisibleMemorySize >= memory.iMemorySize * 0.9
            vendor = c_int()
            if hasattr(adl, "ADL2_Adapter_VRAMVendor_Get") and adl.ADL2_Adapter_VRAMVendor_Get(context, adapter.iAdapterIndex, byref(vendor)) == 0:
                if vendor.value in AMD_VRAM_VENDORS:
                    entry["mem_vendor"] = AMD_VRAM_VENDORS[vendor.value]
            result.setdefault(_key(0x1002, match.group(1).decode()), []).append(entry)
    finally:
        adl.ADL2_Main_Control_Destroy(context)
    return result


# ---------------------------------------------------------------------------
# Intel: Level Zero Sysman
# ---------------------------------------------------------------------------
ZE_MEM_TYPES = {0: "HBM", 1: "DDR", 2: "DDR3", 3: "DDR4", 4: "DDR5", 5: "LPDDR", 6: "LPDDR3", 7: "LPDDR4", 8: "LPDDR5",
                14: "GDDR4", 15: "GDDR5", 16: "GDDR5X", 17: "GDDR6", 18: "GDDR6X", 19: "GDDR7"}


class _ZesMemProperties(Structure):
    _fields_ = [("stype", c_int), ("pNext", c_void_p), ("type", c_int), ("onSubdevice", c_uint8), ("subdeviceId", c_uint32),
                ("location", c_int), ("physicalSize", c_ulonglong), ("busWidth", ctypes.c_int32), ("numChannels", ctypes.c_int32)]


def level_zero_info() -> dict[str, list[dict]]:
    loader = _dll("ze_loader.dll")
    if loader is None or loader.zesInit(0) != 0:
        return {}
    result: dict[str, list[dict]] = {}
    count = c_uint32()
    loader.zesDriverGet(byref(count), None)
    drivers = (c_void_p * count.value)()
    loader.zesDriverGet(byref(count), drivers)
    for driver in drivers[:count.value]:
        device_count = c_uint32()
        loader.zesDeviceGet(c_void_p(driver), byref(device_count), None)
        devices = (c_void_p * device_count.value)()
        loader.zesDeviceGet(c_void_p(driver), byref(device_count), devices)
        for device in devices[:device_count.value]:
            properties = (c_uint8 * 4096)()
            ctypes.memmove(properties, (c_uint32 * 1)(1), 4)  # ZES_STRUCTURE_TYPE_DEVICE_PROPERTIES
            ctypes.memmove(ctypes.addressof(properties) + 16, (c_uint32 * 1)(3), 4)  # ZE_STRUCTURE_TYPE_DEVICE_PROPERTIES
            if loader.zesDeviceGetProperties(c_void_p(device), properties) != 0:
                continue
            vendor = int.from_bytes(bytes(properties[36:40]), "little")
            device_id = int.from_bytes(bytes(properties[40:44]), "little")
            entry: dict = {}
            module_count = c_uint32()
            loader.zesDeviceEnumMemoryModules(c_void_p(device), byref(module_count), None)
            modules = (c_void_p * module_count.value)()
            loader.zesDeviceEnumMemoryModules(c_void_p(device), byref(module_count), modules)
            for module in modules[:module_count.value]:
                memory = _ZesMemProperties()
                memory.stype = 0xB  # ZES_STRUCTURE_TYPE_MEM_PROPERTIES
                if loader.zesMemoryGetProperties(c_void_p(module), byref(memory)) == 0 and memory.location == 1:  # device memory
                    if memory.type in ZE_MEM_TYPES:
                        entry["mem_type"] = ZE_MEM_TYPES[memory.type]
                    if 16 <= memory.busWidth <= 8192:
                        entry["bus_width"] = memory.busWidth
                    break
            result.setdefault(_key(vendor, device_id), []).append(entry)
    return result


# ---------------------------------------------------------------------------
# Merge
# ---------------------------------------------------------------------------
def enrich(gpus: list[dict]) -> None:
    """Add a "probe" dict to every adapter from gpu_details() (matched by PCI device ID, in order)."""
    if not gpus:
        return
    links = _safe(pcie_links, {})
    registry = _safe(registry_info, {})
    vendors = {gpu.get("device_id", "")[:4].lower() for gpu in gpus}
    sources = [_safe(vulkan_devices, {})]
    if "10de" in vendors:
        sources += [_safe(nvml_info, {}), _safe(nvapi_memory, {})]
    if "1002" in vendors:
        sources.append(_safe(adl_info, {}))
    if "8086" in vendors:
        sources.append(_safe(level_zero_info, {}))
    seen: dict[str, int] = {}
    for gpu in gpus:
        key = gpu.get("device_id", "").lower()
        if not key:
            continue
        order = seen.get(key, 0)
        seen[key] = order + 1
        probe: dict = {}
        for source in sources:
            items = source.get(key) or []
            if order < len(items):
                for name, value in items[order].items():
                    probe.setdefault(name, value)
        reg = registry.get(key, {})
        if reg.get("bios"):
            probe.setdefault("bios", reg["bios"])
        if reg.get("vram_bytes"):
            probe["vram_bytes"] = reg["vram_bytes"]
        if "bar1_bytes" in probe and reg.get("vram_bytes"):
            # NVIDIA: BAR1 covering (almost) the whole VRAM means Resizable BAR is active.
            probe["rebar"] = probe["bar1_bytes"] >= reg["vram_bytes"] * 0.9
        link = links.get(gpu.get("pnp", "").upper())
        if link:
            probe["pcie"] = link
        gpu["probe"] = probe
