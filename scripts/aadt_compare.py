#!/usr/bin/env python3
"""
aadt_compare.py

Builds one MONTHLY-resolution AADT comparison table per station,
comparing three sources:

  1. AADT from PeMS        -> aadt/{station}_{year}_aadt.txt
                              (tab-separated; one row per month; the monthly
                              AADT estimate is taken from the
                              'Arithmetic Mean' column, used as-is.)

  2. AADT from FLOW        -> flow/{station}_{year}_flow.txt
                              (tab-separated; one row per month with a
                              MONTHLY total in 'Flow (Veh/Month)'.
                              Monthly average daily traffic =
                              monthly total / days in that month.)

  3. AADT from Caltrans    -> CT_CENSUS_AADT/ (one .csv or .xlsx per year;
                              read dynamically and matches by District + Route
                              and closest Postmile).
                              This is a YEARLY value, repeated on all
                              12 monthly rows of that year.

Rows = every month of every year, 2013-01 .. 2024-12 (labelled 'MM/YYYY').
Missing sources are shown as "No data".
Output: <project>/<station>/output/comparison_table.csv
"""

import os
import re
import calendar
import pandas as pd
from pathlib import Path

# ---------------------------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------------------------
ROOT_DATA = '/Users/erb/VAULT_LOCAL/Research/CERCET/notes/AADT Comparisons/data'
CENSUS_ROOT = os.path.join(ROOT_DATA, 'CT_CENSUS_AADT')

START_YEAR = 2013
END_YEAR = 2024

# Manual overrides for station metadata if PeMS files contain no data
# format: { 'station_id': {'fwy': 'I80-E', 'ca_pm': 11.4} }
MANUAL_META = {}

# Column names (verified against actual data samples)
PEMS_DATE_COL = 'Starting Month'      # '01/01/2013 00:00:00'
PEMS_AADT_COL = 'Arithmetic Mean'     # monthly AADT estimate
FLOW_DATE_COL = 'Month'               # '01/01/2013' (always day=01)
FLOW_VALUE_COL = 'Flow (Veh/Month)'   # monthly total, e.g. '1,521,283.0'

# Normalized candidate column names for census table matching
CENSUS_PM_CANDIDATES = ['PM', 'POSTMILE', 'POST MILE', 'POSTMILE (MI)', 'POSTMILE(MI)']
CENSUS_DIST_CANDIDATES = ['DIST', 'DISTRICT', 'DISTRICT NUMBER']
CENSUS_ROUTE_CANDIDATES = ['ROUTE', 'RTE', 'ROUTE NUMBER']
CENSUS_BACK_CANDIDATES = ['BACK AADT', 'BK AADT', 'AADT BACK', 'BACKAADT']
CENSUS_AHEAD_CANDIDATES = ['AHEAD AADT', 'AHD AADT', 'AADT AHEAD', 'AHEADAADT']

# Small cache so files are only read once
_FILE_CACHE = {}


# ---------------------------------------------------------------------------
# GENERIC HELPERS
# ---------------------------------------------------------------------------
def to_number(series):
    """Robust conversion of series to float. Handles commas, letter prefixes/suffixes, etc."""
    if series is None:
        return None
    # Replace anything that is not a digit, dot, or minus sign
    cleaned = series.astype(str).str.replace(r'[^0-9.\-]', '', regex=True)
    return pd.to_numeric(cleaned, errors='coerce')


def normalize_col_name(name):
    """Normalize a string column header: lowercase/uppercase, replace newlines/underscores with space, strip."""
    if name is None or pd.isna(name):
        return ""
    if not isinstance(name, str):
        name = str(name)
    s = re.sub(r'[\s_\-]+', ' ', name)
    return s.strip().upper()


# Known first-column headers of PeMS table exports
TABLE_MARKERS = ('Starting Month', 'Month', 'Day')

# Previews already printed (dedupe repeated identical messages)
_PREVIEWS_SHOWN = set()


def preview_file_message(lines):
    """Extract a human-readable summary of a file that contains no data
    table - e.g. the text of an HTML error page PeMS returned."""
    text = ''.join(lines[:80])
    if '<html' in text.lower() or '<!doctype' in text.lower():
        m = re.search(r'<title[^>]*>(.*?)</title>', text, re.I | re.S)
        title = m.group(1).strip() if m else ''
        body = re.sub(r'(?is)<(script|style).*?</\1>', ' ', text)
        body = re.sub(r'(?s)<[^>]+>', ' ', body)
        body = re.sub(r'\s+', ' ', body).strip()
        msg = (title + ' - ' if title else '') + body
        return 'HTML page, not data: ' + (msg[:200] if msg else '<empty page>')
    preview = next((l.strip() for l in lines if l.strip()), '<empty file>')
    return preview[:150]


