"""
scripts/run_newsletter.py

Main script for the monthly production of low state alerts.
Based on production.processor and sending.processor.

Author
------
Julian Hamo  
ICJLab - A2C Group - Université Paris-Saclay
"""

# ============================================================================ #
# Imports
# ============================================================================ #

from newsletter.production import main as production
# from newsletter.sending import main as sending

# ============================================================================ #
# Main Routine
# ============================================================================ #

if __name__ == "__main__":
    production()
    # sending()