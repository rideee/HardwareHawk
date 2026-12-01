<p align="center">
  <img src="assets/logo.png" width="96" alt="HardwareHawk logo">
</p>

<h1 align="center">HardwareHawk</h1>

<p align="center">
  <b>Know your rig. Upgrade smart.</b><br>
  Windows hardware inspector, gaming bottleneck analyzer and upgrade advisor.
</p>

<p align="center">
  <a href="#-english">English</a> · <a href="#-polski">Polski</a>
</p>

<p align="center">
  <img src="docs/screenshots/overview_en.png" width="900" alt="HardwareHawk overview">
</p>

---

## 🇬🇧 English

HardwareHawk scans your PC, shows every component on a dark dashboard, works out
**what limits your FPS** and suggests **which upgrade gives the biggest gain for the money**,
with an estimated FPS gain and an approximate price.

### Features

- **Full hardware detection**: CPU (cores, clocks, cache, socket), graphics cards (real VRAM read
  from the driver, driver version and date), memory (every module, slot map, speed vs. rated
  XMP/EXPO speed, single or dual channel), motherboard and BIOS, drives (NVMe / SATA / HDD,
  free space per volume), monitors (model name, resolution, current and max refresh rate,
  diagonal, scaling) and the operating system.
- **Gaming score and FPS estimates** at 1080p / 1440p / UWQHD / 4K and at your native resolution.
- **Bottleneck analysis**: CPU limit vs GPU limit at your resolution.
- **Potential upgrade** tab with prioritised recommendations:
  - GPU and CPU options compared by FPS gain, price and value ("best value" pick),
  - same-socket CPU upgrade or a move to a new platform (CPU + motherboard + RAM),
  - memory (capacity, dual channel, XMP/EXPO not enabled),
  - storage (HDD → SSD, NVMe, low free space),
  - free tweaks: monitor running below its max refresh rate, DLSS/FSR upscaling, outdated driver,
  - **Check prices** (Ceneo for Polish users, Google Shopping otherwise) and **Benchmarks** buttons.
- **Online database**: benchmark indexes and prices live in
  [`hardwarehawk/data/hardware_db.json`](hardwarehawk/data/hardware_db.json). The app downloads the
  newest version from this repository, so recommendations stay current without reinstalling.
- **Reports**: export your configuration and recommendations to **PDF** or to a self-contained
  **HTML** file ([sample PDF](docs/sample_report_pl.pdf)). Optionally hide the PC name.
- **English and Polish**: the language follows Windows and can be changed in Settings.
- Dark UI with a teal-green accent.

### Screenshots

| Potential upgrade | Report |
|---|---|
| <img src="docs/screenshots/upgrade_en.png" width="440"> | <img src="docs/screenshots/report_en.png" width="440"> |

### Running from source

Requires **Windows 10/11** and **Python 3.11+**.

```powershell
git clone https://github.com/rideee/HardwareHawk.git
cd HardwareHawk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

### Building a standalone .exe

```powershell
.\build.ps1
```

The result is `dist\HardwareHawk\HardwareHawk.exe`. Ready builds are attached to
[Releases](https://github.com/rideee/HardwareHawk/releases).

### How the estimates work

Each GPU has a gaming index (RTX 4090 = 100 at 1440p) and each CPU has one too
(Ryzen 7 9800X3D = 100). They are relative averages from public benchmark aggregates for
demanding AAA games. HardwareHawk then estimates:

- the **GPU limit**: frames per second the card can render at your resolution
  (scaled by pixel count),
- the **CPU limit**: frames per second the processor can prepare (reduced for
  single-channel memory or too little RAM),
- the **result** as a soft minimum of the two limits.

The FPS figures are estimates for high settings without upscaling, so treat them as a
guide. What matters is how components compare, and that tells you which upgrade pays off.

### Updating the database

1. Edit the tables in [`tools/build_db.py`](tools/build_db.py) (new GPUs/CPUs, prices) and bump `VERSION`.
2. Run `python tools/build_db.py` and push to `main`.
3. Every installation picks the new data up on its next start (or with **Update from internet**).

### Project structure

```
hardwarehawk/
  hardware/   detection (WMI, registry, WinAPI, psutil) and data models
  upgrade/    benchmark database, online update, performance model and advisor
  report/     HTML report generator (PDF is printed from the same HTML)
  ui/         theme, icons, custom widgets, pages and main window
  locales/    en.json, pl.json
  data/       hardware_db.json