def read_table(path):
    """Read a PeMS .txt export robustly.

    Normal exports are a header row followed by data rows (tab-separated),
    but no-data/error responses contain prose lines (and sometimes a report
    preamble in front of the real table), which breaks a naive parse.
    Strategy: locate the real header line first, pick tab vs comma from it,
    then parse from there. If no header line exists, report what the file
    actually contains instead of failing.
    """
    path = str(path)
    if path in _FILE_CACHE:
        return _FILE_CACHE[path]
    df = None
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as fh:
            lines = fh.readlines()

        header_idx = None
        for i, line in enumerate(lines[:50]):   # header should be near the top
            s = line.strip()
            if s.startswith(TABLE_MARKERS) and ('\t' in line or ',' in line):
                header_idx = i
                break

        if header_idx is None:
            preview = preview_file_message(lines)
            print(f'    Note: no table header found in {path}')
            if preview not in _PREVIEWS_SHOWN:
                _PREVIEWS_SHOWN.add(preview)
                print(f'          content says: {preview}')
            else:
                print('          (same content message as previous file)')
        else:
            sep = '\t' if '\t' in lines[header_idx] else ','
            df = pd.read_csv(path, sep=sep, skiprows=header_idx)
            df.columns = [str(c).strip() for c in df.columns]
    except Exception as exc:
        print(f'    Warning: could not read {path}: {exc}')
        df = None
    _FILE_CACHE[path] = df
    return df


def _pick_col(df, candidates):
    """Return the first candidate that is an actual column name, else None."""
    for c in candidates:
        if c in df.columns:
            return c
    return None


def parse_route_number(fwy):
    """'I80-E' -> 80 ; 'SR24-W' -> 24 ; returns None if no digits found."""
    m = re.search(r'(\d+)', str(fwy))
    return int(m.group(1)) if m else None


def parse_district(folder_name):
    """'418000244_D4' -> 4 ; '715000075_D7' -> 7."""
    m = re.search(r'_D(\d+)', str(folder_name))
    return int(m.group(1)) if m else None


def days_in_month(year, month):
    return calendar.monthrange(year, month)[1]


def collect_source_frames(station_root, subfolder, per_year_pattern,
                          combined_name):
    """Return a list of dataframes: every per-year file that exists, or the
    single combined fallback file if no per-year files are present."""
    station_root = Path(station_root)
    frames = []
    for year in range(START_YEAR, END_YEAR + 1):
        path = station_root / subfolder / per_year_pattern.format(year=year)
        if path.exists():
            df = read_table(path)
            if df is not None:
                frames.append(df.copy())
    if not frames:
        combined = station_root / subfolder / combined_name
        if combined.exists():
            df = read_table(combined)
            if df is not None:
                frames.append(df.copy())
    return frames


# ---------------------------------------------------------------------------
# FALLBACK METADATA LOOKUP IN ALL_CENSUS_STATIONS.tsv
# ---------------------------------------------------------------------------
def station_metadata_fallback(station_id):
    path = os.path.join(ROOT_DATA, 'ALL_CENSUS_STATIONS.tsv')
    if not os.path.exists(path):
        return None
    try:
        df = pd.read_csv(path, sep='\t')
        df.columns = [str(c).strip() for c in df.columns]
        if 'ID' in df.columns:
            match = df[to_number(df['ID']) == int(station_id)]
            if not match.empty:
                fwy = match['Fwy'].dropna().iloc[0] if 'Fwy' in df.columns and match['Fwy'].notna().any() else None
                ca_pm_vals = to_number(match['CA PM']) if 'CA PM' in df.columns else pd.Series()
                ca_pm = float(ca_pm_vals.dropna().iloc[0]) if len(ca_pm_vals.dropna()) else None
                if fwy is not None or ca_pm is not None:
                    return {'fwy': fwy, 'ca_pm': ca_pm}
    except Exception as exc:
        print(f"    Note: fallback lookup failed in ALL_CENSUS_STATIONS.tsv: {exc}")
    return None


