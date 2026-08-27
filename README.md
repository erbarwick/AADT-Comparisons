# AADT Comparisons

This repository contains scripts for downloading traffic volume data from
Caltrans PeMS and comparing three independent estimates of Annual Average
Daily Traffic (AADT) at selected detector stations:

1. **PeMS AADT** — the monthly AADT estimate reported by PeMS directly.
2. **Flow-derived AADT** — monthly total flow from PeMS divided by the number
   of days in the month.
3. **Caltrans Traffic Census AADT** — the yearly value published in the
   Caltrans Traffic Census Program tables, matched to the station by district,
   route, and closest postmile.

The end product is one CSV per station
(`data/<project>/<station>/output/comparison_table.csv`) with one row per
month from January 2013 through December 2024 and one column per source.
Months with no data are marked `No data`.

---

## Repository layout

```
AADT Comparisons/
├── README.md
├── AADT Comparisons.md          # notes document; not used by the scripts
├── data/                        # data tree (see "Data directory" below)
│   ├── ALL_CENSUS_STATIONS.tsv
│   ├── ALL_CENSUS_AADT.tsv      # present in the repo; not read by these scripts
│   ├── CT_CENSUS_AADT/          # one Caltrans census workbook per year
│   ├── 400000680_D4/            # project folders containing station folders
│   ├── 418000244_D4/
│   └── 715000075_D7/
├── pems/                        # PeMSHandler package (has its own README)
│   ├── __init__.py
│   ├── handler.py
│   ├── settings.py
│   └── requirements.txt
└── scripts/
    ├── download_pems_annual.py  # pipeline step 1: download PeMS data
    ├── aadt_compare.py          # pipeline step 2: build comparison tables
    ├── get_census_stations.py   # utility: find nearby census stations
    ├── debug_census.py          # diagnostic: census workbook parsing
    └── pems_bulk_dl.py          # experimental: PeMS Clearinghouse bulk download
```

| Script | Role | Required for the main pipeline |
|---|---|---|
| `scripts/download_pems_annual.py` | Downloads per-year AADT and flow text exports from PeMS for each station folder found under `ROOT_DATA`. | Yes — run first |
| `scripts/aadt_compare.py` | Builds the monthly comparison table per station from the downloaded PeMS files plus the Caltrans census workbooks. | Yes — run second |
| `scripts/get_census_stations.py` | Utility: given one station's AADT export, lists the five closest census stations on the same freeway/district by postmile. Used to decide which stations to download/compare. | No |
| `scripts/debug_census.py` | Diagnostic: verbosely tests the census-table parser against the 2015/2017 Caltrans workbooks. Useful only when a census file fails to parse. | No |
| `scripts/pems_bulk_dl.py` | Experimental: bulk-downloads PeMS Clearinghouse files (e.g. `station_aadt`) for all districts using the `PeMSHandler` class from `pems/`. Its output is not consumed by the other scripts. | No |

The repository ships with data already downloaded and processed for eight
stations across three project folders (Districts 4 and 7), including their
generated `output/comparison_table.csv` files. You only need to run the
pipeline again when adding stations, extending the year range, or repairing
files.

---

## Installation

These steps assume no prior experience with git or Python environments.
Python 3.9 or newer is required.

### 1. Get the code

```bash
git clone <repository-url>
cd "AADT Comparisons"
```

(If you do not have git, you can also download the repository as a ZIP from
GitHub and extract it.)

### 2. Create and activate a virtual environment

A virtual environment keeps this project's packages separate from the rest of
your system.

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

You must activate the environment (`source .venv/bin/activate` or the Windows
equivalent) in every new terminal session before running the scripts.

### 3. Install dependencies

```bash
pip install -r pems/requirements.txt
```

The scripts in `scripts/` require the following packages; if any of them is
missing after installing from the requirements file, install it individually
with `pip install <name>`:

- `pandas` — data handling in every script
- `python-dotenv` — reads credentials/paths from the `.env` file
- `mechanize` — browser emulation used by `download_pems_annual.py` to log
  into PeMS
- `openpyxl` — required by pandas to read the `.xlsx` census workbooks

### 4. Create the `.env` file

The scripts read credentials and paths from a file named `.env`. Create it in
the repository root (a plain text file named exactly `.env`) with the
following contents:

```ini
# Required for downloading and comparing data
PEMS_USERNAME=your_pems_account_email
PEMS_PASSWORD=your_pems_account_password
ROOT_DATA=/absolute/path/to/AADT Comparisons/data

# Optional — only needed for mapping-related work, not for the pipeline below
PEMS_SAVE_PATH=
PEMS_DATA_PATH=
ORS_API_KEY=
```

Only `PEMS_USERNAME`, `PEMS_PASSWORD`, and `ROOT_DATA` are strictly necessary
to download data and build comparison tables. `ROOT_DATA` should be the
absolute path to the `data/` folder inside this repository. The remaining
variables can be left blank unless you are doing mapping (`ORS_API_KEY` is an
OpenRouteService key).

