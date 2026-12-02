# Low-State Alert Newsletter Pipeline

This repository contains the Python pipeline that is used to produce the low-state alert newsletter for blazars.
The newsletter is then sent to a given list of recipients.

## Installation

### 1. Clone the repository

```bash
git clone <repository-url>
cd <repository-name>
```

### 2. Obtain the private resources

The `.static/` directory contains configuration files and resources required to run the pipeline. It is not publicly available on GitHub due to sensitive information.

To obtain it, please contact me directly. Once received, place it at the root of the repository.

### 3. Set up the environment

Create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
```

Install the package and its dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -e .
```

## Running the pipeline

Once the installation is complete and the virtual environment is activated, run:

```bash
python scripts/run_newsletter.py
```

## Support

If you encounter any issues:

- Open a GitHub issue for bugs, unexpected behaviour, or installation problems.
- Contact me directly by email for questions, particularly regarding access to the private `.static/` directory.

**Please do not share or commit the contents of `.static/`, as they contain sensitive information.**