# ---------------------------------------------------------------------------
# STATION METADATA (Fwy, CA PM)
# ---------------------------------------------------------------------------
def station_metadata(station_root, station_id):
    # 1. Try MANUAL_META override first
    if str(station_id) in MANUAL_META:
        print(f"    Note: using MANUAL_META override for station {station_id}")
        return MANUAL_META[str(station_id)]

    # 2. Try standard PeMS files
    station_root = Path(station_root)
    candidates = [station_root / 'aadt' / f'{station_id}_{y}_aadt.txt'
                  for y in range(START_YEAR, END_YEAR + 1)]
    candidates.append(station_root / 'aadt' / 'aadt_text.csv')

    for path in candidates:
        if not path.exists():
            continue
        df = read_table(path)
        if df is None or 'Fwy' not in df.columns or 'CA PM' not in df.columns:
            continue
        fwy = df['Fwy'].dropna().iloc[0] if df['Fwy'].notna().any() else None
        ca_pm_vals = to_number(df['CA PM']).dropna()
        ca_pm = float(ca_pm_vals.iloc[0]) if len(ca_pm_vals) else None
        if fwy is None or ca_pm is None:
            continue   # header exists but no data rows -> try the next year
        return {'fwy': fwy, 'ca_pm': ca_pm}

    # 3. Try fallback TSV lookup
    fallback = station_metadata_fallback(station_id)
    if fallback:
        print(f"    Note: resolved metadata via ALL_CENSUS_STATIONS.tsv fallback for station {station_id}")
        return fallback

    return {'fwy': None, 'ca_pm': None}


# ---------------------------------------------------------------------------
# SOURCE 1: monthly AADT directly from PeMS
# ---------------------------------------------------------------------------
def pems_monthly_aadt(station_root, station_id):
    result = {}
    frames = collect_source_frames(
        station_root, 'aadt',
        f'{station_id}_{{year}}_aadt.txt', 'aadt_text.csv')

    for df in frames:
        if PEMS_AADT_COL not in df.columns or PEMS_DATE_COL not in df.columns:
            continue
        dates = pd.to_datetime(df[PEMS_DATE_COL],
                               format='%m/%d/%Y %H:%M:%S', errors='coerce')
        vals = to_number(df[PEMS_AADT_COL])
        for dt, val in zip(dates, vals):
            if pd.notna(dt) and pd.notna(val):
                result[(int(dt.year), int(dt.month))] = float(val)
    return result


# ---------------------------------------------------------------------------
# SOURCE 2: monthly average daily traffic calculated from FLOW
# ---------------------------------------------------------------------------
def flow_monthly_aadt(station_root, station_id):
    result = {}
    frames = collect_source_frames(
        station_root, 'flow',
        f'{station_id}_{{year}}_flow.txt', 'flow_text.csv')

    for df in frames:
        if FLOW_DATE_COL in df.columns and FLOW_VALUE_COL in df.columns:
            date_col, val_col, is_monthly = FLOW_DATE_COL, FLOW_VALUE_COL, True
        elif 'Day' in df.columns and 'Flow (Veh/Day)' in df.columns:
            date_col, val_col, is_monthly = 'Day', 'Flow (Veh/Day)', False
        else:
            continue

        dates = pd.to_datetime(df[date_col], format='%m/%d/%Y', errors='coerce')
        vals = to_number(df[val_col])

        if is_monthly:
            for dt, val in zip(dates, vals):
                if pd.notna(dt) and pd.notna(val):
                    y, mth = int(dt.year), int(dt.month)
                    result[(y, mth)] = float(val) / days_in_month(y, mth)
        else:
            tmp = pd.DataFrame({'y': dates.dt.year, 'm': dates.dt.month,
                                'v': vals}).dropna()
            for (y, mth), grp in tmp.groupby(['y', 'm']):
                result[(int(y), int(mth))] = float(grp['v'].mean())
    return result


