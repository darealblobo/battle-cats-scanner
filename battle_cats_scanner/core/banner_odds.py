import hashlib
import json
from pathlib import Path


def _banner_key(banner):
    identity = {
        "name": banner.name,
        "pool": {
            str(rarity): banner.pool.get_slots(rarity)
            for rarity in (2, 3, 4, 5)
        },
    }
    encoded = json.dumps(
        identity,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _read_store(path):
    if not path.exists():
        return {"version": 1, "banners": {}}

    with path.open(encoding="utf-8") as file:
        store = json.load(file)

    if (
        not isinstance(store, dict)
        or store.get("version") != 1
        or not isinstance(store.get("banners"), dict)
    ):
        raise ValueError(f"Invalid banner odds file: {path}")

    return store


def load_banner_odds(banner, path):
    path = Path(path)
    store = _read_store(path)
    entry = store["banners"].get(_banner_key(banner))
    if entry is None:
        return None

    if not isinstance(entry, dict) or not isinstance(entry.get("rates"), list):
        raise ValueError(f"Invalid saved odds for banner: {banner.name}")

    rates = entry["rates"]
    if (
        len(rates) != 4
        or any(not isinstance(rate, int) or isinstance(rate, bool) for rate in rates)
    ):
        raise ValueError(f"Invalid saved odds for banner: {banner.name}")

    return tuple(rates)


def save_banner_odds(banner, path):
    path = Path(path)
    rates = (
        banner.pool.rare,
        banner.pool.super,
        banner.pool.uber,
        banner.pool.legend,
    )
    if any(rate is None for rate in rates):
        raise ValueError("Configure banner odds before saving them.")

    store = _read_store(path)
    store["banners"][_banner_key(banner)] = {
        "name": banner.name,
        "rates": list(rates),
    }

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(store, file, ensure_ascii=False, indent=2)
