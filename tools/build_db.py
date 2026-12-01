"""Regenerates hardwarehawk/data/hardware_db.json.

Edit the tables below, bump VERSION and run:  python tools/build_db.py
After pushing to GitHub every HardwareHawk install picks the new data up online.
"""

import json
from pathlib import Path

VERSION = 2026120101
UPDATED = "2026-12-01"

# (display name, match keys, gaming index [RTX 4090 = 100 @1440p], VRAM GB, PSU W, USD, PLN, still sold)
GPUS = [
    ("GeForce RTX 5090", ["rtx 5090"], 130, 32, 1000, 2100, 10999, True),
    ("GeForce RTX 5080", ["rtx 5080"], 82, 16, 850, 1050, 4999, True),
    ("GeForce RTX 5070 Ti", ["rtx 5070 ti"], 72, 16, 750, 780, 3699, True),
    ("GeForce RTX 5070", ["rtx 5070"], 58, 12, 650, 560, 2599, True),
    ("GeForce RTX 5060 Ti 16GB", ["rtx 5060 ti"], 40, 16, 600, 440, 1999, True),
    ("GeForce RTX 5060", ["rtx 5060"], 33, 8, 550, 310, 1399, True),
    ("Radeon RX 9070 XT", ["rx 9070 xt"], 70, 16, 750, 680, 3099, True),
    ("Radeon RX 9070", ["rx 9070"], 63, 16, 650, 590, 2699, True),
    ("Radeon RX 9060 XT 16GB", ["rx 9060 xt"], 39, 16, 550, 370, 1649, True),
    ("Intel Arc B580", ["arc b580"], 29, 12, 550, 260, 1199, True),
    ("Intel Arc B570", ["arc b570"], 25, 10, 500, 230, 999, True),
    ("GeForce RTX 4090", ["rtx 4090"], 100, 24, 850, 0, 0, False),
    ("GeForce RTX 4080 Super", ["rtx 4080 super"], 77, 16, 750, 0, 0, False),
    ("GeForce RTX 4080", ["rtx 4080"], 75, 16, 750, 0, 0, False),
    ("GeForce RTX 4070 Ti Super", ["rtx 4070 ti super"], 66, 16, 700, 0, 0, False),
    ("GeForce RTX 4070 Ti", ["rtx 4070 ti"], 60, 12, 700, 0, 0, False),
    ("GeForce RTX 4070 Super", ["rtx 4070 super"], 55, 12, 650, 0, 0, False),
    ("GeForce RTX 4070", ["rtx 4070"], 47, 12, 650, 0, 0, False),
    ("GeForce RTX 4060 Ti", ["rtx 4060 ti"], 34, 8, 550, 0, 0, False),
    ("GeForce RTX 4060", ["rtx 4060"], 27, 8, 550, 0, 0, False),
    ("GeForce RTX 3090 Ti", ["rtx 3090 ti"], 56, 24, 850, 0, 0, False),
    ("GeForce RTX 3090", ["rtx 3090"], 51, 24, 750, 0, 0, False),
    ("GeForce RTX 3080 Ti", ["rtx 3080 ti"], 49, 12, 750, 0, 0, False),
    ("GeForce RTX 3080", ["rtx 3080"], 45, 10, 750, 0, 0, False),
    ("GeForce RTX 3070 Ti", ["rtx 3070 ti"], 37, 8, 750, 0, 0, False),
    ("GeForce RTX 3070", ["rtx 3070"], 34, 8, 650, 0, 0, False),
    ("GeForce RTX 3060 Ti", ["rtx 3060 ti"], 30, 8, 600, 0, 0, False),
    ("GeForce RTX 3060", ["rtx 3060"], 22, 12, 550, 0, 0, False),
    ("GeForce RTX 3050", ["rtx 3050"], 15, 8, 450, 0, 0, False),
    ("GeForce RTX 2080 Ti", ["rtx 2080 ti"], 33, 11, 650, 0, 0, False),
    ("GeForce RTX 2080 Super", ["rtx 2080 super"], 26, 8, 650, 0, 0, False),
    ("GeForce RTX 2080", ["rtx 2080"], 24, 8, 650, 0, 0, False),
    ("GeForce RTX 2070 Super", ["rtx 2070 super"], 22, 8, 650, 0, 0, False),
    ("GeForce RTX 2070", ["rtx 2070"], 19, 8, 550, 0, 0, False),
    ("GeForce RTX 2060 Super", ["rtx 2060 super"], 18, 8, 550, 0, 0, False),
    ("GeForce RTX 2060", ["rtx 2060"], 16, 6, 500, 0, 0, False),
    ("GeForce GTX 1080 Ti", ["gtx 1080 ti"], 21, 11, 600, 0, 0, False),
    ("GeForce GTX 1080", ["gtx 1080"], 16, 8, 500, 0, 0, False),
    ("GeForce GTX 1070 Ti", ["gtx 1070 ti"], 14.5, 8, 500, 0, 0, False),
    ("GeForce GTX 1070", ["gtx 1070"], 13, 8, 500, 0, 0, False),
    ("GeForce GTX 1660 Ti", ["gtx 1660 ti"], 12, 6, 450, 0, 0, False),
    ("GeForce GTX 1660 Super", ["gtx 1660 super"], 12, 6, 450, 0, 0, False),
    ("GeForce GTX 1660", ["gtx 1660"], 11, 6, 450, 0, 0, False),
    ("GeForce GTX 1650 Super", ["gtx 1650 super"], 9, 4, 350, 0, 0, False),
    ("GeForce GTX 1650", ["gtx 1650"], 7, 4, 300, 0, 0, False),
    ("GeForce GTX 1060", ["gtx 1060"], 9.5, 6, 400, 0, 0, False),
    ("GeForce GTX 1050 Ti", ["gtx 1050 ti"], 5.5, 4, 300, 0, 0, False),
    ("GeForce GTX 970", ["gtx 970"], 7.5, 4, 450, 0, 0, False),
    ("Radeon RX 7900 XTX", ["rx 7900 xtx"], 76, 24, 850, 0, 0, False),
    ("Radeon RX 7900 XT", ["rx 7900 xt"], 66, 20, 750, 0, 0, False),
    ("Radeon RX 7900 GRE", ["rx 7900 gre"], 54, 16, 700, 0, 0, False),
    ("Radeon RX 7800 XT", ["rx 7800 xt"], 49, 16, 700, 0, 0, False),
    ("Radeon RX 7700 XT", ["rx 7700 xt"], 41, 12, 650, 0, 0, False),
    ("Radeon RX 7600 XT", ["rx 7600 xt"], 27, 16, 600, 0, 0, False),
    ("Radeon RX 7600", ["rx 7600"], 26, 8, 550, 0, 0, False),
    ("Radeon RX 6950 XT", ["rx 6950 xt"], 52, 16, 850, 0, 0, False),
    ("Radeon RX 6900 XT", ["rx 6900 xt"], 47, 16, 850, 0, 0, False),
    ("Radeon RX 6800 XT", ["rx 6800 xt"], 44, 16, 750, 0, 0, False),
    ("Radeon RX 6800", ["rx 6800"], 38, 16, 650, 0, 0, False),
    ("Radeon RX 6750 XT", ["rx 6750 xt"], 33, 12, 650, 0, 0, False),
    ("Radeon RX 6700 XT", ["rx 6700 xt"], 30, 12, 650, 0, 0, False),
    ("Radeon RX 6650 XT", ["rx 6650 xt"], 25, 8, 500, 0, 0, False),
    ("Radeon RX 6600 XT", ["rx 6600 xt"], 22, 8, 500, 0, 0, False),
    ("Radeon RX 6600", ["rx 6600"], 19, 8, 450, 0, 0, False),
    ("Radeon RX 6500 XT", ["rx 6500 xt"], 8, 4, 400, 0, 0, False),
    ("Radeon RX 5700 XT", ["rx 5700 xt"], 20, 8, 600, 0, 0, False),
    ("Radeon RX 5700", ["rx 5700"], 18, 8, 550, 0, 0, False),
    ("Radeon RX 5600 XT", ["rx 5600 xt"], 15, 6, 550, 0, 0, False),
    ("Radeon RX 580", ["rx 580", "rx 590"], 8.5, 8, 500, 0, 0, False),
    ("Intel Arc A770", ["arc a770"], 22, 16, 650, 0, 0, False),
    ("Intel Arc A750", ["arc a750"], 20, 8, 600, 0, 0, False),
    ("Radeon 780M (iGPU)", ["780m", "890m"], 8, 0, 0, 0, 0, False),
    ("Radeon 680M (iGPU)", ["680m"], 6.5, 0, 0, 0, 0, False),
    ("Radeon Graphics (iGPU)", ["radeon graphics", "vega 8", "vega 11"], 4, 0, 0, 0, 0, False),
    ("Intel Iris Xe (iGPU)", ["iris xe", "arc graphics"], 3, 0, 0, 0, 0, False),
    ("Intel UHD (iGPU)", ["uhd graphics", "hd graphics"], 1.5, 0, 0, 0, 0, False),
]