# ---------------------------------------------------------------------------
# SOURCE 3: Caltrans census AADT table processing & loader
# ---------------------------------------------------------------------------
def process_census_dataframe(df_raw):
    """Promotes header row or assigns standard Caltrans census columns if header-less."""
    if df_raw is None or df_raw.empty:
        return None

    # Look for a header row in the first 20 rows containing a Postmile candidate
    header_row_idx = None
    for i in range(min(len(df_raw), 20)):
        row_vals = [normalize_col_name(v) for v in df_raw.iloc[i].tolist()]
        if any(m in row_vals for m in CENSUS_PM_CANDIDATES):
            header_row_idx = i
            break

    if header_row_idx is not None:
        # Preamble exists or standard table: promote and normalize header names
        cols = [normalize_col_name(c) for c in df_raw.iloc[header_row_idx].tolist()]
        cols = [c if c else f'COL_{idx}' for idx, c in enumerate(cols)]
        df_clean = df_raw.iloc[header_row_idx + 1:].copy()
        df_clean.columns = cols
        df_clean = df_clean.reset_index(drop=True)
        return df_clean
    else:
        # No header found: check if it's a header-less 14-column Caltrans table (e.g. 2015, 2016)
        if df_raw.shape[1] >= 14:
            standard_cols = [
                'DISTRICT', 'RTE', 'RTE SFX', 'CNTY', 'PM PFX', 'PM', 'PM SFX',
                'DESCRIPTION', 'BACK PEAK HOUR', 'BACK PEAK MADT', 'BACK AADT',
                'AHEAD PEAK HOUR', 'AHEAD PEAK MADT', 'AHEAD AADT'
            ]
            cols = standard_cols + [f'COL_{idx}' for idx in range(len(standard_cols), df_raw.shape[1])]
            df_clean = df_raw.copy()
            df_clean.columns = cols
            return df_clean

    return None


def read_census_csv_with_header_check(path):
    """Read a CSV with header=None and process."""
    try:
        df_raw = pd.read_csv(path, header=None, encoding='utf-8', errors='replace')
        return process_census_dataframe(df_raw)
    except Exception:
        return None


def load_census_year(year):
    """Return census dataframe for a year (cached), or None."""
    if year in _FILE_CACHE:
        return _FILE_CACHE[year]
    df = None
    fail_reason = 'no file found'
    if os.path.isdir(CENSUS_ROOT):
        for fname in sorted(os.listdir(CENSUS_ROOT)):
            if str(year) not in fname:
                continue
            path = os.path.join(CENSUS_ROOT, fname)
            try:
                if fname.lower().endswith('.csv'):
                    cand = read_census_csv_with_header_check(path)
                    if cand is not None:
                        df = cand
                        break
                    fail_reason = f'{fname}: no Postmile column found'
                elif fname.lower().endswith(('.xlsx', '.xls')):
                    xls = pd.ExcelFile(path)
                    # scan sheets in standard sequential order (fails non-table preface sheets automatically)
                    order = list(range(len(xls.sheet_names)))
                    for si in order:
                        try:
                            df_raw = pd.read_excel(xls, sheet_name=si, header=None)
                            cand = process_census_dataframe(df_raw)
                        except Exception:
                            continue
                        if cand is not None:
                            df = cand
                            if si not in (0, 1):
                                print(f'    Note: census {year}: table found '
                                      f'on sheet {si} ("{xls.sheet_names[si]}")')
                            break
                    if df is not None:
                        break
                    fail_reason = (f'{fname}: no Postmile column on any of '
                                   f'{len(xls.sheet_names)} sheet(s)')
            except Exception as exc:
                fail_reason = f'{fname}: {exc}'
    if df is None:
        print(f'    Note: census {year}: no usable table ({fail_reason})')
    _FILE_CACHE[year] = df
    return df

def census_aadt_for_year(year, ca_pm, route, district):
    if ca_pm is None:
        return None

    df = load_census_year(year)
    if df is None:
        return None

    pm_col = _pick_col(df, CENSUS_PM_CANDIDATES)
    if pm_col is None:
        return None

    back_col = _pick_col(df, CENSUS_BACK_CANDIDATES)
    ahead_col = _pick_col(df, CENSUS_AHEAD_CANDIDATES)
    dist_col = _pick_col(df, CENSUS_DIST_CANDIDATES)
    route_col = _pick_col(df, CENSUS_ROUTE_CANDIDATES)

    df = df.copy()

    # Robust numeric Postmile extraction (handles "15.921,R", "16.45", etc.)
    def extract_numeric_pm(val):
        if pd.isna(val):
            return None
        m = re.search(r'([0-9.]+)', str(val))
        return float(m.group(1)) if m else None

    df['__pm'] = df[pm_col].apply(extract_numeric_pm)
    df['__back'] = to_number(df[back_col]) if back_col else float('nan')
    df['__ahead'] = to_number(df[ahead_col]) if ahead_col else float('nan')

    df = df.dropna(subset=['__pm'])

    # Filter to same District + Route (same roadway)
    if district is not None and dist_col:
        df = df[to_number(df[dist_col]) == district]
    if route is not None and route_col:
        df = df[df[route_col].apply(parse_route_number) == route]

    if df.empty:
        return None

    # Choose closest Postmile on the same roadway
    idx = (df['__pm'] - ca_pm).abs().idxmin()
    row = df.loc[idx]

    # Ahead vs Back logic (unchanged)
    primary = row['__ahead'] if ca_pm >= row['__pm'] else row['__back']
    secondary = row['__back'] if ca_pm >= row['__pm'] else row['__ahead']

    for val in (primary, secondary):
        if pd.notna(val):
            return float(val)
    return None

