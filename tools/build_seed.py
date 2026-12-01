"""Regenerates the bundled seed catalog: hardwarehawk/data/seed_catalog.json.

The seed is only a fallback and a source of metadata (VRAM, PSU, socket, product notes).
At runtime HardwareHawk builds its own database from web sources (see
hardwarehawk/upgrade/builder.py) and recalibrates the seed indexes against that data.

Run:  python tools/build_seed.py
"""

import json
from pathlib import Path

UPDATED = "2026-12-01"

# (display name, match keys, gaming index [RTX 4090 = 100 @1440p], VRAM GB, PSU W, USD, PLN, still sold)
GPUS = [
    ("GeForce RTX 5090", ["rtx 5090"], 117, 32, 1000, 2100, 10999, True),
    ("GeForce RTX 5080", ["rtx 5080"], 89, 16, 850, 1050, 4999, True),
    ("GeForce RTX 5070 Ti", ["rtx 5070 ti"], 81, 16, 750, 780, 3699, True),
    ("GeForce RTX 5070", ["rtx 5070"], 66, 12, 650, 560, 2599, True),
    ("GeForce RTX 5060 Ti 16GB", ["rtx 5060 ti"], 49, 16, 600, 440, 1999, True),
    ("GeForce RTX 5060 Ti 8GB", ["rtx 5060 ti"], 45, 8, 550, 380, 1699, True),
    ("GeForce RTX 5060", ["rtx 5060"], 40, 8, 550, 310, 1399, True),
    ("GeForce RTX 5050", ["rtx 5050"], 30, 8, 450, 250, 1099, True),
    ("Radeon RX 9070 XT", ["rx 9070 xt"], 81, 16, 750, 680, 3099, True),
    ("Radeon RX 9070", ["rx 9070"], 72, 16, 650, 590, 2699, True),
    ("Radeon RX 9070 GRE", ["rx 9070 gre"], 60, 12, 650, 550, 2499, True),
    ("Radeon RX 9060 XT 16GB", ["rx 9060 xt"], 47, 16, 550, 370, 1649, True),
    ("Radeon RX 9060 XT 8GB", ["rx 9060 xt"], 43, 8, 500, 300, 1399, True),
    ("Intel Arc B580", ["arc b580"], 35, 12, 550, 260, 1199, True),
    ("Intel Arc B570", ["arc b570"], 30, 10, 500, 230, 999, True),
    ("GeForce RTX 4090", ["rtx 4090"], 100, 24, 850, 0, 0, False),
    ("GeForce RTX 4080 Super", ["rtx 4080 super"], 83, 16, 750, 0, 0, False),
    ("GeForce RTX 4080", ["rtx 4080"], 81, 16, 750, 0, 0, False),
    ("GeForce RTX 4070 Ti Super", ["rtx 4070 ti super"], 73, 16, 700, 0, 0, False),
    ("GeForce RTX 4070 Ti", ["rtx 4070 ti"], 67, 12, 700, 0, 0, False),
    ("GeForce RTX 4070 Super", ["rtx 4070 super"], 62, 12, 650, 0, 0, False),
    ("GeForce RTX 4070", ["rtx 4070"], 54, 12, 650, 0, 0, False),
    ("GeForce RTX 4060 Ti 16GB", ["rtx 4060 ti"], 41, 16, 550, 0, 0, False),
    ("GeForce RTX 4060 Ti 8GB", ["rtx 4060 ti"], 40, 8, 550, 0, 0, False),
    ("GeForce RTX 4060", ["rtx 4060"], 33, 8, 550, 0, 0, False),
    ("GeForce RTX 3090 Ti", ["rtx 3090 ti"], 66, 24, 850, 0, 0, False),
    ("GeForce RTX 3090", ["rtx 3090"], 60, 24, 750, 0, 0, False),
    ("GeForce RTX 3080 Ti", ["rtx 3080 ti"], 57, 12, 750, 0, 0, False),
    ("GeForce RTX 3080", ["rtx 3080"], 53, 10, 750, 0, 0, False),
    ("GeForce RTX 3070 Ti", ["rtx 3070 ti"], 44, 8, 750, 0, 0, False),
    ("GeForce RTX 3070", ["rtx 3070"], 40, 8, 650, 0, 0, False),
    ("GeForce RTX 3060 Ti", ["rtx 3060 ti"], 35, 8, 600, 0, 0, False),
    ("GeForce RTX 3060", ["rtx 3060"], 29, 12, 550, 0, 0, False),
    ("GeForce RTX 3050", ["rtx 3050"], 19, 8, 450, 0, 0, False),
    ("GeForce RTX 2080 Ti", ["rtx 2080 ti"], 38, 11, 650, 0, 0, False),
    ("GeForce RTX 2080 Super", ["rtx 2080 super"], 31, 8, 650, 0, 0, False),
    ("GeForce RTX 2080", ["rtx 2080"], 29, 8, 650, 0, 0, False),
    ("GeForce RTX 2070 Super", ["rtx 2070 super"], 27, 8, 650, 0, 0, False),
    ("GeForce RTX 2070", ["rtx 2070"], 23, 8, 550, 0, 0, False),
    ("GeForce RTX 2060 Super", ["rtx 2060 super"], 22, 8, 550, 0, 0, False),
    ("GeForce RTX 2060", ["rtx 2060"], 19, 6, 500, 0, 0, False),
    ("GeForce GTX 1080 Ti", ["gtx 1080 ti"], 25, 11, 600, 0, 0, False),
    ("GeForce GTX 1080", ["gtx 1080"], 19, 8, 500, 0, 0, False),
    ("GeForce GTX 1070 Ti", ["gtx 1070 ti"], 17, 8, 500, 0, 0, False),
    ("GeForce GTX 1070", ["gtx 1070"], 15.5, 8, 500, 0, 0, False),
    ("GeForce GTX 1660 Ti", ["gtx 1660 ti"], 14, 6, 450, 0, 0, False),
    ("GeForce GTX 1660 Super", ["gtx 1660 super"], 14, 6, 450, 0, 0, False),
    ("GeForce GTX 1660", ["gtx 1660"], 13, 6, 450, 0, 0, False),
    ("GeForce GTX 1650 Super", ["gtx 1650 super"], 11, 4, 350, 0, 0, False),
    ("GeForce GTX 1650", ["gtx 1650"], 8.5, 4, 300, 0, 0, False),
    ("GeForce GTX 1060", ["gtx 1060"], 11, 6, 400, 0, 0, False),
    ("GeForce GTX 1050 Ti", ["gtx 1050 ti"], 6.5, 4, 300, 0, 0, False),
    ("GeForce GTX 970", ["gtx 970"], 9, 4, 450, 0, 0, False),
    ("Radeon RX 7900 XTX", ["rx 7900 xtx"], 87, 24, 850, 0, 0, False),
    ("Radeon RX 7900 XT", ["rx 7900 xt"], 76, 20, 750, 0, 0, False),
    ("Radeon RX 7900 GRE", ["rx 7900 gre"], 63, 16, 700, 0, 0, False),
    ("Radeon RX 7800 XT", ["rx 7800 xt"], 58, 16, 700, 0, 0, False),
    ("Radeon RX 7700 XT", ["rx 7700 xt"], 49, 12, 650, 0, 0, False),
    ("Radeon RX 7600 XT", ["rx 7600 xt"], 34, 16, 600, 0, 0, False),
    ("Radeon RX 7600", ["rx 7600"], 32, 8, 550, 0, 0, False),
    ("Radeon RX 6950 XT", ["rx 6950 xt"], 61, 16, 850, 0, 0, False),
    ("Radeon RX 6900 XT", ["rx 6900 xt"], 56, 16, 850, 0, 0, False),
    ("Radeon RX 6800 XT", ["rx 6800 xt"], 53, 16, 750, 0, 0, False),
    ("Radeon RX 6800", ["rx 6800"], 46, 16, 650, 0, 0, False),
    ("Radeon RX 6750 XT", ["rx 6750 xt"], 40, 12, 650, 0, 0, False),
    ("Radeon RX 6700 XT", ["rx 6700 xt"], 37, 12, 650, 0, 0, False),
    ("Radeon RX 6650 XT", ["rx 6650 xt"], 30, 8, 500, 0, 0, False),
    ("Radeon RX 6600 XT", ["rx 6600 xt"], 28, 8, 500, 0, 0, False),
    ("Radeon RX 6600", ["rx 6600"], 24, 8, 450, 0, 0, False),
    ("Radeon RX 6500 XT", ["rx 6500 xt"], 10, 4, 400, 0, 0, False),
    ("Radeon RX 5700 XT", ["rx 5700 xt"], 24, 8, 600, 0, 0, False),
    ("Radeon RX 5700", ["rx 5700"], 21, 8, 550, 0, 0, False),
    ("Radeon RX 5600 XT", ["rx 5600 xt"], 18, 6, 550, 0, 0, False),
    ("Radeon RX 580", ["rx 580", "rx 590"], 10, 8, 500, 0, 0, False),
    ("Intel Arc A770", ["arc a770"], 26, 16, 650, 0, 0, False),
    ("Intel Arc A750", ["arc a750"], 24, 8, 600, 0, 0, False),
    ("Radeon 780M (iGPU)", ["780m", "890m"], 9.5, 0, 0, 0, 0, False),
    ("Radeon 680M (iGPU)", ["680m"], 7.5, 0, 0, 0, 0, False),
    ("Radeon Graphics (iGPU)", ["radeon graphics", "vega 8", "vega 11"], 4.5, 0, 0, 0, 0, False),
    ("Intel Iris Xe (iGPU)", ["iris xe", "arc graphics"], 3.5, 0, 0, 0, 0, False),
    ("Intel UHD (iGPU)", ["uhd graphics", "hd graphics"], 1.8, 0, 0, 0, 0, False),
]