tools/        database generator
```

### Privacy

HardwareHawk sends nothing about your computer anywhere. The only network request downloads the
public `hardware_db.json` file from this repository (you can turn that off in Settings).
Price and benchmark buttons open your web browser.

### License

[MIT](LICENSE)

---

## 🇵🇱 Polski

HardwareHawk skanuje Twój komputer, pokazuje wszystkie podzespoły na ciemnym panelu,
sprawdza **co ogranicza Twoje FPS** i podpowiada, **który upgrade da największy zysk za
rozsądne pieniądze**, z szacowanym wzrostem FPS i orientacyjną ceną.

### Funkcje

- **Pełne wykrywanie sprzętu**: procesor (rdzenie, taktowanie, cache, gniazdo), karty graficzne
  (prawdziwa ilość VRAM odczytana ze sterownika, wersja i data sterownika), pamięć RAM (każdy moduł,
  mapa slotów, prędkość robocza i znamionowa XMP/EXPO, single/dual channel), płyta główna i BIOS,
  dyski (NVMe / SATA / HDD, wolne miejsce na partycjach), monitory (model, rozdzielczość, aktualne
  i maksymalne odświeżanie, przekątna, skalowanie) oraz system operacyjny.
- **Wynik w grach i szacowane FPS** w 1080p / 1440p / UWQHD / 4K oraz w natywnej rozdzielczości.
- **Analiza wąskiego gardła**: limit CPU i limit GPU w Twojej rozdzielczości.
- Zakładka **Potencjalny upgrade** z rekomendacjami według priorytetu:
  - karty graficzne i procesory porównane pod kątem wzrostu FPS, ceny i opłacalności (wybór „najlepszy stosunek”),
  - wymiana samego procesora w tym samym gnieździe albo przejście na nową platformę (CPU + płyta + RAM),
  - pamięć (pojemność, dual channel, niewłączony XMP/EXPO),
  - dyski (HDD → SSD, NVMe, mało wolnego miejsca),
  - darmowe poprawki: monitor ustawiony poniżej maksymalnego odświeżania, upscaling DLSS/FSR, stary sterownik,
  - przyciski **Sprawdź ceny** (Ceneo) i **Benchmarki**.
- **Baza online**: indeksy wydajności i ceny są w pliku
  [`hardwarehawk/data/hardware_db.json`](hardwarehawk/data/hardware_db.json). Program pobiera jego
  najnowszą wersję z tego repozytorium, więc rekomendacje są aktualne bez reinstalacji.
- **Raporty**: eksport konfiguracji i rekomendacji do **PDF** lub samodzielnego pliku **HTML**
  ([przykładowy PDF](docs/sample_report_pl.pdf)). Opcjonalnie z ukrytą nazwą komputera.
- **Polski i angielski**: język zgodny z systemem Windows, do zmiany w Ustawieniach.
- Ciemny interfejs z turkusowo-zielonym akcentem.

### Zrzuty ekranu

| Przegląd | Potencjalny upgrade |
|---|---|
| <img src="docs/screenshots/overview_pl.png" width="440"> | <img src="docs/screenshots/upgrade_pl.png" width="440"> |

### Uruchomienie ze źródeł

Wymagany **Windows 10/11** i **Python 3.11+**.

```powershell
git clone https://github.com/rideee/HardwareHawk.git
cd HardwareHawk
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

### Budowanie pliku .exe

```powershell
.\build.ps1
```

Wynik: `dist\HardwareHawk\HardwareHawk.exe`. Gotowe wersje są w zakładce
[Releases](https://github.com/rideee/HardwareHawk/releases).

### Jak liczone są szacunki

Każda karta graficzna ma indeks wydajności w grach (RTX 4090 = 100 w 1440p), a każdy procesor
swój (Ryzen 7 9800X3D = 100). To względne średnie z publicznych, zbiorczych benchmarków
wymagających gier AAA. Na ich podstawie HardwareHawk szacuje:

- **limit GPU**: ile klatek na sekundę karta wyrenderuje w Twojej rozdzielczości
  (skalowany liczbą pikseli),
- **limit CPU**: ile klatek procesor zdąży przygotować (obniżony przy pamięci w trybie
  single channel lub zbyt małej ilości RAM),
- **wynik** jako „miękkie minimum” obu limitów.

Liczby FPS to szacunki dla wysokich ustawień bez upscalingu, więc traktuj je orientacyjnie.
Liczy się porównanie między podzespołami, bo to ono pokazuje, który upgrade się opłaca.

### Aktualizacja bazy

1. Zmień tabele w [`tools/build_db.py`](tools/build_db.py) (nowe GPU/CPU, ceny) i podbij `VERSION`.
2. Uruchom `python tools/build_db.py` i wypchnij zmiany na `main`.
3. Każda instalacja pobierze nowe dane przy następnym uruchomieniu (lub po kliknięciu **Aktualizuj z internetu**).

### Prywatność

HardwareHawk nie wysyła nigdzie żadnych danych o Twoim komputerze. Jedyne zapytanie sieciowe
pobiera publiczny plik `hardware_db.json` z tego repozytorium (można to wyłączyć w Ustawieniach).
Przyciski cen i benchmarków otwierają przeglądarkę.

### Licencja

[MIT](LICENSE)
