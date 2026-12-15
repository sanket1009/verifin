"""Download the SEC Financial Statement Data Sets, one folder per quarter.

Every quarter from 2020 Q1 to 2026 Q3 goes into data/raw/<quarter>/ (for
example data/raw/2024q3/) with its sub, num, tag and pre files. A quarter
that already has a folder is skipped, so the script can be rerun safely
after an interruption.

Run from the project root:
    uv run python scripts/download_sec.py
"""

import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

RAW_DIR = Path("data/raw")
URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{quarter}.zip"
USER_AGENT = "Sanket Bhusnoor sanket1054@gmail.com"
FIRST_YEAR = 2020
LAST_QUARTER = "2026q3"
EXPECTED_FILES = ("sub.txt", "num.txt", "tag.txt", "pre.txt")
PAUSE_SECONDS = 1

QUARTERS = [
    f"{year}q{q}"
    for year in range(FIRST_YEAR, int(LAST_QUARTER[:4]) + 1)
    for q in range(1, 5)
    if f"{year}q{q}" <= LAST_QUARTER
]


def download_quarter(quarter: str) -> None:
    """Download one quarter's zip, unzip it into a staging folder, then publish it.

    The files are unzipped into data/raw/<quarter>.partial/ first and renamed to
    data/raw/<quarter>/ only when all four files are there, so an interrupted run
    never leaves a half-filled quarter folder that the next run would skip.
    """
    zip_path = RAW_DIR / f"{quarter}.zip"
    partial_dir = RAW_DIR / f"{quarter}.partial"
    final_dir = RAW_DIR / quarter

    shutil.rmtree(partial_dir, ignore_errors=True)

    request = urllib.request.Request(
        URL.format(quarter=quarter), headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request) as response, open(zip_path, "wb") as zip_file:
        shutil.copyfileobj(response, zip_file)

    with zipfile.ZipFile(zip_path) as archive:
        archive.extractall(partial_dir)

    missing = [name for name in EXPECTED_FILES if not (partial_dir / name).exists()]
    if missing:
        raise RuntimeError(f"{quarter}: zip is missing {missing}")

    partial_dir.rename(final_dir)
    zip_path.unlink()


for quarter in QUARTERS:
    if (RAW_DIR / quarter).exists():
        print(f"{quarter}: already there, skipped")
        continue
    print(f"{quarter}: downloading...")
    download_quarter(quarter)
    size_mb = sum(f.stat().st_size for f in (RAW_DIR / quarter).iterdir()) / 1_000_000
    print(f"{quarter}: done, {size_mb:,.0f} MB")
    time.sleep(PAUSE_SECONDS)

print(f"All {len(QUARTERS)} quarters are in {RAW_DIR}")