A PeMS account is free but must be registered at
<https://pems.dot.ca.gov> before the download scripts will work.

**Security note:** `download_pems_annual.py` disables SSL certificate
verification when talking to PeMS, and prints a warning to this effect. Do
not reuse a password from any other site for your PeMS account. Never commit
the `.env` file to git; add `.env` to `.gitignore` if it is not already
there.

---

## Data directory

`ROOT_DATA` (normally `<repo>/data`) is walked recursively by both pipeline
scripts. Its structure:

```
data/
├── ALL_CENSUS_STATIONS.tsv          # census station metadata
├── CT_CENSUS_AADT/                  # one Caltrans census workbook per year
│   ├── 2013_aadt_xlsx.xlsx
│   ├── ...
│   └── 2024-traffic-volumes-ca-a11y.xlsx
├── 400000680_D4/                    # a "project" folder; _D4 = District 4
│   ├── 400981/                      # a station folder (numeric PeMS station ID)
│   │   ├── aadt/                    #   400981_2013_aadt.txt ... 400981_2024_aadt.txt
│   │   ├── flow/                    #   400981_2013_flow.txt ... 400981_2024_flow.txt
│   │   └── output/                  #   comparison_table.csv
│   ├── 402398/
│   └── 404534/
├── 418000244_D4/
└── 715000075_D7/
```

Conventions the scripts rely on:

- **Project folders** sit directly under `ROOT_DATA` and must end in
  `_D<district number>` (e.g. `_D4`). The district number is parsed from this
  suffix and used to filter the Caltrans census table.
- **Station folders** sit directly inside a project folder and must be named
  with only the numeric PeMS station ID. Both pipeline scripts identify
  stations by this convention: numeric folder name, exactly two levels below
  `ROOT_DATA`.
- Folders named `scrapped` and the `CT_CENSUS_AADT` folder are skipped during
  the walk.
- The `aadt/`, `flow/`, and `output/` subfolders are created by the scripts;
  you only need to create the empty station folder itself when adding a new
  station.
- Some older station folders (e.g. `418000244_D4/429041`) also contain
  combined `aadt_text.csv` / `flow_text.csv` files from an earlier download
  format. `aadt_compare.py` uses these only as a fallback when no per-year
  `.txt` files exist; they can otherwise be ignored.

### Census inputs

No script downloads the census inputs; they are committed to the repository.
To add a new year:

- `CT_CENSUS_AADT/` — download the yearly Traffic Volumes (AADT) workbook
  from the Caltrans Traffic Census Program
  (<https://dot.ca.gov/programs/traffic-operations/census>) and save it into
  this folder. `.xlsx` and `.csv` are supported. The four-digit year must
  appear somewhere in the filename — that is how `aadt_compare.py` matches a
  file to a year. Caltrans changes the filename pattern from year to year
  (compare `2013_aadt_xlsx.xlsx` to `2024-traffic-volumes-ca-a11y.xlsx`);
  only the year matters.
- `ALL_CENSUS_STATIONS.tsv` — tab-separated list of census stations with at
  least the columns `ID`, `Fwy`, `CA PM`, `District`, `Name`, `Type`. Used by
  `get_census_stations.py` and as a metadata fallback by `aadt_compare.py`
  when a station's PeMS files contain no usable header.
- `ALL_CENSUS_AADT.tsv` is present in `data/` but is not read by any of the
  scripts documented here.

---

## Workflow

Order matters. Run everything **from the `scripts/` directory** with the
virtual environment activated — several scripts resolve paths relative to the
working directory (`debug_census.py` hardcodes `../data/CT_CENSUS_AADT`, and
`pems_bulk_dl.py` locates the `pems/` package via the parent of the working
directory), so running them from elsewhere will fail.

```bash
cd scripts
```

### Step 0 (optional): choose stations — `get_census_stations.py`

Given one downloaded AADT export, this utility prints the five census
stations closest to it (same freeway and district, ranked by postmile
difference). Use it to decide which station folders to add under `data/`.

Caveats:

- The input file path is hardcoded near the top
  (`.../418000244_D4/401318/aadt/aadt_text.csv`). Edit `aadt_path` to point
  at an existing export for the station you are interested in. Note that most
  stations only have per-year files (`<station>_<year>_aadt.txt`), not a
  combined `aadt_text.csv`, so point it at one of those.
- The script assumes `ROOT_DATA` is already defined in the session (it was
  extracted from a notebook). If you run it as a standalone file and get a
  `NameError` on `ROOT_DATA`, add these lines at the top:

  ```python
  import os
  from dotenv import load_dotenv
  load_dotenv()
  ROOT_DATA = os.getenv("ROOT_DATA")
  ```

### Step 1: create station folders

For every new station, create an empty folder named with its station ID
inside the appropriate `<project>_D<district>` folder under `data/`. The
download script creates the `aadt/` and `flow/` subfolders automatically.

### Step 2: download PeMS data — `download_pems_annual.py`

```bash
python download_pems_annual.py
```

What it does:

- Logs into PeMS with the credentials from `.env`.
- Walks `ROOT_DATA`, finds every station folder, and downloads two text files
  per year from 2013 to 2024:
  - `aadt/<station>_<year>_aadt.txt` — monthly AADT report
  - `flow/<station>_<year>_flow.txt` — monthly total flow report
- Sleeps 2 seconds between requests to avoid hammering the server. A full
  station (12 years × 2 files) takes about a minute.

Caveats:

- **`STATION_FILTER`** near the top of the file currently restricts
  processing to five specific station IDs
  (`766658, 410756, 429041, 404534, 774958`). Set it to an empty list (`[]`)
  to process every station folder, or edit the list to target the stations
  you added.
- Re-running is safe and cheap: files that already contain a valid data table
  are skipped. Files that are missing, empty, or contain an HTML error page
  from a previous failed attempt are re-downloaded automatically. This makes
  the script the standard way to repair partial downloads.
- `START_YEAR` / `END_YEAR` (2013 / 2024) are set at the top of the file and
  must match the same constants in `aadt_compare.py` if you change them.

### Step 3: build comparison tables — `aadt_compare.py`

```bash
python aadt_compare.py
```

What it does, per station:

1. Reads station metadata (freeway and postmile) from the downloaded AADT
   files. If those contain no data, it falls back to
   `ALL_CENSUS_STATIONS.tsv`, and finally to the `MANUAL_META` dictionary at
   the top of the script, where you can hardcode
   `{'station_id': {'fwy': 'I80-E', 'ca_pm': 11.4}}` entries as a last
   resort.
2. Collects monthly PeMS AADT values (`Arithmetic Mean` column, used as-is).
3. Collects monthly flow totals (`Flow (Veh/Month)`) and converts each to an
   average daily value by dividing by the days in that month. If only daily
   flow files are present (`Flow (Veh/Day)`), it averages the daily values
   per month instead.
4. For each year, looks up the Caltrans census AADT: it filters the census
   table to the station's district and route, picks the row with the closest
   postmile, and takes the `AHEAD AADT` value if the station postmile is at
   or past the row's postmile, otherwise `BACK AADT` (falling back to the
   other if the preferred one is empty). This single yearly value is repeated
   on all 12 monthly rows.
