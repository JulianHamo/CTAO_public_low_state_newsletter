"""
newsletter_utils.py

Utility functions for generating monthly newsletters about blazar low states
detected by Fink alerts. The module identifies sources that entered or remained
in a low state during the previous month and compiles a formatted newsletter
ready for email distribution.

Author
------
Julian Hamo  
ICJLab - A2C Group - Université Paris-Saclay
"""


# ============================================================================ #
# Imports
# ============================================================================ #

import logging

import io
import os
import time
import json
import requests
import datetime
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd

from astropy.io import fits
from astropy.time import Time
from fink_utils.photometry.conversion import dc_mag


logger = logging.getLogger(__name__)

# ============================================================================ #
# Constants and Configuration
# ============================================================================ #

APIURL = "https://api.ztf.fink-portal.org/"
FILTER_DICT = {1: "g", 2: "r"}

MONTH_DICT = {
    1: "January", 2: "February", 3: "March", 4: "April",
    5: "May", 6: "June", 7: "July", 8: "August",
    9: "September", 10: "October", 11: "November", 12: "December"
}

__all__ = [
    "load_dataset_with_priority",
    "download_light_curves",
    "find_last_low_state",
    "write_newsletter",
    "save_newsletter",
    "create_storage_directory",
]

# ============================================================================ #
# Helper Functions (Internal Use)
# ============================================================================ #


def _from_month_to_mjd(month: int, year: int = None) -> float:
    """Return the MJD corresponding to the first day of a given month in the current year."""
    if year is None:
        year = datetime.date.today().year
    return Time(f"{year}-{month:02d}-01T00:00:00", format="isot").mjd


def _last_month(month: int) -> int:
    """Return the month number preceding the given one."""
    return (month - 2) % 12 + 1


def _mask_measured_last_month(lightcurve: pd.DataFrame, month: int) -> bool:
    """Mask out only the measurements in the light curve from the previous month."""
    start = _from_month_to_mjd(
        _last_month(month), year = datetime.date.today().year if month == 1 else None
    )
    end = _from_month_to_mjd(month)
    return (lightcurve["i:mjd"] >= start) & (lightcurve["i:mjd"] <= end)


def _check_if_measured_last_month(lightcurve: pd.DataFrame, month: int) -> bool:
    """Check if the light curve contains any measurements from the previous month."""
    return np.any(_mask_measured_last_month(lightcurve, month))


def _check_if_low_state(lightcurve: pd.DataFrame) -> bool:
    """Return True if the blazar is in a low state (both m1 and m2 between 0 and 1)."""
    m1 = lightcurve["d:blazar_stats_instantness_low"].iloc[0]
    m2 = lightcurve["d:blazar_stats_robustness_low"].iloc[0]
    return (0 < m1 <= 1) and (0 < m2 <= 1)


def _find_first_low_state(lightcurve: pd.DataFrame) -> int:
    """
    Find the index of the first observation where the source enters a low state.
    Returns -1 if no such observation exists.
    """
    for i in range(len(lightcurve)):
        if _check_if_low_state(lightcurve.iloc[i:]):
            return i
    return -1


def _get_relevant_data(row: pd.Series) -> tuple:
    """Extract relevant metadata from a dataset row for newsletter entry creation."""
    name = row["3FHL Name"]
    association = row.get("Association 1", "") or "..."
    index_start = int(row["index_low_state_start"])
    pdf = row["pdf"]

    ra, dec = pdf["i:ra"].mean(), pdf["i:dec"].mean()
    date = Time(pdf["i:mjd"].iloc[index_start], format="mjd").to_datetime()
    score = pdf["d:blazar_stats_instantness_low"].iloc[index_start]
    filt = FILTER_DICT[pdf["i:fid"].iloc[index_start]]

    mag, unc = dc_mag(
        pdf["i:magpsf"].iloc[index_start],
        pdf["i:sigmapsf"].iloc[index_start],
        pdf["i:magnr"].iloc[index_start],
        pdf["i:sigmagnr"].iloc[index_start],
        pdf["i:isdiffpos"].iloc[index_start],
    )

    link = f"https://ztf.fink-portal.org/{row['ZTF Name']}"

    return name, association, ra, dec, date, score, filt, mag, unc, link


