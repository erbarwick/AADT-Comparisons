#!/usr/bin/env python3
"""
Self-contained script that walks the data directory tree, creates missing
subfolders, and downloads PeMS AADT and Flow text files year-by-year
(2013-2024 by default) for each station folder found.

Re-runs are cheap/idempotent:
  - files that already exist AND contain a real PeMS data table are skipped
  - files that are missing, empty, or contain an HTML error page from a
    previous failed download are re-fetched automatically
  - set STATION_FILTER to repair only specific stations, e.g. ['766658']

Usage:
  1. Set EMAIL and PASSWORD below.
  2. Adjust ROOT_DATA, START_YEAR, END_YEAR if needed.
  3. Run: python download_pems_annual.py
"""
from dotenv import load_dotenv
# ------------------------------------------------------------------
# CONFIGURATION
# ------------------------------------------------------------------
# PeMS credentials
load_dotenv()
print("NOTE: This program will be accessing the PeMS site via http, which is unencrypted. Please make sure you do not use a password that you share with other sites.")
EMAIL = os.getenv("PEMS_USERNAME")
PASSWORD= os.getenv("PEMS_PASSWORD")

# Root directory to start recursive walk (your project folder)
ROOT_DATA = os.getenv("ROOT_DATA")

START_YEAR = 2013
END_YEAR = 2024

# Optional: only process these station IDs (strings). Empty list = all.
STATION_FILTER = ['766658', '410756', '429041', '404534', '774958']

# ------------------------------------------------------------------
# EMBEDDED SETTINGS
# ------------------------------------------------------------------
BASE_URL = "https://pems.dot.ca.gov"

# Known first-column headers of PeMS table exports
TABLE_MARKERS = ('Starting Month', 'Month', 'Day')

# ------------------------------------------------------------------
# IMPORTS
# ------------------------------------------------------------------
import ssl
ssl._create_default_https_context = ssl._create_unverified_context
ssl.create_default_context = ssl._create_unverified_context

import os
import time
import calendar
import datetime
import urllib.parse

import mechanize
from http.cookiejar import LWPCookieJar

# ------------------------------------------------------------------
# BROWSER / LOGIN (same method as handler.py)
# ------------------------------------------------------------------
def setup_browser():
    browser = mechanize.Browser()
    browser.set_cookiejar(LWPCookieJar())
    browser.set_handle_equiv(True)
    browser.set_handle_referer(True)
    browser.set_handle_robots(False)
    browser.set_handle_redirect(mechanize.HTTPRedirectHandler)
    browser.set_handle_refresh(mechanize._http.HTTPRefreshProcessor(), max_time=30)
    browser.addheaders = [
        ('User-agent',
         'Mozilla/5.0 (X11; U; Linux i686; en-US; rv:1.9.0.1) '
         'Gecko/2008071615 Fedora/3.0.1-1.fc9 Firefox/3.0.1')
    ]
    return browser


def login(browser, email, password):
    browser.open(BASE_URL + "/?dnode=Clearinghouse")
    browser.select_form(nr=0)
    browser.form['username'] = email
    browser.form['password'] = password
    browser.submit()
    return browser


# ------------------------------------------------------------------
# EXISTING-FILE VALIDATION
# ------------------------------------------------------------------
def file_has_data_table(path):
    """True if the file exists and looks like a real PeMS table export.
    Files containing an HTML error page or prose message return False and
    will be re-downloaded."""
    if not os.path.exists(path):
        return False
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as fh:
            for line in fh.readlines()[:50]:
                s = line.strip()
                if s.startswith(TABLE_MARKERS) and '\t' in line:
                    return True
    except Exception:
        pass
    return False


# ------------------------------------------------------------------
# DOWNLOAD FUNCTIONS (year-by-year, raw text preserved)
# ------------------------------------------------------------------
def download_aadt_for_year(browser, station_id, year, out_dir):
    """Download annual AADT text for a single year; save raw bytes."""
    jan_1 = datetime.datetime(year, 1, 1)
    dec_31 = datetime.datetime(year, 12, 31, 23, 59, 59)
    s_time_id = int(calendar.timegm(jan_1.timetuple()))
    e_time_id = int(calendar.timegm(dec_31.timetuple()))

    url = (
        f"{BASE_URL}/?report_form=1&dnode=VDS&content=analysis&"
        f"tab=aadt&export=text&station_id={station_id}"
        f"&s_time_id={s_time_id}&s_time_id_f=01%2F{year}"
        f"&e_time_id={e_time_id}&e_time_id_f=12%2F{year}"
    )
    filename = f"{station_id}_{year}_aadt.txt"
    filepath = os.path.join(out_dir, filename)

    if file_has_data_table(filepath):
        print(f"[{station_id}] AADT {year} already OK - skipping.")
        return True

    print(f"[{station_id}] AADT {year} URL: {url}")
    try:
        response = browser.open(url)
        content = response.read()
        data = content if isinstance(content, bytes) else content.encode('utf-8')
    except Exception as exc:
        print(f"[{station_id}] ERROR fetching AADT {year}: {exc}")
        return False

    with open(filepath, 'wb') as f:
        f.write(data)
    print(f"[{station_id}] AADT {year} saved -> {filepath} ({len(data)} bytes)")
    return True