# ---------------------------------------------------------------------------
# BUILD ONE MONTHLY COMPARISON TABLE PER STATION
# ---------------------------------------------------------------------------
def compare_station(station_root, station_id):
    station_root = Path(station_root)
    project_folder = station_root.parent.name

    meta = station_metadata(station_root, station_id)
    route = parse_route_number(meta['fwy'])
    district = parse_district(project_folder)
    ca_pm = meta['ca_pm']
    print(f'    meta: Fwy={meta["fwy"]}  CA PM={ca_pm}  Route={route}  Dist={district}')

    pems = pems_monthly_aadt(station_root, station_id)
    flow = flow_monthly_aadt(station_root, station_id)

    # Census is yearly: compute one value per year, reuse for all 12 months
    census = {y: census_aadt_for_year(y, ca_pm, route, district)
          for y in range(START_YEAR, END_YEAR + 1)}

    rows = []
    for year in range(START_YEAR, END_YEAR + 1):
        for month in range(1, 13):
            p = pems.get((year, month))
            f = flow.get((year, month))
            c = census.get(year)
            rows.append({
                'Month': f'{month:02d}/{year}',
                'AADT_PeMS': round(p, 1) if p is not None else 'No data',
                'AADT_FLOW': round(f, 1) if f is not None else 'No data',
                'AADT_Caltrans': round(c, 1) if c is not None else 'No data',
            })

    out_df = pd.DataFrame(rows)
    out_dir = station_root / 'output'
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / 'comparison_table.csv'
    out_df.to_csv(out_file, index=False)

    # Show only the months that actually contain data (full file has all)
    data_cols = ['AADT_PeMS', 'AADT_FLOW', 'AADT_Caltrans']
    informative = out_df[(out_df[data_cols] != 'No data').any(axis=1)]
    with pd.option_context('display.max_rows', 200, 'display.width', 100):
        if informative.empty:
            print('    (no data from any source for this station)')
        else:
            print(informative.to_string(index=False))

    # Compact per-year coverage summary: P/F/C = months with data per source
    cov = []
    for year in range(START_YEAR, END_YEAR + 1):
        yr = out_df[out_df['Month'].str.endswith(f'/{year}')]
        cov.append(f"{year}:"
                   f"P{(yr['AADT_PeMS'] != 'No data').sum()}"
                   f"F{(yr['AADT_FLOW'] != 'No data').sum()}"
                   f"C{(yr['AADT_Caltrans'] != 'No data').sum()}")
    print(f'    coverage ({len(out_df)} rows total): ' + '  '.join(cov))
    print(f'    Saved: {out_file}')


# ---------------------------------------------------------------------------
# RECURSIVE WALK
# ---------------------------------------------------------------------------
def rwalk(path):
    path_abs = os.path.abspath(path)
    for root, subdirs, files in os.walk(path):
        if 'scrapped' in root or 'CT_CENSUS_AADT' in root:
            subdirs[:] = []      # don't descend into excluded folders
            continue

        folder_name = os.path.basename(root)
        parent_abs = os.path.abspath(os.path.dirname(root))
        grandparent_abs = os.path.abspath(os.path.dirname(parent_abs))

        # station folder = purely numeric name, exactly one level inside ROOT_DATA
        if (folder_name.isdigit()
                and grandparent_abs == path_abs
                and parent_abs != path_abs):
            print()
            print(f'=== STATION {folder_name}  ({root}) ===')
            try:
                compare_station(root, folder_name)
            except Exception as exc:
                print(f'    ERROR for station {folder_name}: {exc}')


# ---------------------------------------------------------------------------
def main():
    print('Building monthly comparison tables '
          f'({START_YEAR}-01 .. {END_YEAR}-12)...')
    rwalk(ROOT_DATA)
    print('\nDone. See <station>/output/comparison_table.csv for each station.')


if __name__ == '__main__':
    main()
