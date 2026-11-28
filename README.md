# IDX GSVI CDP Harvester (`idx-gsvi-cdp-harvester`)

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Playwright-CDP-2EAD33?logo=playwright&logoColor=white)](https://playwright.dev/)
[![Pandas](https://img.shields.io/badge/Pandas-Data%20Panel-150458?logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A browser-attached Google Search Volume Index (GSVI) data pipeline for Indonesia Stock Exchange (IDX / BEI) equities. Built for empirical market microstructure and retail investor attention research (2021 to 2024 observation window), replicating the stock-level retail attention framework of Shen et al. (2026) on Indonesian equity data.

Instead of relying on unauthenticated third-party scrapers that trigger HTTP 429 blocks, this pipeline attaches to an active Chromium session over the Chrome DevTools Protocol (CDP) and executes two-stage `window.fetch()` requests directly inside the browser tab. Requests inherit the authenticated browser context, cookies, and TLS fingerprint without full page reloads.

---

## Executive Overview & Core Capabilities

- **KSEI Universe Extraction:** Parses pipe-delimited KSEI Depository snapshots (`Balancepos*.txt`), filters strictly for four-letter ordinary equities (`^[A-Z]{4}$`), and computes domestic retail ownership share (`Retail_Local_Pct`).
- **Lexical Ticker Disambiguation:** Resolves Indonesian and English homograph tickers (such as `BACA`, `FILM`, `WOOD`, `BUMI`) by prefixing `"saham "` only where needed (`SMART_HYBRID` mode).
- **In-Page CDP `window.fetch()` Injection:** Executes two-stage `/trends/api/explore` and `/trends/api/widgetdata/multiline` calls inside the user's live Chrome/Edge tab over port `9222`, inheriting real session state with randomized jitter and batch cooldowns.
- **Balanced 48-Month Panel Aggregation:** Converts weekly UNIX timestamps into monthly arithmetic means (`GSVI_Raw`), weekly peaks (`GSVI_Max_Week`), and $\ln(1 + \text{GSVI\_Raw})$, padding zero-volume issuers to 48 rows (`ZERO_VOLUME`) to prevent survivorship bias.
- **Atomic Checkpointing & Auto-Resume:** Persists completed 48-month ticker blocks incrementally to `gsvi_injected_checkpoint.csv` so interrupted runs resume cleanly from the last completed issuer.

---

## Visual End-to-End Pipeline

```mermaid
flowchart LR
    subgraph Stage1["1. Universe Extraction"]
        A["KSEI Balancepos*.txt<br/>(Pipe-Delimited Snapshot)"] --> B["ksei_loader.py<br/>Filter Type == EQUITY<br/>Regex ^[A-Z]{4}$"]
        E["financial_tickers_exclusion.txt"] -. "Optional Filter" .-> B
    end

    subgraph Stage2["2. Lexical Disambiguation"]
        B --> C["keyword_resolver.py<br/>SMART_HYBRID Mode<br/>('TLKM' vs 'saham BACA')"]
    end

    subgraph Stage3["3. CDP Browser Injection"]
        C --> D["trends_injector.py<br/>Playwright CDP Port 9222"]
        D <--> F["Google Trends Tab<br/>Stage A: /trends/api/explore<br/>Stage B: /widgetdata/multiline"]
    end

    subgraph Stage4["4. Panel Aggregation"]
        D --> G["gsvi_aggregator.py<br/>Weekly UNIX -> 48 Months<br/>GSVI_Raw & ln(1 + GSVI_Raw)"]
    end

    subgraph Stage5["5. Atomic Persistence"]
        G --> H["checkpoint_manager.py<br/>gsvi_injected_checkpoint.csv"]
        H --> I["Final Panel Dataset<br/>parsed_google_trends_gsvi_2021_2024.csv"]
    end
```

---

## System Architecture & Module Map

```mermaid
graph TD
    CLI["gsvi_harvester.py<br/>(CLI Orchestrator & Rich UI)"] --> CFG["config.py<br/>(Parameters, Modes & Lexicons)"]
    CLI --> KSEI["ksei_loader.py<br/>(KSEI Parser & Equity Filter)"]
    CLI --> RES["keyword_resolver.py<br/>(Ticker Disambiguation)"]
    CLI --> INJ["trends_injector.py<br/>(Playwright CDP & JS Fetch)"]
    CLI --> AGG["gsvi_aggregator.py<br/>(48-Month Panel & Log Transform)"]
    CLI --> CHK["checkpoint_manager.py<br/>(Atomic CSV Persistence)"]

    KSEI -. "Reads" .-> RAW["Balancepos*.txt"]
    KSEI -. "Reads" .-> FIN["financial_tickers_exclusion.txt"]
    KSEI -. "Exports" .-> QUEUE["ksei_equity_tickers_extracted.csv"]

    BAT["launch_chrome_cdp.bat / .ps1"] -. "Starts Port 9222" .-> CHROME["Chrome / Edge Browser<br/>(trends.google.com)"]
    INJ <-->|"CDP WebSocket"| CHROME
    DIAG["check_status.py"] -. "Checks HTTP 429" .-> CHROME

    CHK -. "Appends" .-> CP["gsvi_injected_checkpoint.csv"]
    CHK -. "Exports" .-> OUT["parsed_google_trends_gsvi_2021_2024.csv"]
    TEST["test_suite.py"] -. "Verifies" .-> KSEI
    TEST -. "Verifies" .-> RES
    TEST -. "Verifies" .-> AGG
    TEST -. "Verifies" .-> CHK
```

### Stage-by-Stage Engineering Breakdown

1. **KSEI Equity Universe & Retail Ownership Extraction (`ksei_loader.py`)**
   - Scans the working directory for pipe-delimited KSEI Depository (`BalanceposYYYYMMDD.txt`) snapshots.
   - Filters strictly for `Type == 'EQUITY'` and four-letter alphabetic ordinary share codes (`^[A-Z]{4}$`), stripping out structured warrants (`-W`), rights (`-R`), preferred shares (`P`), and mutual funds/ETFs (`X*`).
   - Computes domestic individual investor ownership share from the local and foreign depository columns:
     $$\text{Retail\_Local\_Pct} = \frac{\text{Local ID}}{\text{Total Shares (Local + Foreign)}} \times 100\%$$
   - Supports optional non-financial purposive sampling (`--exclude-financials`) via `financial_tickers_exclusion.txt`.

2. **Lexical Ticker Disambiguation (`keyword_resolver.py`)**
   - Many four-letter IDX tickers collide with high-frequency Indonesian or English nouns and verbs (`BACA`, `FILM`, `WOOD`, `BUMI`, `DEWA`, `KOTA`, `UANG`, `LIFE`, `BANK`). Querying raw strings for these tickers measures general vocabulary traffic rather than equity search attention.
   - Supports three resolution strategies:
     - `SMART_HYBRID` (default): Prefixes `"saham "` only when a ticker belongs to the curated ambiguous lexicon in `config.py` (e.g., `BACA` becomes `"saham BACA"`, while distinct acronyms like `TLKM` or `BBCA` remain `"TLKM"` and `"BBCA"`).
     - `RAW_TICKER`: Queries the exact four-letter code for every issuer.
     - `ALL_PREFIX_SAHAM`: Prefixes `"saham "` to all tickers uniformly.

3. **In-Page CDP `window.fetch()` Injection (`trends_injector.py`)**
   - Connects over local port `9222` to a live Chrome or Edge session opened at `https://trends.google.com/trends/explore?geo=ID`.
   - Evaluates an asynchronous JavaScript payload inside the active DOM context:
     1. Calls `/trends/api/explore` with the target keyword, geography (`ID`), timezone offset (`-420` for UTC+7), and timeframe (`2021-01-01 2024-12-31`).
     2. Strips Google's 5-byte XSSI prefix (`)]}',\n`), parses the JSON payload, and extracts the single-use `TIMESERIES` widget token and request descriptor.
     3. Calls `/trends/api/widgetdata/multiline` using the token to retrieve the weekly search volume vector.
   - Incorporates randomized inter-request jitter (`5.0` to `9.5` seconds), periodic batch cooldown pauses (60 seconds every 40 requests), and audible alerts with automatic exponential backoff if HTTP `429` or `403` responses occur.

4. **Weekly-to-Monthly Panel Aggregation (`gsvi_aggregator.py`)**
   - Google Trends returns weekly observations for multi-year windows (`2021-01-01` to `2024-12-31`).
   - Converts each weekly UNIX timestamp (10-digit seconds or 13-digit milliseconds) to its `YYYY-MM` bucket and computes a balanced 48-month panel per issuer:
     $$\text{GSVI\_Raw}_{i,t} = \frac{1}{W_{i,t}} \sum_{w=1}^{W_{i,t}} \text{SVI}_{i,w,t}, \quad \text{Ln\_GSVI}_{i,t} = \ln\left(1 + \text{GSVI\_Raw}_{i,t}\right)$$
   - Issuers with insufficient search volume (`timelineData: []`) receive a complete 48-month zero-filled series (`GSVI_Raw = 0.0`, `Ln_GSVI = 0.0`, `Fetch_Status = 'ZERO_VOLUME'`) so the resulting panel remains balanced without survivorship drops.

5. **Atomic Checkpointing & Auto-Resume (`checkpoint_manager.py`)**
   - Flushes each ticker's 48 monthly rows immediately to `gsvi_injected_checkpoint.csv`.
   - On startup, scans the checkpoint file and skips any ticker that already has 48 unique monthly observations, allowing interrupted runs to resume from the exact point of termination.
   - Upon completion, deduplicates and sorts the panel by `(Code, YearMonth)` into `parsed_google_trends_gsvi_2021_2024.csv`.

---

## Repository Structure

```text
idx-gsvi-cdp-harvester/
├── config.py                          # Timeframes, geographic parameters, rate limits, and ambiguous ticker lexicon
├── ksei_loader.py                     # KSEI Balancepos pipe-delimited parser and ordinary equity filter
├── keyword_resolver.py                # Lexical disambiguation engine (SMART_HYBRID, RAW_TICKER, ALL_PREFIX_SAHAM)
├── trends_injector.py                 # Playwright CDP connector and two-stage in-page window.fetch() injector
├── gsvi_aggregator.py                 # Weekly UNIX timestamp converter, 48-month aggregator, and log transformer
├── checkpoint_manager.py              # Atomic CSV checkpoint writer, resume tracker, and panel finalizer
├── gsvi_harvester.py                  # Main CLI orchestrator with Rich terminal progress and diagnostics
├── check_status.py                    # Standalone diagnostic script to verify Google Trends IP status
├── test_suite.py                      # Unit and integration test suite (6 core verification checks)
├── financial_tickers_exclusion.txt    # Editable list of IDX financial sector tickers for --exclude-financials
├── launch_chrome_cdp.bat              # Windows Batch launcher for Chrome/Edge remote debugging on port 9222
├── launch_chrome_cdp.ps1              # Windows PowerShell launcher for Chrome/Edge remote debugging on port 9222
├── requirements.txt                   # Python package dependencies
├── LICENSE                            # MIT License
├── .gitignore                         # Exclusions for KSEI snapshots, CSV outputs, and caches
└── README.md                          # Architecture and usage documentation
```

---

## Installation & Prerequisites

1. **Python 3.10+** and Google Chrome or Microsoft Edge installed on the host machine.
2. Clone the repository and install required Python libraries:
   ```bash
   git clone https://github.com/<your-username>/idx-gsvi-cdp-harvester.git
   cd idx-gsvi-cdp-harvester
   pip install -r requirements.txt
   playwright install chromium
   ```
3. Place your KSEI Depository snapshot file (matching `Balancepos*.txt`, pipe-delimited `|`) in the project root directory (or pass a custom path via `--ksei-folder`).

---

## Usage Guide

### 1. Launch Browser with Remote Debugging (Port 9222)

Start Chrome or Edge with remote debugging enabled using either helper script:

```powershell
# PowerShell
.\launch_chrome_cdp.ps1
```
```cmd
:: Command Prompt
launch_chrome_cdp.bat
```

The browser opens `https://trends.google.com/trends/explore?geo=ID` using a dedicated profile directory (`~/.chrome_gsvi_debug_profile`). Signing into a Google account in that window improves session trust and reduces rate-limit frequency.

*(Alternatively, pass `--auto-launch` to `gsvi_harvester.py` to let Playwright launch Chrome automatically.)*

### 2. Verify KSEI Queue & Test a Single Ticker

Run a dry extraction without connecting to the browser to inspect the filtered equity list and keyword disambiguation:

```bash
# Extract all ordinary equities
python gsvi_harvester.py --dry-run

# Extract non-financial ordinary equities only
python gsvi_harvester.py --dry-run --exclude-financials
```

Verify browser connectivity and in-page extraction on a single ticker before starting a full batch:

```bash
python gsvi_harvester.py --test-ticker TLKM
```

### 3. Run the Full Harvesting Pipeline

```bash
# Harvest all extracted KSEI ordinary equities
python gsvi_harvester.py

# Harvest non-financial ordinary equities only
python gsvi_harvester.py --exclude-financials

# Harvest the first N tickers for staged testing
python gsvi_harvester.py --limit 10
```

If interrupted (`Ctrl+C` or network drop), re-run the exact same command to resume from `gsvi_injected_checkpoint.csv`.

---

## CLI Reference (`gsvi_harvester.py`)

| Argument | Default | Description |
| :--- | :--- | :--- |
| `--ksei-folder <PATH>` | `.` | Directory containing KSEI `Balancepos*.txt` snapshot files |
| `--ksei-mode <MODE>` | `LATEST_FILE_ONLY` | `LATEST_FILE_ONLY` (most recent snapshot) or `ALL_FILES_UNION` (union across all files) |
| `--keyword-mode <MODE>` | `SMART_HYBRID` | `SMART_HYBRID`, `RAW_TICKER`, or `ALL_PREFIX_SAHAM` |
| `--exclude-financials` | `False` | Excludes banks, multifinance, insurance, and securities listed in `financial_tickers_exclusion.txt` |
| `--port <INT>` | `9222` | Chromium remote debugging port |
| `--auto-launch` | `False` | Launches Google Chrome automatically if port `9222` is not active |
| `--headless` | `False` | Runs Chrome in headless mode when combined with `--auto-launch` |
| `--dry-run` | `False` | Parses KSEI files and exports `ksei_equity_tickers_extracted.csv` without connecting to Chrome |
| `--test-ticker <CODE>` | `None` | Fetches and aggregates a single ticker (e.g., `TLKM` or `BACA`) and prints the result |
| `--limit <N>` | `None` | Limits execution to the first `N` unharvested tickers in the queue |

---

## Output Data Schemas

### 1. Extracted KSEI Universe (`ksei_equity_tickers_extracted.csv`)

Generated during Stage 1 from the local KSEI snapshot:

| Column | Type | Description |
| :--- | :--- | :--- |
| `Date` | String | Snapshot date from the KSEI file |
| `Code` | String | 4-letter IDX ordinary equity ticker |
| `Type` | String | Instrument classification (`EQUITY`) |
| `Price` | Float | Reference closing price recorded by KSEI |
| `Sec. Num` | Float | Total registered securities count |
| `Local ID` | Float | Shares held by domestic individual (retail) investors |
| `Total_Shares` | Float | Combined local and foreign shares recorded in KSEI |
| `Retail_Local_Pct` | Float | Domestic retail ownership percentage ($\text{Local ID} / \text{Total\_Shares} \times 100$) |
| `Is_Financial` | Boolean | `True` if listed in `financial_tickers_exclusion.txt` |
| `Source_File` | String | Source `Balancepos*.txt` filename |

### 2. Final Monthly Panel Dataset (`parsed_google_trends_gsvi_2021_2024.csv`)

Balanced monthly panel (48 rows per issuer, `2021-01` through `2024-12`):

| Column | Type | Description |
| :--- | :--- | :--- |
| `Code` | String | 4-letter IDX equity ticker (e.g., `TLKM`, `BACA`) |
| `Keyword_Used` | String | Resolved query sent to Google Trends (e.g., `TLKM`, `saham BACA`) |
| `YearMonth` | String | Monthly observation bucket (`YYYY-MM`, from `2021-01` to `2024-12`) |
| `GSVI_Raw` | Float | Monthly arithmetic mean of weekly search volume indices ($0.0$ to $100.0$) |
| `GSVI_Max_Week` | Integer | Peak weekly search volume index within the month ($0$ to $100$) |
| `Ln_GSVI` | Float | Log-transformed attention measure: $\ln(1 + \text{GSVI\_Raw})$ |
| `Weeks_Count` | Integer | Number of weekly data points aggregated in that month ($4$ or $5$, $0$ if `ZERO_VOLUME`) |
| `Fetch_Status` | String | `OK` when search volume data exists, or `ZERO_VOLUME` when Google Trends returns an empty series |

---

## Adapting the Pipeline for Other Markets or Timeframes

To reuse this architecture for another stock exchange, geography, or sample period, edit `config.py`:

- **Observation Window & Geography:** Update `START_DATE`, `END_DATE`, `GEO` (e.g., `"US"`, `"MY"`, `"SG"`), `HL`, and `TIMEZONE_OFFSET`.
- **Ambiguous Ticker Lexicon:** Replace `DEFAULT_AMBIGUOUS_TICKERS` in `config.py` and the prefix in `keyword_resolver.py` (e.g., changing `"saham "` to `"stock "`) to match the target language.
- **Custom Ticker Input:** If you are not using Indonesian KSEI `Balancepos*.txt` files, pass a list of ticker symbols directly to `KeywordResolver` and `TrendsInjector.harvest_ticker()`.

---

## Automated Verification

Run the unit test suite to verify KSEI extraction, 4-letter regex filtering, financial sector exclusion, lexical disambiguation, 48-month aggregation, $\ln(1 + \text{GSVI})$ transformation, zero-volume padding, and atomic checkpoint resumption:

```bash
python test_suite.py
```