def download_flow_for_year(browser, station_id, year, out_dir):
    """Download annual flow text for a single year; save raw bytes."""
    jan_1 = datetime.datetime(year, 1, 1, 0, 0, 0)
    dec_31 = datetime.datetime(year, 12, 31, 23, 59, 0)
    s_time_id = int(calendar.timegm(jan_1.timetuple()))
    e_time_id = int(calendar.timegm(dec_31.timetuple()))
    s_fmt = urllib.parse.quote(f"01/01/{year} 00:00")
    e_fmt = urllib.parse.quote(f"12/31/{year} 23:59")

    url = (
        f"{BASE_URL}/?report_form=1&dnode=VDS&content=loops&"
        f"tab=det_timeseries&export=text&station_id={station_id}"
        f"&s_time_id={s_time_id}&s_time_id_f={s_fmt}"
        f"&e_time_id={e_time_id}&e_time_id_f={e_fmt}"
        f"&tod=all&tod_from=0&tod_to=0"
        f"&dow_0=on&dow_1=on&dow_2=on&dow_3=on&dow_4=on&dow_5=on&dow_6=on"
        f"&holidays=on&q=flow&q2=&gn=month"
    )
    filename = f"{station_id}_{year}_flow.txt"
    filepath = os.path.join(out_dir, filename)

    if file_has_data_table(filepath):
        print(f"[{station_id}] Flow {year} already OK - skipping.")
        return True

    print(f"[{station_id}] Flow {year} URL: {url}")
    try:
        response = browser.open(url)
        content = response.read()
        data = content if isinstance(content, bytes) else content.encode('utf-8')
    except Exception as exc:
        print(f"[{station_id}] ERROR fetching Flow {year}: {exc}")
        return False

    with open(filepath, 'wb') as f:
        f.write(data)
    print(f"[{station_id}] Flow {year} saved -> {filepath} ({len(data)} bytes)")
    return True


# ------------------------------------------------------------------
# RECURSIVE WALK
# ------------------------------------------------------------------
def rwalk(browser, path):
    walk = os.walk(path)
    for root, subdirs, files in walk:
        # Skip excluded directories entirely
        if 'scrapped' in root:
            continue
        if 'CT_CENSUS_AADT' in root:
            continue

        # Identify station-level folders: purely numeric folder name,
        # sitting exactly one level below ROOT_DATA (inside a project folder)
        folder_name = os.path.basename(root)
        parent_dir = os.path.dirname(root)
        grandparent_dir = os.path.dirname(parent_dir) if parent_dir else None

        root_abs = os.path.abspath(path)
        parent_abs = os.path.abspath(parent_dir) if parent_dir else None
        grandparent_abs = os.path.abspath(grandparent_dir) if grandparent_dir else None

        is_station = False
        if folder_name.isdigit() and parent_abs is not None:
            if grandparent_abs == root_abs and parent_abs != root_abs:
                is_station = True

        if is_station:
            station_id = folder_name
            if STATION_FILTER and station_id not in STATION_FILTER:
                continue

            print()
            print(f"Now in STATION Directory: {root} (station {station_id})")

            # Ensure subdirectories exist (create if missing)
            aadt_dir = os.path.join(root, 'aadt')
            flow_dir = os.path.join(root, 'flow')
            os.makedirs(aadt_dir, exist_ok=True)
            os.makedirs(flow_dir, exist_ok=True)

            # Download every year from START_YEAR to END_YEAR
            for year in range(START_YEAR, END_YEAR + 1):
                download_aadt_for_year(browser, station_id, year, aadt_dir)
                time.sleep(2)
                download_flow_for_year(browser, station_id, year, flow_dir)
                time.sleep(2)
    return


# ------------------------------------------------------------------
# MAIN
# ------------------------------------------------------------------
def main():
    if EMAIL == "your_email@example.com" or PASSWORD == "your_password":
        raise ValueError(
            "Please set EMAIL and PASSWORD at the top of this script before running."
        )
    if not os.path.exists(ROOT_DATA):
        raise FileNotFoundError(f"ROOT_DATA not found: {ROOT_DATA}")

    browser = setup_browser()
    print("Logging in to PeMS...")
    login(browser, EMAIL, PASSWORD)
    print("Login submitted. Starting recursive download...")
    if STATION_FILTER:
        print(f"(only processing stations: {', '.join(STATION_FILTER)})")

    rwalk(browser, ROOT_DATA)
    print("\nDone. Check station subfolders for downloaded files.")


if __name__ == "__main__":
    main()