def _source_message(name, association, ra, dec, date, score, filt, mag, unc, link) -> str:
    """Return a formatted message for a single blazar entry in the newsletter."""
    return (
        f"{name} / {association}:\n\n"
        f"- Coordinates: RA: {ra:.5f} - Dec: {dec:.5f}\n"
        f"- First detected in low state: {date:%Y-%m-%d}\n"
        f"- Brightness level: {score:.2f}\n"
        f"- Observed magnitude ({filt} band): {mag:.2f} ± {unc:.2f}\n"
        f"- Fink link: {link}\n"
    )


def _write_newsletter_body(dataset: pd.DataFrame) -> list[str]:
    """Generate the main text section listing all sources in the newsletter."""
    entries = []
    scored_entries = []

    if not dataset["Add_to_newsletter"].any():
        return ["\tUnfortunately, no source has been found in a low state last month.\n"]

    for _, row in dataset.iterrows():
        if row.get("Add_to_newsletter", False):
            data = _get_relevant_data(row)
            entries.append(data)
            scored_entries.append(data[5])  # brightness score

    sorted_indices = np.argsort(scored_entries)

    return [_source_message(*entries[i]) for i in sorted_indices]


def _choose_year(month: int) -> int:
    """Return the correct year for the newsletter (handle January edge case)."""
    current_year = datetime.date.today().year
    return current_year if month != 1 else current_year - 1


def _get_Fink_data(name):

    r = requests.post(
        "{}/api/v1/objects".format(APIURL),
        json={
            "objectId": name,
            "output-format": "json",
            "withupperlim": "True",
        },
    )

    # Format output in a DataFrame
    if r.status_code != 200:
        return pd.DataFrame()
    pdf = pd.read_json(io.BytesIO(r.content))
    pdf["i:jd"] = pdf["i:jd"].apply(lambda x: x - 2400000.5)
    pdf = pdf.rename(columns={"i:jd": "i:mjd"})
    pdf = pdf[pdf["d:tag"] == "valid"].sort_values("i:mjd", ascending=False)

    return pdf


# ============================================================================ #
# Public Wrapper Functions
# ============================================================================ #


def load_static(static_path):
    """
    Load the parameters and static data stored in static_path.
    """
    with open(static_path) as f:
        params = json.load(f)

    return SimpleNamespace(**params)


def load_static_paths(static_path):
    """
    Load the filepaths of the input and output files.
    """
    with open(static_path) as f:
        paths = json.load(f)
    
    for key, item in paths.items():
        paths[key] = Path(item)

    return SimpleNamespace(**paths)



def load_dataset_with_priority(catalog_path, priority_path, priority=True):
    """
    Load the blazar dataset and flag priority sources.
    """
    dataset = pd.read_parquet(catalog_path)

    if priority:
        with fits.open(priority_path) as f:
            data = f[1].data
        priority_names = [name.strip() for name in data["3FHL_NAME"]]
        dataset["Priority"] = dataset["3FHL Name"].isin(priority_names)
        logger.debug("Dataset fully built — Priority list of sources only.")
    else:
        dataset["Priority"] = True
        logger.debug("Dataset fully built — All sources included.")

    return dataset