# (name, match keys, gaming index [Ryzen 7 9800X3D = 100], socket, memory, USD, PLN, still sold)
CPUS = [
    ("Ryzen 7 9800X3D", ["9800x3d"], 100, "AM5", "DDR5", 460, 2099, True),
    ("Ryzen 9 9950X3D", ["9950x3d"], 99, "AM5", "DDR5", 680, 2999, True),
    ("Ryzen 9 9900X3D", ["9900x3d"], 93, "AM5", "DDR5", 560, 2499, True),
    ("Ryzen 7 7800X3D", ["7800x3d"], 89, "AM5", "DDR5", 370, 1649, True),
    ("Ryzen 9 7950X3D", ["7950x3d"], 88, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 9 9950X", ["9950x"], 82, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 9 9900X", ["9900x"], 80, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 7 9700X", ["9700x"], 80, "AM5", "DDR5", 300, 1299, True),
    ("Ryzen 5 9600X", ["9600x"], 77, "AM5", "DDR5", 200, 849, True),
    ("Ryzen 9 7950X", ["7950x"], 80, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 7 7700X", ["7700x", "7700"], 77, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 5 7600X", ["7600x"], 74, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 5 7600", ["7600"], 72, "AM5", "DDR5", 175, 749, True),
    ("Ryzen 5 7500F", ["7500f"], 70, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 7 5800X3D", ["5800x3d"], 75, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 5700X3D", ["5700x3d"], 72, "AM4", "DDR4", 210, 899, True),
    ("Ryzen 9 5950X", ["5950x"], 64, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 9 5900X", ["5900x"], 64, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 5800X", ["5800x"], 63, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 5700X", ["5700x"], 61, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 5600X", ["5600x"], 60, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 5600", ["5600"], 58, "AM4", "DDR4", 95, 399, True),
    ("Ryzen 5 5500", ["5500"], 50, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 9 3900X", ["3900x"], 49, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 3700X", ["3700x", "3800x"], 48, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 3600", ["3600x", "3600"], 46, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 2700X", ["2700x", "2700"], 38, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 2600", ["2600x", "2600"], 36, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 1600", ["1600x", "1600"], 30, "AM4", "DDR4", 0, 0, False),
    ("Core Ultra 9 285K", ["285k"], 84, "LGA1851", "DDR5", 0, 0, False),
    ("Core Ultra 7 265K", ["265k"], 82, "LGA1851", "DDR5", 290, 1249, True),
    ("Core Ultra 5 245K", ["245k"], 76, "LGA1851", "DDR5", 230, 999, True),
    ("Core i9-14900K", ["14900k"], 88, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i7-14700K", ["14700k"], 85, "LGA1700", "DDR4/DDR5", 330, 1449, True),
    ("Core i5-14600K", ["14600k"], 80, "LGA1700", "DDR4/DDR5", 210, 899, True),
    ("Core i5-14400F", ["14400"], 67, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i9-13900K", ["13900k"], 86, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i7-13700K", ["13700k"], 82, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-13600K", ["13600k"], 78, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-13400F", ["13400"], 66, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i9-12900K", ["12900k"], 78, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i7-12700K", ["12700k"], 75, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-12600K", ["12600k"], 72, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-12400F", ["12400"], 64, "LGA1700", "DDR4/DDR5", 100, 429, True),
    ("Core i3-12100F", ["12100"], 55, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i9-11900K", ["11900k"], 63, "LGA1200", "DDR4", 0, 0, False),
    ("Core i5-11400F", ["11400"], 54, "LGA1200", "DDR4", 0, 0, False),
    ("Core i9-10900K", ["10900k"], 60, "LGA1200", "DDR4", 0, 0, False),
    ("Core i7-10700K", ["10700k", "10700"], 57, "LGA1200", "DDR4", 0, 0, False),
    ("Core i5-10600K", ["10600k"], 53, "LGA1200", "DDR4", 0, 0, False),
    ("Core i5-10400F", ["10400"], 50, "LGA1200", "DDR4", 0, 0, False),
    ("Core i9-9900K", ["9900k"], 55, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-9700K", ["9700k"], 53, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-8700K", ["8700k", "8700"], 50, "LGA1151", "DDR4", 0, 0, False),
    ("Core i5-9600K", ["9600k"], 47, "LGA1151", "DDR4", 0, 0, False),
    ("Core i5-8400", ["8400", "9400"], 42, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-7700K", ["7700k"], 42, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-6700K", ["6700k", "6700"], 38, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-4790K", ["4790k", "4770k"], 30, "LGA1150", "DDR3", 0, 0, False),
]

EXTRA = {
    "platforms": {
        "AM5": {"label": "AMD AM5 (B650 / B850)", "board_usd": 160, "board_pln": 699, "memory": "DDR5"},
        "LGA1851": {"label": "Intel LGA1851 (B860 / Z890)", "board_usd": 170, "board_pln": 749, "memory": "DDR5"},
        "LGA1700": {"label": "Intel LGA1700 (B760)", "board_usd": 130, "board_pln": 549, "memory": "DDR5"},
    },
    "memory_kits": {
        "DDR5": {"label": "32 GB (2x16) DDR5-6000 CL30", "price_usd": 260, "price_pln": 1149},
        "DDR4": {"label": "32 GB (2x16) DDR4-3600 CL16", "price_usd": 150, "price_pln": 649},
    },
    "storage": {"label": "2 TB NVMe PCIe 4.0 SSD", "price_usd": 150, "price_pln": 649},
    "monitor": {"label": "27\" 1440p 165-180 Hz IPS", "price_usd": 230, "price_pln": 999},
}


def main() -> None:
    database = {
        "version": VERSION,
        "updated": UPDATED,
        "notes": (
            "Gaming indexes are relative averages compiled from public benchmark aggregates "
            "(1440p, demanding AAA titles). GPU: RTX 4090 = 100. CPU: Ryzen 7 9800X3D = 100. "
            "Prices are approximate street prices - always check current offers."
        ),
        "gpus": [
            dict(name=n, match=m, index=i, vram_gb=v, psu_w=p, price_usd=u, price_pln=z, available=a)
            for n, m, i, v, p, u, z, a in GPUS
        ],
        "cpus": [
            dict(name=n, match=m, index=i, socket=s, memory=mem, price_usd=u, price_pln=z, available=a)
            for n, m, i, s, mem, u, z, a in CPUS
        ],
        **EXTRA,
    }
    target = Path(__file__).resolve().parent.parent / "hardwarehawk" / "data" / "hardware_db.json"
    target.write_text(json.dumps(database, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {target} ({len(GPUS)} GPUs, {len(CPUS)} CPUs)")


if __name__ == "__main__":
    main()
