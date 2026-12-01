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
- **Potential upgrade** tab, grouped by what each item means for you:
  - **Settings to fix (free)**: things configured wrongly in your PC (XMP/EXPO off, monitor below its max
    refresh rate, non-native resolution), each with step-by-step instructions,
  - **Hardware worth upgrading**: GPU, CPU (same socket or a new platform with CPU + motherboard + RAM),
    memory and storage, rated *Big / Noticeable / Small boost* by the expected FPS gain, with a
    "best value" pick among several priced alternatives,
  - **Tips (optional)**: advice that depends on taste, e.g. DLSS/FSR upscaling or a driver update,
  - **No change needed**: components that are fine.
- **Product details window** for every proposed part: why it is recommended (gain at your
  resolution, comparison with cheaper and pricier alternatives, VRAM, ray tracing, CPU headroom,
  PSU requirement, stock), product description and specs, measured FPS next to your current part,
  and links to the sources: Tom's Hardware, PassMark, TechPowerUp, YouTube comparisons and shop offers.
- **Self-built database**: HardwareHawk downloads gaming benchmarks and current shop prices
  itself and keeps the result locally (see below).
- **Reports**: export your configuration and recommendations to **PDF** or to a self-contained
  **HTML** file ([sample PDF](docs/sample_report_pl.pdf)). Optionally hide the PC name.
- **English and Polish**: the language follows Windows and can be changed in Settings.
- Dark UI with a teal-green accent.

### Screenshots

| Potential upgrade | Product details |
|---|---|
| <img src="docs/screenshots/upgrade_en.png" width="440"> | <img src="docs/screenshots/product_dialog_en.png" width="440"> |
| **Report** | **Settings: data sources** |
| <img src="docs/screenshots/report_en.png" width="440"> | <img src="docs/screenshots/settings_en.png" width="440"> |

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

### Where the data comes from

On first start (and then whenever the data is older than 7 days, or when you click
**Build database from internet**) HardwareHawk reads these public pages and builds
`%APPDATA%\HardwareHawk\hardware_db.json`:

| Source | Used for |
|---|---|
| [Tom's Hardware GPU benchmarks hierarchy](https://www.tomshardware.com/reviews/gpu-hierarchy,4388.html) | measured FPS of ~50 graphics cards at 1080p / 1440p / 4K Ultra and in ray tracing |
| [Tom's Hardware CPU benchmarks hierarchy](https://www.tomshardware.com/reviews/cpu-hierarchy,4312.html) | gaming score, architecture, cores, clocks, power and US street price of current CPUs |
| [PassMark](https://www.videocardbenchmark.net/gpu_list.php) ([CPU](https://www.cpubenchmark.net/singleThread.html)) | fallback scores for your own parts when Tom's Hardware no longer tests them |
| [x-kom](https://www.x-kom.pl) and [Ceneo](https://www.ceneo.pl) | current lowest prices in PLN and whether a part is still sold |

The performance model's constants (FPS per index point, how FPS scales with resolution, the
CPU limit) are fitted to the downloaded measurements on every build. Only parts that could be an
upgrade for your PC are priced, with one request per shop at a time and a pause between requests.
If a shop shows an anti-bot check it is skipped for that build. Without internet the app uses a
bundled catalog ([`tools/build_seed.py`](tools/build_seed.py)) with approximate data.

### How the estimates work

Each GPU gets a gaming index (% of the fastest card at 1440p Ultra) and each CPU a gaming
score (% of the fastest gaming CPU). HardwareHawk then estimates:

- the **GPU limit**: frames per second the card can render at your resolution
  (scaled by pixel count),
- the **CPU limit**: frames per second the processor can prepare (reduced for
  single-channel memory or too little RAM),
- the **result** as a soft minimum of the two limits.

The FPS figures are estimates for high settings without upscaling, so treat them as a
guide. What matters is how components compare, and that tells you which upgrade pays off.

### Project structure

```
hardwarehawk/
  hardware/   detection (WMI, registry, WinAPI, psutil) and data models
  upgrade/    web sources & database builder, performance model, advisor and explanations
  report/     HTML report generator (PDF is printed from the same HTML)
  ui/         theme, icons, custom widgets, pages and main window
  locales/    en.json, pl.json
  data/       seed_catalog.json (offline fallback + product notes)
tools/        seed catalog generator
```

### Privacy

HardwareHawk sends nothing about your computer anywhere. Network requests only read the public
benchmark and shop pages listed above (automatic refresh can be turned off in Settings).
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
- Zakładka **Potencjalny upgrade** podzielona według tego, co dana pozycja dla Ciebie oznacza:
  - **Do poprawienia w ustawieniach (za darmo)**: rzeczy źle ustawione w komputerze (wyłączony XMP/EXPO,
    monitor poniżej maksymalnego odświeżania, rozdzielczość inna niż natywna) z instrukcją krok po kroku,
  - **Sprzęt warty wymiany**: karta graficzna, procesor (to samo gniazdo albo nowa platforma: CPU + płyta + RAM),
    pamięć i dyski, z oceną *Duży / Odczuwalny / Mały wzrost* według przewidywanego zysku FPS i wyborem
    „najlepszy stosunek” spośród kilku wycenionych alternatyw,
  - **Porady (opcjonalne)**: wskazówki zależne od gustu, np. upscaling DLSS/FSR czy aktualizacja sterownika,
  - **Bez potrzeby zmian**: podzespoły, które są w porządku.
- **Okno szczegółów produktu** dla każdej proponowanej części: dlaczego ją polecamy (zysk w Twojej
  rozdzielczości, porównanie z tańszą i droższą alternatywą, VRAM, ray tracing, zapas procesora,
  wymagany zasilacz, dostępność), opis i specyfikacja, zmierzone FPS obok Twojej obecnej części
  oraz linki do źródeł: Tom's Hardware, PassMark, TechPowerUp, porównania na YouTube i oferty sklepów.
- **Samodzielnie budowana baza**: HardwareHawk sam pobiera benchmarki z gier i aktualne ceny ze
  sklepów, a wynik zapisuje lokalnie (szczegóły niżej).
- **Raporty**: eksport konfiguracji i rekomendacji do **PDF** lub samodzielnego pliku **HTML**
  ([przykładowy PDF](docs/sample_report_pl.pdf)). Opcjonalnie z ukrytą nazwą komputera.
- **Polski i angielski**: język zgodny z systemem Windows, do zmiany w Ustawieniach.
- Ciemny interfejs z turkusowo-zielonym akcentem.

### Zrzuty ekranu

| Przegląd | Potencjalny upgrade |
|---|---|
| <img src="docs/screenshots/overview_pl.png" width="440"> | <img src="docs/screenshots/upgrade_pl.png" width="440"> |
| **Szczegóły produktu** | **Ustawienia: źródła danych** |
| <img src="docs/screenshots/product_dialog_pl.png" width="440"> | <img src="docs/screenshots/settings_pl.png" width="440"> |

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

### Skąd pochodzą dane

Przy pierwszym uruchomieniu (a potem zawsze, gdy dane mają więcej niż 7 dni, albo po kliknięciu
**Zbuduj bazę z internetu**) HardwareHawk odczytuje te publiczne strony i buduje plik
`%APPDATA%\HardwareHawk\hardware_db.json`:

| Źródło | Do czego |
|---|---|
| [Tom's Hardware – ranking kart graficznych](https://www.tomshardware.com/reviews/gpu-hierarchy,4388.html) | zmierzone FPS ok. 50 kart w 1080p / 1440p / 4K Ultra i w ray tracingu |
| [Tom's Hardware – ranking procesorów](https://www.tomshardware.com/reviews/cpu-hierarchy,4312.html) | wynik w grach, architektura, rdzenie, taktowanie, pobór mocy i cena w USA |
| [PassMark](https://www.videocardbenchmark.net/gpu_list.php) ([CPU](https://www.cpubenchmark.net/singleThread.html)) | zapasowe wyniki dla Twoich części, których Tom's Hardware już nie testuje |
| [x-kom](https://www.x-kom.pl) i [Ceneo](https://www.ceneo.pl) | aktualne najniższe ceny w PLN i informacja, czy część jest jeszcze w sprzedaży |

Stałe modelu wydajności (FPS na punkt indeksu, skalowanie z rozdzielczością, limit procesora)
są przy każdym budowaniu dopasowywane do pobranych pomiarów. Wyceniane są tylko części, które
mogą być upgradem dla Twojego komputera, po jednym zapytaniu do sklepu naraz i z przerwą między
zapytaniami. Jeśli sklep pokaże zabezpieczenie antybotowe, jest pomijany przy tym budowaniu.
Bez internetu program korzysta z wbudowanego katalogu ([`tools/build_seed.py`](tools/build_seed.py))
z orientacyjnymi danymi.

### Jak liczone są szacunki

Każda karta graficzna dostaje indeks w grach (% najszybszej karty w 1440p Ultra), a każdy procesor
wynik w grach (% najszybszego procesora do gier). Na ich podstawie HardwareHawk szacuje:

- **limit GPU**: ile klatek na sekundę karta wyrenderuje w Twojej rozdzielczości
  (skalowany liczbą pikseli),
- **limit CPU**: ile klatek procesor zdąży przygotować (obniżony przy pamięci w trybie
  single channel lub zbyt małej ilości RAM),
- **wynik** jako „miękkie minimum” obu limitów.

Liczby FPS to szacunki dla wysokich ustawień bez upscalingu, więc traktuj je orientacyjnie.
Liczy się porównanie między podzespołami, bo to ono pokazuje, który upgrade się opłaca.

### Prywatność

HardwareHawk nie wysyła nigdzie żadnych danych o Twoim komputerze. Zapytania sieciowe tylko
odczytują wymienione wyżej publiczne strony z benchmarkami i sklepów (automatyczne odświeżanie
można wyłączyć w Ustawieniach). Przyciski cen i benchmarków otwierają przeglądarkę.

### Licencja

[MIT](LICENSE)