def download_light_curves(dataset, max_retries=10):
    """
    Download Fink light curves for all sources in the dataset.
    """
    lightcurves = []
    for i, row in dataset.iterrows():
        if not row["Priority"]:
            lightcurves.append(pd.DataFrame())
            logger.debug(f"Skipping non prioritary source {row['3FHL Name']} ({i + 1}/{len(dataset)})")
            continue

        ztf_name = row["ZTF Name"]
        if not ztf_name.startswith("ZTF"):
            lightcurves.append(pd.DataFrame())
            logger.debug(f"Skipping non ZTF-defined source {row['3FHL Name']} ({i + 1}/{len(dataset)})")
            continue

        lc = pd.DataFrame()
        for j in range(max_retries):
            try:
                lc = _get_Fink_data(ztf_name)
                if lc.empty:
                    logger.debug(f"No alert packet found for the source {row['3FHL Name']}")
                    break
                logger.debug(f"Successful download of {row['3FHL Name']}")
                break
            except Exception:
                time.sleep(1)
                logger.debug(f"Issue with Fink alert download - attempt {j + 1}/{max_retries}")
                continue

        lightcurves.append(lc)
        logger.debug(f"Download attempt for Fink alerts for {row['3FHL Name']} ({i + 1}/{len(dataset)})")

    logger.info(f"Found lightcurves: {np.sum([not lc.empty for lc in lightcurves])}")
    return lightcurves


def find_last_low_state(dataset, month):
    """
    Identify blazars that were in a low state during the previous month.
    """
    n = len(dataset)
    mask_last_month = np.zeros(n, dtype=bool)
    mask_low_state = np.zeros(n, dtype=bool)
    start_indices = np.full(n, np.nan)

    for i, row in dataset.iterrows():
        lc = row["pdf"]
        if lc.empty:
            continue

        mask_last_month[i] = _check_if_measured_last_month(lc, month)
        if mask_last_month[i]:
            mask_low_state[i] = _check_if_low_state(
                lc.loc[_mask_measured_last_month(lc, month)].reset_index(drop=True)
            )

        if mask_low_state[i] and mask_last_month[i]:
            start_indices[i] = _find_first_low_state(lc)
            logger.debug(f"Source {row['3FHL Name']} found in a low state last month ({i + 1}/{n})")

    return mask_last_month & mask_low_state, start_indices


def write_newsletter(dataset, month):
    """
    Compile the full newsletter text summarizing low-state blazars.
    """
    title = "Low States of Blazars from Fink for Spectroscopic Follow-up - Newsletter"
    subtitle = f"Monthly Report - {MONTH_DICT[_last_month(month)]} {_choose_year(month)}"
    email_body = _write_newsletter_body(dataset)

    intro = (
        f"Dear Colleagues,\n\n"
        f"The following monthly summary lists blazars detected by ZTF that are currently "
        f"in an optical low state according to our algorithm.\n"
        f"{len(email_body)} sources were detected in the previous month and are currently still in a low state.\n\n"
        f"Note: smaller brightness values correspond to fainter states (values between 0 and 1).\n\n"
    )

    outro = (
        "\nIf you have any observations or follow-up results, please feel free to share them.\n"
        "If you would like to be alerted in real time when a blazar low state occurs, please let me know by email.\n\n"
        "Best regards,\n"
        "Julian Hamo - ICJLab PhD student\n"
        "Pôle Astroparticule, Astrophysique et Cosmologie A2C\n"
        "Bât. 100M - Office M118\n"
    )

    return f"{title}\n\n{subtitle}\n\n{intro}Sources in Low State:\n\n" + "\n".join(email_body) + "\n" + outro


def save_newsletter(newsletter: str, month: int, path: str):
    """Save the generated newsletter text to disk."""
    filename = f"Newsletter_{month}_{_choose_year(month)}.txt"
    filepath = os.path.join(path, filename)
    try:
        with open(filepath, "w") as file:
            file.write(newsletter)
        return filepath, True
    except:
        return filepath, False
    


def create_storage_directory(archive_path: str) -> str:
    """Create a folder for storing newsletters."""
    storage_path = os.path.join(archive_path, "newsletters")
    Path(storage_path).mkdir(parents=True, exist_ok=True)
    logger.debug(f"Storage directory created at {storage_path}")
    return storage_path

