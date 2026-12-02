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
- **CPU-Z style detail tabs** - Processor, Mainboard, Memory, SPD and Graphics - each starting with a short
  explanation of what you are looking at, with tooltips (ⓘ) on technical fields:
  - processor codename, microarchitecture, process, CPUID, instruction sets, caches, live clock and per-thread load,
  - chipset, BIOS/UEFI, PCIe link of the graphics card,
  - memory channels, transfer rate, timings; every module's SPD data (part number, speed, voltage),
  - GPU IDs, board maker, VBIOS and - for NVIDIA - live clocks, load, power, temperature and fan,
  - graphics chip (code name, architecture, process, transistors, die size, launch, shaders / TMUs / ROPs,
    reference clocks) and memory (type, **memory chip manufacturer**, bus width, bandwidth), the current
    PCI Express link and **Resizable BAR** state - read from Windows and the graphics driver itself
    (NVML / NVAPI, AMD ADL, Intel Level Zero, Vulkan), no extra tool and no administrator rights needed.
    Resizable BAR switched off or a card running on fewer PCIe lanes shows up as a free fix in Potential upgrade.
  Overview tiles are clickable and open the matching tab. The Processor, Graphics and Memory tabs show your part
  among a few weaker and stronger models (with estimated FPS in your PC and prices).
