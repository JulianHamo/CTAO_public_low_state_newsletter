"""
production/processor.py

Main function to generate the monthly newsletter summarizing blazars detected
in a low state during the previous month using Fink alerts.

There are several processing steps:
1. Loads the CTAO blazar catalog and priority list.
2. Downloads all relevant light curves from the Fink broker.
3. Identifies sources that were in a low state last month.
4. Compiles and saves a formatted text newsletter for distribution.

Author
------
Julian Hamo  
ICJLab - A2C Group - Université Paris-Saclay
"""


# ============================================================================ #
# Imports
# ============================================================================ #

import logging

import os
import datetime
from pathlib import Path
from newsletter.production.utils import (
    load_static,
    load_static_paths,
    create_storage_directory,
    load_dataset_with_priority,
    download_light_curves,
    find_last_low_state,
    write_newsletter,
    save_newsletter,
)
from newsletter.production.logging_config import setup_logging


logger = logging.getLogger(__name__)

# ============================================================================ #
# Main Function
# ============================================================================ #

def main():
    """
    Generate the monthly newsletter reporting blazar low states.

    The script:
    - Loads the CTAO catalog and 3FHL priority list.
    - Downloads corresponding Fink light curves.
    - Identifies sources that were in a low state last month.
    - Builds and saves a formatted newsletter.

    Returns
    -------
    None
        The newsletter is saved as a `.txt` file in the archive directory.
    """
    paths = load_static_paths(Path(os.environ.get("STATIC")) / "config/paths.json")
    params = load_static(Path(os.environ.get("STATIC")) / "config/params.json")

    setup_logging(level=params.VERBOSE, log_file=paths.ARCHIVE_PATH / "cron.log")

    logger.info("-- Monthly Newsletter Run --")
    start_time = datetime.datetime.now()
    logger.info(f"Start of program at {start_time:%Y-%m-%d %H:%M:%S}")

    storage_path = create_storage_directory(paths.ARCHIVE_PATH)

    # ---------------------------------------------------------------------- #
    # Step 1: Load catalog and priority list
    # ---------------------------------------------------------------------- #
    current_month = datetime.datetime.today().month

    dataset = load_dataset_with_priority(
        os.path.join(paths.RESOURCE_PATH, paths.CATALOG_FILENAME),
        os.path.join(paths.RESOURCE_PATH, paths.PRIORITY_LIST_FILENAME),
        priority=params.ONLY_PRIORITY,
    )

    # ---------------------------------------------------------------------- #
    # Step 2: Download light curves
    # ---------------------------------------------------------------------- #
    logger.info("Downloading Fink light curves...")

    dataset["pdf"] = download_light_curves(
        dataset,
        max_retries=params.MAX_RETRIES,
    )

    mid_time = datetime.datetime.now()
    logger.info(f"Light curve download completed at {mid_time:%Y-%m-%d %H:%M:%S}")
    logger.info(f"Download duration: {mid_time - start_time}")
    logger.info("Checking for blazars in low state last month...")

    # ---------------------------------------------------------------------- #
    # Step 3: Identify low states
    # ---------------------------------------------------------------------- #
    add_to_newsletter, index_low_state_start = find_last_low_state(
        dataset, current_month,
    )
    dataset["Add_to_newsletter"] = add_to_newsletter
    dataset["index_low_state_start"] = index_low_state_start

    logger.info(f"{add_to_newsletter.sum()} blazars found in a low state last month")

    # ---------------------------------------------------------------------- #
    # Step 4: Write and save the newsletter
    # ---------------------------------------------------------------------- #
    logger.info("Generating and saving the newsletter...")

    newsletter_text = write_newsletter(dataset, current_month)
    filepath, status = save_newsletter(newsletter_text, current_month, storage_path)

    # ---------------------------------------------------------------------- #
    # Step 5: End of run
    # ---------------------------------------------------------------------- #
    end_time = datetime.datetime.now()
    if status:
        logger.info(f"Newsletter successfully saved as {filepath}")
    else:
        logger.critical(f"Newsletter could not be saved as {filepath}")
    logger.info(f"Run completed at {end_time:%Y-%m-%d %H:%M:%S}")
    logger.info(f"Total runtime: {end_time - start_time}")
    logger.info("Goodbye!")