# (name, match keys, gaming index [Ryzen 7 9800X3D = 100], socket, memory, USD, PLN, still sold)
CPUS = [
    ("Ryzen 7 9850X3D", ["9850x3d"], 103, "AM5", "DDR5", 500, 2299, True),
    ("Ryzen 7 9800X3D", ["9800x3d"], 100, "AM5", "DDR5", 460, 2099, True),
    ("Ryzen 9 9950X3D", ["9950x3d"], 99, "AM5", "DDR5", 680, 2999, True),
    ("Ryzen 9 9900X3D", ["9900x3d"], 90, "AM5", "DDR5", 560, 2499, True),
    ("Ryzen 7 7800X3D", ["7800x3d"], 88, "AM5", "DDR5", 370, 1649, True),
    ("Ryzen 9 7950X3D", ["7950x3d"], 87, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 5 7600X3D", ["7600x3d"], 83, "AM5", "DDR5", 300, 1299, True),
    ("Ryzen 9 9950X", ["9950x"], 79, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 9 9900X", ["9900x"], 76, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 7 9700X", ["9700x"], 76, "AM5", "DDR5", 300, 1299, True),
    ("Ryzen 5 9600X", ["9600x"], 75, "AM5", "DDR5", 200, 849, True),
    ("Ryzen 9 7950X", ["7950x"], 73, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 7 7700X", ["7700x", "7700"], 73, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 5 7600X", ["7600x"], 69, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 5 7600", ["7600"], 67, "AM5", "DDR5", 175, 749, True),
    ("Ryzen 5 7500F", ["7500f"], 65, "AM5", "DDR5", 0, 0, False),
    ("Ryzen 7 5800X3D", ["5800x3d"], 70, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 5700X3D", ["5700x3d"], 67, "AM4", "DDR4", 210, 899, True),
    ("Ryzen 9 5950X", ["5950x"], 60, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 9 5900X", ["5900x"], 60, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 5800X", ["5800x"], 59, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 5700X", ["5700x"], 57, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 5600X", ["5600x"], 56, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 5600", ["5600"], 54, "AM4", "DDR4", 95, 399, True),
    ("Ryzen 5 5500", ["5500"], 47, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 9 3900X", ["3900x"], 46, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 3700X", ["3700x", "3800x"], 45, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 3600", ["3600x", "3600"], 43, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 7 2700X", ["2700x", "2700"], 36, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 2600", ["2600x", "2600"], 34, "AM4", "DDR4", 0, 0, False),
    ("Ryzen 5 1600", ["1600x", "1600"], 28, "AM4", "DDR4", 0, 0, False),
    ("Core Ultra 7 270K Plus", ["ultra 7 270k plus"], 80, "LGA1851", "DDR5", 330, 1449, True),
    ("Core Ultra 5 250K Plus", ["ultra 5 250k plus"], 76, "LGA1851", "DDR5", 220, 999, True),
    ("Core Ultra 9 285K", ["285k"], 74, "LGA1851", "DDR5", 0, 0, False),
    ("Core Ultra 7 265K", ["265k"], 72, "LGA1851", "DDR5", 290, 1249, True),
    ("Core Ultra 5 245K", ["245k"], 69, "LGA1851", "DDR5", 230, 999, True),
    ("Core i9-14900K", ["14900k"], 81, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i7-14700K", ["14700k"], 79, "LGA1700", "DDR4/DDR5", 330, 1449, True),
    ("Core i5-14600K", ["14600k"], 75, "LGA1700", "DDR4/DDR5", 210, 899, True),
    ("Core i5-14400F", ["14400"], 60, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i9-13900K", ["13900k"], 79, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i7-13700K", ["13700k"], 78, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-13600K", ["13600k"], 73, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-13400F", ["13400"], 58, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i9-12900K", ["12900k"], 70, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i7-12700K", ["12700k"], 68, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-12600K", ["12600k"], 63, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i5-12400F", ["12400"], 56, "LGA1700", "DDR4/DDR5", 100, 429, True),
    ("Core i3-12100F", ["12100"], 49, "LGA1700", "DDR4/DDR5", 0, 0, False),
    ("Core i9-11900K", ["11900k"], 57, "LGA1200", "DDR4", 0, 0, False),
    ("Core i5-11400F", ["11400"], 49, "LGA1200", "DDR4", 0, 0, False),
    ("Core i9-10900K", ["10900k"], 54, "LGA1200", "DDR4", 0, 0, False),
    ("Core i7-10700K", ["10700k", "10700"], 51, "LGA1200", "DDR4", 0, 0, False),
    ("Core i5-10600K", ["10600k"], 48, "LGA1200", "DDR4", 0, 0, False),
    ("Core i5-10400F", ["10400"], 45, "LGA1200", "DDR4", 0, 0, False),
    ("Core i9-9900K", ["9900k"], 50, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-9700K", ["9700k"], 48, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-8700K", ["8700k", "8700"], 45, "LGA1151", "DDR4", 0, 0, False),
    ("Core i5-9600K", ["9600k"], 42, "LGA1151", "DDR4", 0, 0, False),
    ("Core i5-8400", ["8400", "9400"], 38, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-7700K", ["7700k"], 38, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-6700K", ["6700k", "6700"], 34, "LGA1151", "DDR4", 0, 0, False),
    ("Core i7-4790K", ["4790k", "4770k"], 27, "LGA1150", "DDR3", 0, 0, False),
]

# Short product descriptions shown in the product detail window: name -> (English, Polish).
NOTES = {
    "GeForce RTX 5090": (
        "NVIDIA's Blackwell flagship with 32 GB GDDR7 on a 512-bit bus. The fastest gaming GPU, built for 4K "
        "and ultrawide at max settings with path tracing; DLSS 4 with multi frame generation. Very high power "
        "draw (~575 W) and price.",
        "Flagowiec NVIDII (Blackwell) z 32 GB GDDR7 na 512-bitowej szynie. Najszybsza karta do gier, do 4K "
        "i ultrawide na maksymalnych ustawieniach z path tracingiem; DLSS 4 z generowaniem wielu klatek. "
        "Bardzo wysoki pobór mocy (~575 W) i cena.",
    ),
    "GeForce RTX 5080": (
        "Blackwell high-end card with 16 GB GDDR7 (~360 W). Excellent for 1440p high refresh and 4K, strong "
        "ray tracing and DLSS 4 multi frame generation.",
        "Wydajna karta Blackwell z 16 GB GDDR7 (~360 W). Świetna do 1440p z wysokim odświeżaniem i do 4K, "
        "mocny ray tracing oraz DLSS 4 z generowaniem wielu klatek.",
    ),
    "GeForce RTX 5070 Ti": (
        "Blackwell upper-mid-range GPU with 16 GB GDDR7 (~300 W). Close to the previous RTX 4080 Super; the "
        "16 GB buffer is comfortable for 1440p/4K textures. DLSS 4 support.",
        "Karta Blackwell z wyższej średniej półki, 16 GB GDDR7 (~300 W). Wydajność zbliżona do RTX 4080 "
        "Super; 16 GB pamięci wystarcza na tekstury w 1440p/4K. Obsługa DLSS 4.",
    ),
    "GeForce RTX 5070": (
        "Blackwell mid-range GPU with 12 GB GDDR7 (~250 W). A solid 1440p card; 12 GB can become tight in the "
        "newest games at 4K with ultra textures.",
        "Karta Blackwell ze średniej półki, 12 GB GDDR7 (~250 W). Solidna do 1440p; 12 GB może być na granicy "
        "w najnowszych grach w 4K z teksturami ultra.",
    ),
    "GeForce RTX 5060 Ti 16GB": (
        "Blackwell mainstream card in the 16 GB version (~180 W). Good for 1080p/1440p; the larger memory "
        "avoids the texture problems of 8 GB cards.",
        "Karta Blackwell z głównego nurtu w wersji 16 GB (~180 W). Dobra do 1080p/1440p; większa pamięć "
        "eliminuje problemy z teksturami znane z kart 8 GB.",
    ),
    "GeForce RTX 5060 Ti 8GB": (
        "Same GPU as the 16 GB model but with 8 GB of memory, which hurts in memory-heavy games. Prefer the "
        "16 GB version if the price difference is small.",
        "Ten sam układ co model 16 GB, ale z 8 GB pamięci, co szkodzi w grach wymagających dużo VRAM. Lepiej "
        "wybrać wersję 16 GB, jeśli różnica w cenie jest niewielka.",
    ),
    "GeForce RTX 5060": (
        "Entry Blackwell card with 8 GB GDDR7 (~145 W) aimed at 1080p. Efficient and supports DLSS 4, but 8 GB "
        "limits texture settings in new titles.",
        "Podstawowa karta Blackwell z 8 GB GDDR7 (~145 W) do 1080p. Energooszczędna i obsługuje DLSS 4, ale "
        "8 GB ogranicza ustawienia tekstur w nowych grach.",
    ),
    "GeForce RTX 5050": (
        "Budget Blackwell card with 8 GB (~130 W) for 1080p at medium-high settings.",
        "Budżetowa karta Blackwell z 8 GB (~130 W) do 1080p na średnio-wysokich ustawieniach.",
    ),
    "Radeon RX 9070 XT": (
        "AMD RDNA 4 card with 16 GB GDDR6 (~304 W). Raster performance close to the RTX 5070 Ti at a lower "
        "price, much better ray tracing than RDNA 3, and FSR 4 (machine-learning upscaling).",
        "Karta AMD RDNA 4 z 16 GB GDDR6 (~304 W). Wydajność w rasteryzacji zbliżona do RTX 5070 Ti w niższej "
        "cenie, znacznie lepszy ray tracing niż w RDNA 3 oraz FSR 4 (upscaling oparty na uczeniu maszynowym).",
    ),
    "Radeon RX 9070": (
        "Cut-down RDNA 4 with 16 GB GDDR6 and lower power (~220 W). Very efficient 1440p card, also supports FSR 4.",
        "Okrojona wersja RDNA 4 z 16 GB GDDR6 i niższym poborem mocy (~220 W). Bardzo efektywna karta do "
        "1440p, obsługuje FSR 4.",
    ),
    "Radeon RX 9070 GRE": (
        "RDNA 4 card with 12 GB GDDR6, positioned between the RX 9060 XT and RX 9070. Good 1440p option with FSR 4.",
        "Karta RDNA 4 z 12 GB GDDR6, pozycjonowana między RX 9060 XT a RX 9070. Dobra opcja do 1440p z FSR 4.",
    ),
    "Radeon RX 9060 XT 16GB": (
        "Mainstream RDNA 4 card with 16 GB (~160-180 W). Strong value for 1080p/1440p, FSR 4 support.",
        "Karta RDNA 4 z głównego nurtu z 16 GB (~160-180 W). Bardzo dobry stosunek ceny do wydajności "
        "w 1080p/1440p, obsługa FSR 4.",
    ),
    "Radeon RX 9060 XT 8GB": (
        "The 8 GB version of the RX 9060 XT: cheaper, but limited in memory-hungry games. The 16 GB model is "
        "the safer choice.",
        "Wersja 8 GB karty RX 9060 XT: tańsza, ale ograniczona w grach wymagających dużo pamięci. Model 16 GB "
        "to bezpieczniejszy wybór.",
    ),
    "Intel Arc B580": (
        "Intel Battlemage card with 12 GB (~190 W). Great value at 1080p/1440p and XeSS 2 support; works best "
        "with Resizable BAR enabled and a modern CPU.",
        "Karta Intel Battlemage z 12 GB (~190 W). Świetny stosunek ceny do wydajności w 1080p/1440p i obsługa "
        "XeSS 2; najlepiej działa z włączonym Resizable BAR i nowoczesnym procesorem.",
    ),
    "Intel Arc B570": (
        "Smaller Battlemage card with 10 GB (~150 W) for 1080p. Requires Resizable BAR.",
        "Mniejsza karta Battlemage z 10 GB (~150 W) do 1080p. Wymaga Resizable BAR.",
    ),
    "Ryzen 7 9850X3D": (
        "8-core Zen 5 with 3D V-Cache (96 MB L3) and higher boost than the 9800X3D, currently the fastest "
        "gaming CPU. AM5 socket, DDR5.",
        "8-rdzeniowy Zen 5 z 3D V-Cache (96 MB L3) i wyższym taktowaniem niż 9800X3D, obecnie najszybszy "
        "procesor do gier. Gniazdo AM5, DDR5.",
    ),
    "Ryzen 7 9800X3D": (
        "8-core / 16-thread Zen 5 with 96 MB of 3D V-Cache placed under the cores, so it clocks high. One of "
        "the best gaming CPUs; AM5 platform with an upgrade path.",
        "8 rdzeni / 16 wątków Zen 5 z 96 MB 3D V-Cache umieszczonym pod rdzeniami, dzięki czemu osiąga wysokie "
        "taktowanie. Jeden z najlepszych procesorów do gier; platforma AM5 z możliwością dalszej rozbudowy.",
    ),
    "Ryzen 9 9950X3D": (
        "16-core Zen 5 with 3D V-Cache: top gaming performance plus workstation-class multithreading.",
        "16-rdzeniowy Zen 5 z 3D V-Cache: najwyższa wydajność w grach i bardzo duża moc wielowątkowa do pracy.",
    ),
    "Ryzen 9 9900X3D": (
        "12-core Zen 5 with 3D V-Cache, a mix of gaming and multithreaded performance.",
        "12-rdzeniowy Zen 5 z 3D V-Cache, połączenie wydajności w grach i w pracy wielowątkowej.",
    ),
    "Ryzen 7 7800X3D": (
        "8-core Zen 4 with 96 MB 3D V-Cache. Still a top gaming CPU, efficient (~120 W), AM5.",
        "8-rdzeniowy Zen 4 z 96 MB 3D V-Cache. Nadal czołowy procesor do gier, energooszczędny (~120 W), AM5.",
    ),
    "Ryzen 5 7600X3D": (
        "6-core Zen 4 with 3D V-Cache: X3D gaming performance at a lower price, AM5.",
        "6-rdzeniowy Zen 4 z 3D V-Cache: wydajność X3D w grach w niższej cenie, AM5.",
    ),
    "Ryzen 7 9700X": ("8-core Zen 5, efficient all-rounder on AM5.", "8-rdzeniowy Zen 5, energooszczędny i uniwersalny procesor na AM5."),
    "Ryzen 5 9600X": ("6-core Zen 5, good budget gaming CPU on AM5.", "6-rdzeniowy Zen 5, dobry budżetowy procesor do gier na AM5."),
    "Ryzen 5 7600": ("6-core Zen 4, the cheapest sensible entry to AM5.", "6-rdzeniowy Zen 4, najtańsze sensowne wejście na platformę AM5."),
    "Ryzen 7 5700X3D": (
        "8-core Zen 3 with 96 MB 3D V-Cache for the AM4 socket, the best drop-in gaming upgrade for older AM4 "
        "boards (BIOS update required).",
        "8-rdzeniowy Zen 3 z 96 MB 3D V-Cache na gniazdo AM4, najlepszy upgrade do gier dla starszych płyt AM4 "
        "(wymagana aktualizacja BIOS).",
    ),
    "Ryzen 5 5600": (
        "6-core Zen 3 for AM4, a cheap upgrade for Ryzen 1000-3000 owners.",
        "6-rdzeniowy Zen 3 na AM4, tani upgrade dla posiadaczy Ryzenów 1000-3000.",
    ),
    "Core Ultra 7 270K Plus": (
        "Arrow Lake Refresh with 8 P-cores and 16 E-cores on LGA1851: strong multithreading and good gaming performance.",
        "Arrow Lake Refresh z 8 rdzeniami P i 16 rdzeniami E na LGA1851: mocna wydajność wielowątkowa i dobra w grach.",
    ),
    "Core Ultra 5 250K Plus": ("Arrow Lake Refresh mid-range CPU on LGA1851.", "Procesor Arrow Lake Refresh ze średniej półki na LGA1851."),
    "Core Ultra 7 265K": ("Arrow Lake 20-core CPU on LGA1851, DDR5 only.", "20-rdzeniowy Arrow Lake na LGA1851, tylko DDR5."),
    "Core Ultra 5 245K": ("Arrow Lake 14-core CPU on LGA1851.", "14-rdzeniowy Arrow Lake na LGA1851."),
    "Core i7-14700K": (
        "Raptor Lake Refresh 20-core CPU on LGA1700; works with DDR4 or DDR5 boards. Keep the BIOS updated "
        "(stability microcode).",
        "20-rdzeniowy Raptor Lake Refresh na LGA1700; działa z płytami DDR4 i DDR5. Aktualizuj BIOS "
        "(mikrokod poprawiający stabilność).",
    ),
    "Core i5-14600K": (
        "Raptor Lake Refresh 14-core CPU on LGA1700, a popular gaming choice. Keep the BIOS updated.",
        "14-rdzeniowy Raptor Lake Refresh na LGA1700, popularny wybór do gier. Aktualizuj BIOS.",
    ),
    "Core i5-12400F": (
        "6-core Alder Lake for LGA1700, budget option (no integrated graphics).",
        "6-rdzeniowy Alder Lake na LGA1700, opcja budżetowa (bez zintegrowanej grafiki).",
    ),
}

EXTRA = {
    "platforms": {
        "AM5": {"label": "AMD AM5 (B650 / B850)", "board_usd": 160, "board_pln": 699, "memory": "DDR5", "chipset_query": "B650"},
        "LGA1851": {"label": "Intel LGA1851 (B860 / Z890)", "board_usd": 170, "board_pln": 749, "memory": "DDR5", "chipset_query": "B860"},
        "LGA1700": {"label": "Intel LGA1700 (B760)", "board_usd": 130, "board_pln": 549, "memory": "DDR5", "chipset_query": "B760"},
    },
    "memory_kits": {
        "DDR5": {"label": "32 GB (2x16) DDR5-6000 CL30", "price_usd": 260, "price_pln": 1149},
        "DDR4": {"label": "32 GB (2x16) DDR4-3600 CL16", "price_usd": 150, "price_pln": 649},
    },
    "storage": {"label": "2 TB NVMe PCIe 4.0 SSD", "price_usd": 150, "price_pln": 649},
    "monitor": {"label": "27\" 1440p 165-180 Hz IPS", "price_usd": 230, "price_pln": 999},
    # Typical gaming monitor per resolution class (approximate; the price button opens a live search).
    "monitors": {
        "1080p": {"label": "24\" 1920x1080 165-180 Hz IPS", "query": "monitor 24 1080p 180Hz", "price_usd": 140, "price_pln": 549},
        "1440p": {"label": "27\" 2560x1440 165-180 Hz IPS", "query": "monitor 27 1440p 180Hz", "price_usd": 230, "price_pln": 999},
        "4K": {"label": "27-32\" 3840x2160 144-160 Hz", "query": "monitor 4K 144Hz", "price_usd": 400, "price_pln": 1799},
        "UW-FHD": {"label": "29\" 2560x1080 100 Hz", "query": "monitor 2560x1080", "price_usd": 200, "price_pln": 799},
        "UWQHD": {"label": "34\" 3440x1440 144-165 Hz", "query": "monitor 34 3440x1440 165Hz", "price_usd": 350, "price_pln": 1499},
        "DQHD": {"label": "49\" 5120x1440 144-240 Hz", "query": "monitor 49 5120x1440", "price_usd": 900, "price_pln": 3999},
        "UW-5K": {"label": "40-45\" 5120x2160 144-165 Hz", "query": "monitor 5120x2160", "price_usd": 1300, "price_pln": 5999},
    },
}


def _notes(name: str) -> dict:
    english, polish = NOTES.get(name, ("", ""))
    return {"notes_en": english, "notes_pl": polish}


def main() -> None:
    database = {
        "schema": 2,
        "origin": "seed",
        "built_at": f"{UPDATED}T00:00:00",
        "sources": [],
        # Performance model for the seed scale (GPU: RTX 4090 = 100, CPU: Ryzen 7 9800X3D = 100).
        "model": {"gpu_k": 1.45, "pixel_exp": 0.8, "cpu_k": 2.2},
        "notes": (
            "Fallback catalog. Gaming indexes are approximate relative averages; HardwareHawk replaces them "
            "with data downloaded from web sources when it builds its database."
        ),
        "gpus": [
            dict(name=n, match=m, index=i, vram_gb=v, psu_w=p, price_usd=u, price_pln=z, available=a, **_notes(n))
            for n, m, i, v, p, u, z, a in GPUS
        ],
        "cpus": [
            dict(name=n, match=m, index=i, socket=s, memory=mem, price_usd=u, price_pln=z, available=a, **_notes(n))
            for n, m, i, s, mem, u, z, a in CPUS
        ],
        **EXTRA,
    }
    target = Path(__file__).resolve().parent.parent / "hardwarehawk" / "data" / "seed_catalog.json"
    target.write_text(json.dumps(database, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {target} ({len(GPUS)} GPUs, {len(CPUS)} CPUs)")


if __name__ == "__main__":
    main()