- **Exact memory data on request**: live timings, XMP/EXPO profiles and chipset data need a kernel driver.
  HardwareHawk never runs as administrator - only when you press *Read exact data* it starts
  [CPU-Z](https://www.cpuid.com/softwares/cpu-z.html) (free, by CPUID) with a UAC prompt. If CPU-Z is
  missing, HardwareHawk asks before downloading the official portable version, verifies its CPUID
  signature, and can update or remove it in Settings.
- **Disk usage** (Tools): tick the drives, press *Analyse* and get per drive a chart by file type
  (games, video, programs, AI models...), the biggest folders, places worth cleaning (Recycle Bin, Downloads,
  temp files, shader caches, hiberfil.sys) and the largest files with *Show in Explorer*. Runs only on demand
  and is read-only - nothing is ever deleted.
- **Hardware simulator**: pick any processor, graphics card, memory, monitor and storage by hand and let
  *Potential upgrade* analyse that virtual PC as if it were detected - handy for checking a friend's PC or a planned build.
- **Plan a new monitor**: on *Potential upgrade* choose a target resolution (1080p, 1440p, 4K, ultrawide 21:9 / 32:9) -
  the bottleneck analysis, FPS estimates and part recommendations are recalculated for it, and the cost of a
  matching monitor is added.
- **Bottleneck analysis**: CPU limit vs GPU limit at your resolution, plus a table for 1080p / 1440p / 4K
  and - for ultrawide monitors - the matching 21:9 or 32:9 resolutions.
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
- **Self-built database**: HardwareHawk downloads gaming benchmarks and prices itself, once, and keeps
  using them until you click **Rebuild database** (under *Rescan hardware*). The build date is shown
  there - yellow after a week, red after a month.
- **Suggested price comparison**: in Poland every shop price is compared with the manufacturer's
  suggested price (US MSRP converted at the NBP rate incl. 23% VAT), e.g. *+50% above the suggested
  price*. Outside Poland no shops are searched - the manufacturer's suggested prices (MSRP) are shown.
- **Reports**: export your configuration and recommendations to **PDF** or to a self-contained
  **HTML** file ([sample PDF](docs/sample_report_pl.pdf)). Optionally hide the PC name.
- **English and Polish**: the language follows Windows and can be changed in Settings.
- Dark UI with a teal-green accent.

### Screenshots

| Processor | Memory |
|---|---|
| <img src="docs/screenshots/cpu_en.png" width="440"> | <img src="docs/screenshots/memory_en.png" width="440"> |
| **Potential upgrade** | **Product details** |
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

On first start - and afterwards only when you click **Rebuild database** - HardwareHawk reads these
public pages and builds `%APPDATA%\HardwareHawk\hardware_db.json`:

| Source | Used for |
|---|---|
| [Tom's Hardware GPU benchmarks hierarchy](https://www.tomshardware.com/reviews/gpu-hierarchy,4388.html) | measured FPS of ~50 graphics cards at 1080p / 1440p / 4K Ultra and in ray tracing |
| [Tom's Hardware CPU benchmarks hierarchy](https://www.tomshardware.com/reviews/cpu-hierarchy,4312.html) | gaming score, architecture, cores, clocks, power and US street price of current CPUs |
| [PassMark](https://www.videocardbenchmark.net/gpu_list.php) ([CPU](https://www.cpubenchmark.net/singleThread.html)) | fallback scores for your own parts when Tom's Hardware no longer tests them |
| Tom's Hardware (both tables) | manufacturer's suggested prices (US MSRP) |
| [NBP](https://api.nbp.pl) | USD/PLN exchange rate to convert MSRPs to PLN incl. VAT (Poland only) |
| [x-kom](https://www.x-kom.pl), [Morele](https://www.morele.net), [Komputronik](https://www.komputronik.pl), [Ceneo](https://www.ceneo.pl) | current lowest prices in PLN and whether a part is still sold (Poland only) |
| [Wikipedia](https://en.wikipedia.org/wiki/List_of_Nvidia_graphics_processing_units) lists of NVIDIA, AMD and Intel GPUs | reference specification of ~1000 graphics cards (chip, units, memory, process, clocks) - stored in `gpu_specs.json` |
| [pci.ids](https://pci-ids.ucw.cz) | graphics chip name for every PCI device ID |

The performance model's constants (FPS per index point, how FPS scales with resolution, the
CPU limit) are fitted to the downloaded measurements on every build. Only parts that could be an
upgrade for your PC are priced, with one request per shop at a time and a pause between requests.
If a shop shows an anti-bot check or blocks requests it is skipped for that build (Ceneo and
Komputronik often do; Allegro always does, so it is only offered as a search link). Without internet the app uses a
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

[CC BY-NC-SA 4.0](LICENSE) - free to use, modify and share; **no commercial use**; forks and modified
versions must be released under the same license, so the project always stays open. Note that this is a
"source-available" license rather than an OSI-approved open-source license, because it forbids commercial
use. Versions 1.0.0 and 1.1.0 were released under MIT.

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
- **Zakładki szczegółów w stylu CPU-Z** - Procesor, Płyta główna, Pamięć, SPD i Grafika - każda zaczyna się
  krótkim wyjaśnieniem, na co patrzymy, a pola techniczne mają podpowiedzi (ⓘ):
  - nazwa kodowa procesora, mikroarchitektura, proces, CPUID, zestawy instrukcji, cache, taktowanie i obciążenie wątków na żywo,
  - chipset, BIOS/UEFI, łącze PCIe karty graficznej,
  - kanały pamięci, prędkość transferu, timingi; dane SPD każdego modułu (numer części, prędkość, napięcie),
  - identyfikatory GPU, producent karty, VBIOS oraz - dla NVIDII - zegary, obciążenie, pobór mocy, temperatura i wentylator na żywo,
  - układ graficzny (nazwa kodowa, architektura, proces, tranzystory, rozmiar, premiera, shadery / TMU / ROP,
    taktowania referencyjne) i pamięć (typ, **producent kości**, szyna, przepustowość), bieżące łącze PCI Express
    i stan **Resizable BAR** - odczytywane z Windows i samego sterownika karty (NVML / NVAPI, AMD ADL,
    Intel Level Zero, Vulkan), bez dodatkowych programów i bez uprawnień administratora.
    Wyłączony Resizable BAR albo karta pracująca na mniejszej liczbie linii PCIe pojawia się jako darmowa poprawka w Potencjalnym upgradzie.
  Kafelki w Przeglądzie są klikalne i otwierają odpowiednią zakładkę. Zakładki Procesor, Grafika i Pamięć pokazują
  Twoją część na tle kilku słabszych i mocniejszych modeli (z szacowanym FPS w Twoim komputerze i cenami).
- **Dokładne dane pamięci na żądanie**: bieżące timingi, profile XMP/EXPO i dane chipsetu wymagają sterownika jądra.
  HardwareHawk nigdy nie działa jako administrator - dopiero po kliknięciu *Odczytaj dokładne dane* uruchamia
  [CPU-Z](https://www.cpuid.com/softwares/cpu-z.html) (darmowy, firmy CPUID) z oknem UAC. Jeśli CPU-Z nie ma,
  HardwareHawk pyta przed pobraniem oficjalnej wersji przenośnej, sprawdza jej podpis CPUID, a w Ustawieniach
  pozwala ją aktualizować lub usunąć.
- **Zajętość dysków** (Narzędzia): zaznaczasz dyski, klikasz *Analizuj* i dla każdego dysku dostajesz wykres
  według typów plików (gry, wideo, programy, modele AI...), największe foldery, miejsca warte posprzątania (Kosz,
  Pobrane, pliki tymczasowe, pamięć shaderów, hiberfil.sys) i największe pliki z przyciskiem *Pokaż w Eksploratorze*.
  Działa tylko na żądanie i wyłącznie odczytuje - niczego nie usuwa.
- **Symulator sprzętu**: wybierasz ręcznie dowolny procesor, kartę graficzną, pamięć, monitor i dysk, a *Potencjalny
  upgrade* analizuje taki wirtualny komputer tak, jakby został wykryty - przydatne do sprawdzenia komputera znajomego
  albo planowanego zestawu.
- **Planowanie nowego monitora**: w *Potencjalnym upgradzie* wybierasz docelową rozdzielczość (1080p, 1440p, 4K,
  panoramiczne 21:9 / 32:9) - analiza wąskiego gardła, szacowane FPS i rekomendacje części przeliczają się dla niej,
  a dochodzi koszt pasującego monitora.
- **Analiza wąskiego gardła**: limit CPU i limit GPU w Twojej rozdzielczości oraz tabela dla 1080p / 1440p / 4K
  i - przy monitorach panoramicznych - odpowiednich rozdzielczości 21:9 lub 32:9.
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
- **Samodzielnie budowana baza**: HardwareHawk sam pobiera benchmarki z gier i ceny - raz - i używa ich,
  dopóki nie klikniesz **Zbuduj bazę ponownie** (pod *Skanuj ponownie*). Tam też widać datę zbudowania -
  na żółto po tygodniu, na czerwono po miesiącu.
- **Porównanie z ceną sugerowaną**: w Polsce każda cena ze sklepu jest porównywana z ceną sugerowaną
  przez producenta (MSRP z USA przeliczone po kursie NBP z 23% VAT), np. *+50% drożej niż cena sugerowana*.
  Poza Polską sklepy nie są przeszukiwane - pokazywane są ceny sugerowane producenta (MSRP).
- **Raporty**: eksport konfiguracji i rekomendacji do **PDF** lub samodzielnego pliku **HTML**
  ([przykładowy PDF](docs/sample_report_pl.pdf)). Opcjonalnie z ukrytą nazwą komputera.
- **Polski i angielski**: język zgodny z systemem Windows, do zmiany w Ustawieniach.
- Ciemny interfejs z turkusowo-zielonym akcentem.

### Zrzuty ekranu

| Procesor | Grafika |
|---|---|
| <img src="docs/screenshots/cpu_pl.png" width="440"> | <img src="docs/screenshots/gpu_pl.png" width="440"> |
| **Przegląd** | **Potencjalny upgrade** |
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

Przy pierwszym uruchomieniu - a potem tylko po kliknięciu **Zbuduj bazę ponownie** - HardwareHawk
odczytuje te publiczne strony i buduje plik `%APPDATA%\HardwareHawk\hardware_db.json`:

| Źródło | Do czego |
|---|---|
| [Tom's Hardware – ranking kart graficznych](https://www.tomshardware.com/reviews/gpu-hierarchy,4388.html) | zmierzone FPS ok. 50 kart w 1080p / 1440p / 4K Ultra i w ray tracingu |
| [Tom's Hardware – ranking procesorów](https://www.tomshardware.com/reviews/cpu-hierarchy,4312.html) | wynik w grach, architektura, rdzenie, taktowanie, pobór mocy i cena w USA |
| [PassMark](https://www.videocardbenchmark.net/gpu_list.php) ([CPU](https://www.cpubenchmark.net/singleThread.html)) | zapasowe wyniki dla Twoich części, których Tom's Hardware już nie testuje |
| Tom's Hardware (obie tabele) | ceny sugerowane przez producentów (MSRP w USA) |
| [NBP](https://api.nbp.pl) | kurs USD/PLN do przeliczenia MSRP na złotówki z VAT (tylko Polska) |
| [x-kom](https://www.x-kom.pl), [Morele](https://www.morele.net), [Komputronik](https://www.komputronik.pl), [Ceneo](https://www.ceneo.pl) | aktualne najniższe ceny w PLN i informacja, czy część jest w sprzedaży (tylko Polska) |
| [Wikipedia](https://en.wikipedia.org/wiki/List_of_Nvidia_graphics_processing_units) - listy GPU NVIDIA, AMD i Intel | specyfikacja referencyjna ok. 1000 kart graficznych (układ, jednostki, pamięć, proces, taktowania) - zapisywana w `gpu_specs.json` |
| [pci.ids](https://pci-ids.ucw.cz) | nazwa układu graficznego dla każdego identyfikatora PCI |

Stałe modelu wydajności (FPS na punkt indeksu, skalowanie z rozdzielczością, limit procesora)
są przy każdym budowaniu dopasowywane do pobranych pomiarów. Wyceniane są tylko części, które
mogą być upgradem dla Twojego komputera, po jednym zapytaniu do sklepu naraz i z przerwą między
zapytaniami. Jeśli sklep pokaże zabezpieczenie antybotowe lub zablokuje zapytania, jest pomijany przy tym budowaniu
(Ceneo i Komputronik robią to często, Allegro zawsze - dlatego jest dostępne tylko jako link).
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

[CC BY-NC-SA 4.0](LICENSE) - można używać, modyfikować i udostępniać za darmo; **bez użytku komercyjnego**;
forki i zmodyfikowane wersje muszą być wydane na tej samej licencji, więc projekt zawsze pozostaje otwarty.
Formalnie to licencja typu „source-available”, a nie zatwierdzona przez OSI licencja open source, bo zakazuje
użytku komercyjnego. Wersje 1.0.0 i 1.1.0 zostały wydane na licencji MIT.
