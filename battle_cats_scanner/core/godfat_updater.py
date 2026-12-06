import json
import os
import tempfile
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import yaml

GODFAT_SOURCE_URL = (
    "https://gitlab.com/godfat/battle-cats-rolls/-/raw/master/build/bc-en.yaml"
)
GODFAT_LICENSE = (
    "battle-cats-rolls is Apache-2.0 (Lin Jen-Shin); "
    "game data (c) PONOS"
)
MAX_SOURCE_BYTES = 10 * 1024 * 1024
EVENT_LOOKBACK_DAYS = 10


class GodfatUpdateError(Exception):
    pass


def _require_mapping(value, label):
    if not isinstance(value, Mapping):
        raise ValueError(f"Godfat source has invalid {label}: expected an object.")
    return value


def _parse_date(value, event_key, field):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError as error:
            raise ValueError(
                f"Godfat event '{event_key}' has an invalid '{field}' date."
            ) from error
    raise ValueError(
        f"Godfat event '{event_key}' has an invalid '{field}' date."
    )


def build_godfat_snapshot(source, today=None):
    source = _require_mapping(source, "document")
    cats_source = _require_mapping(source.get("cats"), "'cats' section")
    gacha_source = _require_mapping(source.get("gacha"), "'gacha' section")
    events_source = _require_mapping(source.get("events"), "'events' section")
    today = today or date.today()
    events_from = today - timedelta(days=EVENT_LOOKBACK_DAYS)

    events = {}
    gacha = {}
    cats = {}

    for event_key, event_value in sorted(events_source.items()):
        event = _require_mapping(event_value, f"event '{event_key}'")
        start = _parse_date(event.get("start_on"), event_key, "start_on")
        end = _parse_date(event.get("end_on"), event_key, "end_on")
        if start > end:
            raise ValueError(f"Godfat event '{event_key}' ends before it starts.")
        if end < today or start < events_from:
            continue

        name = event.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Godfat event '{event_key}' has no name.")

        gacha_id = event.get("id")
        if not isinstance(gacha_id, int) or isinstance(gacha_id, bool):
            raise ValueError(f"Godfat event '{event_key}' has an invalid gacha ID.")
        pool = gacha_source.get(gacha_id, gacha_source.get(str(gacha_id)))
        pool = _require_mapping(pool, f"gacha pool {gacha_id}")
        pool_cats = pool.get("cats")
        if not isinstance(pool_cats, list):
            raise ValueError(f"Godfat gacha pool {gacha_id} has invalid cats.")

        normalized_cats = []
        for cat_id in pool_cats:
            if not isinstance(cat_id, int) or isinstance(cat_id, bool) or cat_id < 1:
                raise ValueError(
                    f"Godfat gacha pool {gacha_id} has an invalid cat ID."
                )
            cat = cats_source.get(cat_id, cats_source.get(str(cat_id)))
            cat = _require_mapping(cat, f"cat {cat_id}")
            names = cat.get("name")
            rarity = cat.get("rarity")
            if (
                not isinstance(names, list)
                or not names
                or not isinstance(names[0], str)
                or not isinstance(rarity, int)
                or isinstance(rarity, bool)
                or rarity not in (2, 3, 4, 5)
            ):
                raise ValueError(
                    f"Godfat cat {cat_id} has invalid name or rarity data."
                )
            normalized_cats.append(cat_id)
            cats[str(cat_id)] = [names[0], rarity]

        gacha[str(gacha_id)] = normalized_cats

        normalized_event = {
            "start_on": start.isoformat(),
            "end_on": end.isoformat(),
            "name": name.strip(),
            "id": gacha_id,
        }
        for field in ("rare", "supa", "uber"):
            rate = event.get(field)
            if (
                not isinstance(rate, int)
                or isinstance(rate, bool)
                or rate < 0
                or rate > 10000
            ):
                raise ValueError(
                    f"Godfat event '{event_key}' has an invalid '{field}' rate."
                )
            normalized_event[field] = rate
        rates_total = sum(
            normalized_event[field] for field in ("rare", "supa", "uber")
        )
        if rates_total > 10000:
            raise ValueError(
                f"Godfat event '{event_key}' has rarity rates exceeding 10000."
            )

        legend = event.get("legend")
        if legend is not None:
            if (
                not isinstance(legend, int)
                or isinstance(legend, bool)
                or legend < 0
                or legend > 10000
            ):
                raise ValueError(
                    f"Godfat event '{event_key}' has an invalid 'legend' rate."
                )
            normalized_event["legend"] = legend

        for field in ("step_up", "guaranteed"):
            if field in event:
                if not isinstance(event[field], bool):
                    raise ValueError(
                        f"Godfat event '{event_key}' has an invalid '{field}' flag."
                    )
                normalized_event[field] = event[field]
        if "platinum" in event:
            ticket_type = event["platinum"]
            if not isinstance(ticket_type, str) or not ticket_type:
                raise ValueError(
                    f"Godfat event '{event_key}' has an invalid 'platinum' flag."
                )
            normalized_event["platinum"] = ticket_type

        events[str(event_key)] = normalized_event

    snapshot = {
        "_meta": {
            "source": GODFAT_SOURCE_URL,
            "license": GODFAT_LICENSE,
            "built_on": today.isoformat(),
            "events_from": events_from.isoformat(),
        },
        "cats": dict(sorted(cats.items(), key=lambda item: int(item[0]))),
        "gacha": dict(sorted(gacha.items(), key=lambda item: int(item[0]))),
        "events": events,
    }
    return snapshot


def refresh_godfat_data(path, source_url=GODFAT_SOURCE_URL, today=None):
    path = Path(path)
    request = Request(
        source_url,
        headers={"User-Agent": "BattleCatsScanner/1.0"},
    )

    try:
        with urlopen(request, timeout=30) as response:
            source_bytes = response.read(MAX_SOURCE_BYTES + 1)
        if len(source_bytes) > MAX_SOURCE_BYTES:
            raise ValueError("Godfat source exceeds the 10 MB download limit.")
        source = yaml.safe_load(source_bytes.decode("utf-8"))
        snapshot = build_godfat_snapshot(source, today=today)
    except (
        OSError,
        URLError,
        TimeoutError,
        UnicodeDecodeError,
        yaml.YAMLError,
        ValueError,
    ) as error:
        raise GodfatUpdateError(
            f"Could not refresh Godfat data from {source_url}: {error}"
        ) from error

    serialized = (json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n").encode(
        "utf-8"
    )
    try:
        if path.is_file() and path.read_bytes() == serialized:
            return False

        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
                temporary_file.write(serialized)
            os.replace(temporary_path, path)
            temporary_path = None
        finally:
            if temporary_path is not None:
                try:
                    temporary_path.unlink()
                except FileNotFoundError:
                    pass
    except OSError as error:
        raise GodfatUpdateError(
            f"Could not write refreshed Godfat data to {path}: {error}"
        ) from error

    return True
