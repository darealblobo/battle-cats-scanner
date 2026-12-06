# Battle Cats Seed Scanner

A Python tool for scanning ranges of 32-bit seeds from *The Battle Cats* and finding which gacha rolls occur from those seeds.

The scanner uses the game's 32-bit xorshift RNG behavior, supports banner pools and rarity odds, handles duplicate Rare rerolls and Track A/B switching, and can filter seeds by cat names or IDs, Uber thresholds, and the best 11-roll windows.

A website version of the scanner is available at <https://bc-seed-scanner.onrender.com/>. The website is convenient to use, but downloading and running the scanner locally is significantly faster.

## Features

- Scan any seed range from `0` through `4294967295`
- Simulate a configurable number of gacha rolls per seed
- Search by banner, cat name, or cat ID
- Filter for minimum Uber counts and best 11-roll windows
- Import current Godfat banner pools and rarity odds
- Read legacy R1 banner data from `GatyaDataSetR1.csv`
- Support guaranteed Uber draws on every 11th roll
- Export retained seed results to CSV

## Requirements

- Python 3
- `PyYAML` for refreshing Godfat banner data

## Installation

```bash
cd battle_cats_scanner
python -m pip install -r requirements.txt
```

Running the project does not require building or installing a package.

## Usage

From the repository root:

```bash
python battle_cats_scanner/main.py
```

The interactive program:

1. Refreshes or loads the local Godfat banner cache.
2. Lets you choose a banner or search for a banner/cat name.
3. Requests rarity percentages when they are not imported with the banner.
4. Prompts for the starting seed and number of seeds to scan.
5. Asks for rolls per seed and optional scan filters.
6. Prints the best matching seeds and optionally exports them to CSV.

For example, you can enter:

- Starting seed: `0`
- Number of seeds: `1000`
- Rolls per seed: `50`
- Cat name or ID filters: optional

Seed ranges are limited to the 32-bit seed space, and the number of seeds must remain within `0x100000000`.

CSV exports are written to `battle_cats_scanner/scan_results.csv` by default, relative to the project directory.

## Web app

A hosted website is available at <https://bc-seed-scanner.onrender.com/>. It is convenient for trying the scanner without installing it, but downloading and running the scanner locally is significantly faster.

The repository also includes a browser-based interface powered by the same Python scanner engine.

### Run locally

From the repository root:

```bash
python -m pip install -r requirements.txt
uvicorn webapp:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

The web interface provides current supported Godfat banner selection, seed-range scanning, cat-name/ID filtering, Uber and best-11 thresholds, Track A/B and guaranteed 11-draw controls, expandable scan results, and CSV export.

### Deploy

A `render.yaml` Blueprint is included. In Render, create a new Blueprint deployment from this repository and accept the service configuration. The service runs:

```bash
uvicorn webapp:app --host 0.0.0.0 --port $PORT
```

The root `requirements.txt` contains the web-server dependencies. The CLI's existing `battle_cats_scanner/requirements.txt` remains available for CLI-only installs.

## Project Layout

```text
battle_cats_scanner/
  main.py                 Interactive CLI entry point
  rng.py                  Standalone 32-bit xorshift RNG
  core/
    gacha.py              Gacha pools, rarity selection, and roll generation
    tracks.py             Track A/B and duplicate-Rare reroll simulation
    scanner.py            Seed range scanning and multiprocessing
    scanner_result.py     Individual seed result data
    scanner_search.py     Cat and seed result searching
    scanner_summary.py    Scan summaries
    banner_loader.py      Godfat and R1 banner loading
    cat_database.py       Cat names, aliases, IDs, and rarities
    godfat_updater.py     Refreshes the cached Godfat YAML snapshot
  data/
    cat_ids.csv           Local cat database
    GatyaDataSetR1.csv    Legacy banner pool data
    godfat_bcen.json      Cached current banner data
  tests/                  Data, RNG, banner, scanner, and simulation tests
```

## How Scanning Works

`main.py` creates a `SeedScanner` and passes it the selected banner pool, rolls, guaranteed-11 setting, and optional filters. `SeedScanner` divides large ranges into batches and processes them with multiprocessing, allowing available CPU cores to speed up scans. Multiprocessing is used by the CLI and by server-side web scans.

## Tests

The repository includes test scripts under `battle_cats_scanner/tests`. Run individual scripts from the repository root, for example:

```bash
python battle_cats_scanner/tests/test_rng.py
python battle_cats_scanner/tests/test_gacha.py
python battle_cats_scanner/tests/test_banner_loader.py
```

The available test names cover RNG behavior, banner loading, CSV/database data, seed scanning, track handling, and result summaries.

## Data Sources and License

Godfat banner data is sourced from the [battle-cats-rolls](https://gitlab.com/godfat/battle-cats-rolls/) project and is cached in `battle_cats_scanner/data/godfat_bcen.json`. The cached metadata is used for banner discovery and label generation. No unrelated third-party scanner is bundled.

## Contributing

Bug reports and improvements are welcome. Please include the banner name, seed range, and relevant command-line prompts or output when reporting incorrect results.