5. Writes `<station>/output/comparison_table.csv` (144 rows: every month
   2013-01 through 2024-12) and prints the rows that contain data plus a
   per-year coverage summary (`P`/`F`/`C` = months with PeMS / Flow / Census
   data).

Caveats:

- Must be run **after** Step 2 and after the census workbook for each year of
  interest is in `CT_CENSUS_AADT/`. Missing inputs do not stop the run; they
  produce `No data` cells and explanatory notes in the console output.
- Some census workbooks (e.g. 2015, 2016) ship without a header row. The
  script detects this and assigns the standard 14-column layout
  automatically. If a census year is reported as "no usable table" in the
  console, use `debug_census.py` to investigate.
- Console notes such as "HTML page, not data" mean a downloaded PeMS file
  contains an error page instead of data — re-run Step 2 to repair it.
- The script processes every station folder it finds (there is no
  `STATION_FILTER` here), so existing `comparison_table.csv` files are
  regenerated on each run.

---

## Diagnostic and experimental scripts

### `debug_census.py`

Runs the same census-table parsing logic as `aadt_compare.py` against the
2015 and 2017 workbooks, printing each step (raw shape, normalized header
rows, which sheet matched). Use it when `aadt_compare.py` cannot parse a
census file, and adapt the year filter in `main()` to the file you are
debugging.

Caveat: this script does **not** read `.env`. It uses the hardcoded relative
path `../data/CT_CENSUS_AADT`, which resolves correctly only when run from
the `scripts/` directory.

### `pems_bulk_dl.py`

Experimental bulk downloader for PeMS Clearinghouse products. It is not part
of the comparison pipeline and none of its output is consumed by the other
scripts. It uses the `PeMSHandler` class from the `pems/` package (see
`pems/README.md` for details on that package), logs in with the same `.env`
credentials, and (as currently configured) downloads `station_aadt` files
for all 12 districts, 2020–2026. Commented-out blocks show how to list
available file types or download station metadata instead.

Caveat: the script finds the `pems/` package by adding the parent of the
current working directory to the import path, so it must be run from the
`scripts/` directory.

---

## Quick reference: full run from scratch

```bash
# one-time setup
git clone <repository-url> && cd "AADT Comparisons"
python3 -m venv .venv && source .venv/bin/activate
pip install -r pems/requirements.txt
# create .env in the repo root (PEMS_USERNAME, PEMS_PASSWORD, ROOT_DATA)

# adding/refreshing stations
# 1. create empty station-ID folders under data/<project>_D<district>/
# 2. edit STATION_FILTER in scripts/download_pems_annual.py ([] = all stations)
cd scripts
python download_pems_annual.py   # downloads aadt/ and flow/ files per station
python aadt_compare.py           # writes <station>/output/comparison_table.csv
```
