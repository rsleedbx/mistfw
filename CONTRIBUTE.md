# Contributing to mistfw

This guide describes how to set up the **Cursor** development environment and run tests for mistfw.

## Prerequisites

- **Python 3.11 or newer** — required. Check with `python3 --version`; if you see 3.10 or older, install 3.11+ from [python.org](https://www.python.org/downloads/) or your system package manager (e.g. `brew install python@3.12` on macOS). The package will not install on 3.10.
- **Cursor** ([cursor.com](https://cursor.com)) — or VS Code with the Cursor extension.
- **Cloud CLIs** (for integration testing against real clouds; optional for unit tests):
  - GCP: [gcloud](https://cloud.google.com/sdk/gcloud)
  - AWS: [AWS CLI](https://aws.amazon.com/cli/)
  - Azure: [Azure CLI](https://docs.microsoft.com/en-us/cli/azure/install-azure-cli)

## 1. Clone and open in Cursor

```bash
git clone https://github.com/rsleedbx/mistfw.git
cd mistfw
```

Open the `mistfw` folder in Cursor: **File → Open Folder** (or `cursor .` from the repo root).

## 2. Create a virtual environment

From the repo root, in a terminal (Cursor’s integrated terminal or your system terminal). **Use a Python 3.11+ interpreter** when creating the venv:

```bash
# Prefer an explicit 3.11+ interpreter if you have multiple Pythons (e.g. python3.11, python3.12)
python3.12 -m venv .venv
# or, if python3 is already 3.11+
python3 -m venv .venv

source .venv/bin/activate   # On Windows: .venv\Scripts\activate
```

If you created `.venv` with Python 3.10 by mistake, remove it and recreate with 3.11+:

```bash
rm -rf .venv
python3.12 -m venv .venv && source .venv/bin/activate
```

Ensure Cursor uses this interpreter: **Command Palette** (`Cmd+Shift+P` / `Ctrl+Shift+P`) → “Python: Select Interpreter” → choose the `.venv` in this repo.

## 3. Install the package in editable mode

With the virtual environment activated:

```bash
pip install -e .
```

This installs mistfw and its runtime dependencies (typer, rich) and makes the `mistfw` CLI available. Editable mode means code changes in `src/mistfw/` are picked up without reinstalling.

**If `pip install -e .` fails:**

- **"Package 'mistfw' requires a different Python: 3.10.x not in '>=3.11'"** — Your virtual environment was created with Python 3.10. Remove `.venv`, then create a new venv with Python 3.11+ (e.g. `python3.12 -m venv .venv`), activate it, and run `pip install -e .` again. The project does not support 3.10.
- **"License classifiers have been superseded by license expressions"** — You may be on an older checkout; pull the latest. The project uses the `license` field in `pyproject.toml` only.

## 4. Verify the CLI

```bash
mistfw --help
mistfw myip
```

You can also run the CLI as a module:

```bash
python -m mistfw.cli --help
```

## 5. Development and testing

### Optional: install dev dependencies

If the project adds dev dependencies (e.g. pytest, ruff) via optional extras or a requirements file:

```bash
pip install -e ".[dev]"   # if [project.optional-dependencies] dev exists
# or
pip install pytest ruff   # examples
```

### Running tests

From the repo root with `.venv` activated:

```bash
pytest
```

To run with coverage (if `pytest-cov` is installed):

```bash
pytest --cov=src/mistfw --cov-report=term-missing
```

*(Add a `tests/` directory and `[tool.pytest.ini_options]` in `pyproject.toml` when you add a test suite.)*

### Linting / formatting

If the project uses Ruff or Black:

```bash
ruff check src/
ruff format src/
```

## 6. Cursor-specific tips

- **Terminal**: Use the integrated terminal (**View → Terminal** or `` Ctrl+` ``) so the selected Python interpreter and venv are consistent.
- **Interpreter**: Keep “Python: Select Interpreter” pointed at `.venv` so run/debug and tools use the same environment.
- **Rules**: If the repo includes `.cursor/rules/` or a root rule file, Cursor will use them for in-editor assistance; no extra setup required.

## 7. Project layout

- `src/mistfw/` — main package (CLI, firewall logic, models).
- `pyproject.toml` — project metadata, dependencies, and script entry point (`mistfw`).

## Questions or issues?

Open an issue on [GitHub](https://github.com/rsleedbx/mistfw/issues).
