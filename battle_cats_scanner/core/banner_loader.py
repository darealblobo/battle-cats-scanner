import csv
import json
import warnings
from datetime import date
from pathlib import Path

from core.banner import Banner
from core.cat_database import CATS
from core.gacha import BASE


def extract_banner_name(row, index):
    for cell in row:
        cell = cell.strip()

        if "//" not in cell:
            continue

        text = cell.split("//", 1)[1].strip()
        if ":" in text:
            text = text.split(":", 1)[1].strip()
        if text.startswith("NG"):
            text = text[2:]
        if "】" in text:
            text = text.split("】", 1)[1]

        return text.strip() or f"Banner {index}"

    return f"Banner {index}"


def _load_godfat_banners(file):
    with open(file, encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Malformed Godfat banner data in {file}: expected an object.")

    sections = {}
    for section in ("cats", "gacha", "events"):
        value = data.get(section)
        if not isinstance(value, dict):
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"'{section}' must be an object."
            )
        sections[section] = value

    today = date.today()
    current = []
    upcoming = []
    missing_names = set()

    for event_key, event in sections["events"].items():
        if not isinstance(event, dict):
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' must be an object."
            )

        dates = {}
        for field in ("start_on", "end_on"):
            value = event.get(field)
            try:
                parsed = date.fromisoformat(value)
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Malformed Godfat banner data in {file}: "
                    f"event '{event_key}' has invalid '{field}' date."
                ) from error
            if parsed.isoformat() != value:
                raise ValueError(
                    f"Malformed Godfat banner data in {file}: "
                    f"event '{event_key}' has invalid '{field}' date."
                )
            dates[field] = parsed

        start = dates["start_on"]
        end = dates["end_on"]
        if start > end:
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' ends before it starts."
            )
        if end < today:
            continue

        name = event.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' has no name."
            )

        step_up = event.get("step_up", False)
        if not isinstance(step_up, bool):
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' has an invalid 'step_up' flag."
            )
        guaranteed = event.get("guaranteed", False)
        if not isinstance(guaranteed, bool):
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' has an invalid 'guaranteed' flag."
            )
        ticket_type = event.get("platinum")
        if ticket_type is not None and (
            not isinstance(ticket_type, str) or not ticket_type
        ):
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' has an invalid 'platinum' flag."
            )
        if step_up or ticket_type is not None:
            unsupported = "step-up" if step_up else "ticket-only"
            warnings.warn(
                f"Skipping {unsupported} Godfat event '{name}' "
                f"({start.isoformat()} to {end.isoformat()}): "
                "this scanner cannot model it.",
                stacklevel=2,
            )
            continue

        gacha_id = event.get("id")
        if not isinstance(gacha_id, int) or isinstance(gacha_id, bool):
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' has an invalid gacha ID."
            )
        godfat_cat_ids = sections["gacha"].get(str(gacha_id))
        if not isinstance(godfat_cat_ids, list):
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' has no gacha pool for ID {gacha_id}."
            )

        pools = {2: [], 3: [], 4: [], 5: []}
        for godfat_cat_id in godfat_cat_ids:
            if (
                not isinstance(godfat_cat_id, int)
                or isinstance(godfat_cat_id, bool)
                or godfat_cat_id < 1
            ):
                raise ValueError(
                    f"Malformed Godfat banner data in {file}: "
                    f"event '{event_key}' has an invalid cat ID."
                )

            godfat_cat = sections["cats"].get(str(godfat_cat_id))
            if (
                not isinstance(godfat_cat, list)
                or len(godfat_cat) < 2
                or not isinstance(godfat_cat[0], str)
                or not isinstance(godfat_cat[1], int)
                or isinstance(godfat_cat[1], bool)
            ):
                raise ValueError(
                    f"Malformed Godfat banner data in {file}: "
                    f"cat {godfat_cat_id} has invalid name or rarity data."
                )

            cat_id = godfat_cat_id - 1
            rarity = godfat_cat[1]
            if rarity not in pools:
                raise ValueError(
                    f"Malformed Godfat banner data in {file}: "
                    f"cat {godfat_cat_id} has unsupported rarity {rarity}."
                )
            pools[rarity].append(cat_id)
            if cat_id not in CATS:
                missing_names.add(cat_id)

        rates = []
        for field in ("rare", "supa", "uber"):
            rate = event.get(field)
            if (
                not isinstance(rate, int)
                or isinstance(rate, bool)
                or rate < 0
                or rate > BASE
            ):
                raise ValueError(
                    f"Malformed Godfat banner data in {file}: "
                    f"event '{event_key}' has an invalid '{field}' rate."
                )
            rates.append(rate)
        if sum(rates) > BASE:
            raise ValueError(
                f"Malformed Godfat banner data in {file}: "
                f"event '{event_key}' rarity rates exceed {BASE}."
            )
        rates.append(BASE - sum(rates))

        banner = Banner(
            name=(
                f"{name.strip()} "
                f"({start.isoformat()} to {end.isoformat()})"
            ),
            rare_rate=rates[0],
            super_rate=rates[1],
            uber_rate=rates[2],
            legend_rate=rates[3],
            rare_ids=pools[2],
            super_ids=pools[3],
            uber_ids=pools[4],
            legend_ids=pools[5],
        )
        banner._godfat_odds_imported = True
        banner._godfat_guaranteed = guaranteed
        banner._banner_source = "godfat"
        if start <= today:
            current.append(banner)
        else:
            upcoming.append(banner)

    for cat_id in sorted(missing_names):
        warnings.warn(
            f"Godfat cat maps to game ID {cat_id}, which has no local display "
            "name; it will be shown as an ID.",
            stacklevel=2,
        )

    return current + upcoming


def _load_r1_banners(folder):
    folder = Path(folder)
    banners = []
    file = folder / "GatyaDataSetR1.csv"

    if not file.is_file():
        raise FileNotFoundError(f"R1 banner data file not found: {file}")

    with open(file, encoding="utf-8-sig") as f:
        reader = csv.reader(f, delimiter="\t")

        for index, row in enumerate(reader):
            if not row:
                continue

            ids = []
            for cell in row:
                cell = cell.strip()
                if not cell:
                    continue

                for value in cell.split(","):
                    value = value.strip()
                    if value == "-1":
                        break
                    if value.isdigit():
                        ids.append(int(value))

            if not ids:
                continue

            rare = []
            super_ = []
            uber = []
            legend = []

            for cat_id in ids:
                rarity = CATS.rarity(cat_id)
                if rarity == 2:
                    rare.append(cat_id)
                elif rarity == 3:
                    super_.append(cat_id)
                elif rarity == 4:
                    uber.append(cat_id)
                elif rarity == 5:
                    legend.append(cat_id)

            banner = Banner(
                name=extract_banner_name(row, index),
                rare_rate=None,
                super_rate=None,
                uber_rate=None,
                legend_rate=None,
                rare_ids=rare,
                super_ids=super_,
                uber_ids=uber,
                legend_ids=legend,
            )
            banner._banner_source = "r1"
            banners.append(banner)

    return banners


def load_all_banners(folder):
    folder = Path(folder)
    godfat_file = folder / "godfat_bcen.json"
    if godfat_file.is_file():
        banners = _load_godfat_banners(godfat_file)
        r1_file = folder / "GatyaDataSetR1.csv"
        if r1_file.is_file():
            banners.extend(_load_r1_banners(folder))
        return banners
    return _load_r1_banners(folder)

