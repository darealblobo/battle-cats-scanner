import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

from core.banner_loader import load_all_banners
from core.banner_odds import load_banner_odds, save_banner_odds
from core.cat_database import CATS
from core.godfat_updater import GodfatUpdateError, refresh_godfat_data
from core.gacha import BASE
from core.scanner import SeedScanner


ROOT = Path(__file__).resolve().parent
SEED_SPACE_SIZE = 0x100000000
MAX_CAT_NAME_MATCHES = 20
BANNER_PAGE_SIZE = 20


def prompt_int(prompt, minimum, maximum=None):
    while True:
        try:
            value = int(input(prompt))
        except ValueError:
            print("Enter a whole number.")
            continue

        if value < minimum:
            print(f"Enter a number no smaller than {minimum}.")
            continue
        if maximum is not None and value > maximum:
            print(f"Enter a number no larger than {maximum}.")
            continue

        return value


def banner_cat_ids(banner):
    return {
        cat_id
        for rarity in (2, 3, 4, 5)
        for cat_id in banner.pool.get_slots(rarity)
    }


def find_banners(banners, query):
    terms = [term.strip() for term in query.split("+") if term.strip()]
    if not terms:
        return []

    term_matches = [
        (
            term.casefold(),
            {cat_id for cat_id, _ in CATS.search(term)},
        )
        for term in terms
    ]

    matches = []
    for banner in banners:
        pool_ids = banner_cat_ids(banner)
        name = banner.display_name.casefold()
        if all(
            term in name or bool(pool_ids & matching_cat_ids)
            for term, matching_cat_ids in term_matches
        ):
            matches.append(banner)

    return matches


def show_banner_cats(banner):
    rarity_labels = (
        (5, "Legend Rares"),
        (4, "Uber Rares"),
        (3, "Super Rares"),
        (2, "Rares"),
    )

    print(f"\nCats in {banner.display_name}:")
    for rarity, label in rarity_labels:
        names = [
            CATS.display_name(cat_id)
            for cat_id in banner.pool.get_slots(rarity)
        ]
        if not names:
            continue

        print(f"\n{label} ({len(names)}):")
        for name in names:
            print(f"  - {name}")


def select_banner(banners):
    if not banners:
        raise ValueError("No banners were loaded from the banner data.")

    godfat_banners = [
        banner
        for banner in banners
        if getattr(banner, "_banner_source", None) == "godfat"
    ]
    r1_banners = [
        banner
        for banner in banners
        if getattr(banner, "_banner_source", None) == "r1"
    ]
    separate_sources = bool(godfat_banners and r1_banners)
    if not separate_sources:
        godfat_banners = list(banners)
        r1_banners = []

    banner_numbers = {
        id(banner): index
        for index, banner in enumerate(banners, start=1)
    }
    active_source = "godfat" if separate_sources else "all"
    source_banners = godfat_banners if separate_sources else list(banners)
    candidates = list(source_banners)
    page = 0
    show_all = False

    while True:
        page_size = len(candidates) if show_all else BANNER_PAGE_SIZE
        page_count = (len(candidates) + page_size - 1) // page_size
        page = min(page, page_count - 1)
        start = page * page_size
        end = min(start + page_size, len(candidates))

        source_label = {
            "godfat": "Godfat ",
            "r1": "R1 ",
            "all": "",
        }[active_source]
        print(
            f"\nAvailable {source_label}banners ({len(candidates)} matches) "
            f"- page {page + 1}/{page_count}:"
        )
        visible_banners = candidates[start:end]
        for banner in visible_banners:
            number = banner_numbers[id(banner)]
            print(f"{number:2}. {banner.display_name}")

        prompt = (
            "\nChoose a number to inspect, search a banner/cat name "
            "(use '+' between cats), or use 'n'/'p' for pages"
        )
        if separate_sources:
            if active_source == "godfat":
                prompt += ", 'o' for R1 banners"
            elif active_source == "r1":
                prompt += ", 'g' for new Godfat banners"
            else:
                prompt += ", 'g' for new Godfat banners or 'o' for R1 banners"
        prompt += ", or 'a' for all banners."
        print(prompt)
        choice = input("Banner: ").strip()
        command = choice.casefold()

        if separate_sources and command in ("o", "g"):
            active_source = "r1" if command == "o" else "godfat"
            source_banners = (
                r1_banners if active_source == "r1" else godfat_banners
            )
            candidates = list(source_banners)
            page = 0
            show_all = False
            continue

        if command == "n":
            if page + 1 < page_count:
                page += 1
            else:
                print("Already on the last page.")
            continue

        if command == "p":
            if page > 0:
                page -= 1
            else:
                print("Already on the first page.")
            continue

        if command == "a":
            candidates = list(banners)
            active_source = "all"
            source_banners = list(banners)
            page = 0
            show_all = True
            continue

        if choice.isdecimal():
            selection = int(choice)
            banner = next(
                (
                    candidate
                    for candidate in visible_banners
                    if banner_numbers[id(candidate)] == selection
                ),
                None,
            )
            if banner is not None:
                show_banner_cats(banner)

                while True:
                    confirm = input("Use this banner? (y/n): ").strip().casefold()
                    if confirm in ("y", "yes"):
                        return banner
                    if confirm in ("n", "no"):
                        break
                    print("Enter y or n.")
            else:
                print("Choose one of the banner numbers shown on this page.")
            continue

        if not choice:
            print("Enter a page number or a banner/cat name to search.")
            continue

        matches = find_banners(source_banners, choice)
        if not matches:
            print("No banners matched that title or cat name.")
            continue
        candidates = matches
        page = 0
        show_all = False


def prompt_banner_odds(banner, odds_path=None):
    if getattr(banner, "_godfat_odds_imported", False):
        print("Using imported rarity odds for this banner.")
        return

    if odds_path is not None:
        saved = load_banner_odds(banner, odds_path)
        if saved is not None:
            banner.set_rates(*saved)
            saved_percentages = ", ".join(
                f"{format(Decimal(rate) / 100, 'f')}%"
                for rate in saved
            )
            print(
                "Saved manually entered odds for this banner "
                f"(Rare, Super, Uber, Legend): {saved_percentages}."
            )
            if prompt_yes_no("Use these saved odds? (Y/n): ", default=True):
                return

    while True:
        rare = prompt_percentage("Rare odds (%): ")
        super_ = prompt_percentage("Super Rare odds (%): ")
        uber = prompt_percentage("Uber Rare odds (%): ")
        legend = prompt_percentage("Legend Rare odds (%): ")

        total = sum((rare, super_, uber, legend))
        if total != BASE:
            percentage_total = format(Decimal(total) / 100, "f")
            print(
                f"Invalid odds: percentages must total 100%; "
                f"entered total was {percentage_total}%."
            )
            continue

        try:
            banner.set_rates(rare, super_, uber, legend)
        except ValueError as error:
            print(f"Invalid odds: {error}")
            continue

        if odds_path is not None:
            save_banner_odds(banner, odds_path)
        return


def prompt_yes_no(prompt, default=False):
    while True:
        answer = input(prompt).strip().casefold()
        if not answer:
            return default
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Enter y or n.")


def prompt_guaranteed_11(banner):
    imported = getattr(banner, "_godfat_guaranteed", None)
    if imported is None:
        return prompt_yes_no(
            "Does this banner currently guarantee an Uber on each 11th draw? (y/N): ",
            default=False,
        )

    status = "active" if imported else "not active"
    print(f"Using imported 11-draw Uber guarantee setting: {status}.")
    return imported


def export_scan_results(scanner):
    if not prompt_yes_no(
        "\nExport scan results to CSV? (Y/n): ",
        default=True,
    ):
        return

    filename = input(
        "CSV filename (default scan_results.csv): "
    ).strip() or "scan_results.csv"
    csv_path = Path(filename)
    if not csv_path.is_absolute():
        csv_path = ROOT / csv_path
    exported = scanner.export_csv(csv_path)
    print(f"Exported {exported:,} seeds to {csv_path}.")


def prompt_percentage(prompt):
    while True:
        try:
            percentage = Decimal(input(prompt).strip())
        except InvalidOperation:
            print("Enter a percentage such as 0.3.")
            continue

        if not percentage.is_finite():
            print("Enter a finite percentage.")
            continue
        if percentage < 0 or percentage > 100:
            print("Enter a percentage from 0 to 100.")
            continue

        rate = percentage * BASE / 100
        if rate != rate.to_integral_value():
            print("Percentages can have at most two decimal places.")
            continue

        return int(rate)


def prompt_optional_int(prompt, minimum, maximum):
    while True:
        raw_value = input(prompt).strip()
        if not raw_value:
            return None

        try:
            value = int(raw_value)
        except ValueError:
            print("Enter a whole number or leave blank to skip.")
            continue

        if value < minimum:
            print(f"Enter a number no smaller than {minimum}.")
            continue
        if value > maximum:
            print(f"Enter a number no larger than {maximum}.")
            continue

        return value


def prompt_scan_filters(banner, rolls):
    available_ids = banner_cat_ids(banner)

    ids = []
    while True:
        query = input(
            "Cat name to find (or ID; blank when finished): "
        ).strip()
        if not query:
            break

        if query.isdecimal():
            cat_id = int(query)
            if cat_id not in CATS:
                print(f"No cat has ID {cat_id}.")
                continue
            if cat_id not in available_ids:
                print("That cat is not in the selected banner.")
                continue
            selected_id = cat_id
        else:
            matches = CATS.search(query, cat_ids=available_ids)
            if not matches:
                print("No matching cat names in this banner; try another name.")
                continue
            if len(matches) > MAX_CAT_NAME_MATCHES:
                print(
                    f"{len(matches)} cats match; refine the name "
                    f"to {MAX_CAT_NAME_MATCHES} or fewer."
                )
                continue

            if len(matches) == 1:
                selected_id, name = matches[0]
            else:
                print("\nMatching cats:")
                for index, (_, name) in enumerate(matches, start=1):
                    print(f"{index:2}. {name}")
                choice = prompt_int(
                    f"Choose a cat (1-{len(matches)}): ",
                    minimum=1,
                    maximum=len(matches),
                )
                selected_id, name = matches[choice - 1]

        if selected_id in ids:
            print(f"{CATS.display_name(selected_id)} is already selected.")
            continue

        ids.append(selected_id)
        print(f"Added {CATS.display_name(selected_id)}.")

    within_rolls = None
    if ids:
        within_rolls = prompt_int(
            f"Find all selected cats within how many rolls (1-{rolls}): ",
            minimum=1,
            maximum=rolls,
        )

    min_ubers = prompt_optional_int(
        f"Minimum Ubers (1-{rolls}, blank for none): ",
        minimum=1,
        maximum=rolls,
    )
    min_best11 = None
    if rolls > 11:
        min_best11 = prompt_optional_int(
            "Minimum Ubers in an 11-roll window (1-11, blank for none): ",
            minimum=1,
            maximum=11,
        )

    return ids or None, within_rolls, min_ubers, min_best11


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    godfat_file = ROOT / "data" / "godfat_bcen.json"
    try:
        updated = refresh_godfat_data(godfat_file)
    except GodfatUpdateError as error:
        fallback = (
            "using the local cached file"
            if godfat_file.is_file()
            else "continuing without Godfat data"
        )
        print(f"Warning: {error}; {fallback}.")
    else:
        status = "updated" if updated else "already current"
        print(f"Godfat banner data {status}.")

    banners = load_all_banners(ROOT / "data")
    banner = select_banner(banners)
    prompt_banner_odds(banner, ROOT / "banner_odds.json")

    start_seed = prompt_int(
        "Starting seed (0-4294967295): ",
        minimum=0,
        maximum=SEED_SPACE_SIZE - 1,
    )
    number_of_seeds = prompt_int(
        f"Number of seeds (1-{SEED_SPACE_SIZE - start_seed}): ",
        minimum=1,
        maximum=SEED_SPACE_SIZE - start_seed,
    )
    rolls = prompt_int("Rolls per seed: ", minimum=1)
    print("Duplicate rare-cat rerolls and track changes will be simulated.")
    guaranteed_11 = prompt_guaranteed_11(banner)
    ids, within_rolls, min_ubers, min_best11 = prompt_scan_filters(
        banner,
        rolls,
    )

    scanner = SeedScanner(
        pool=banner.pool,
        rolls=rolls,
        keep_best=10,
        guaranteed_11=guaranteed_11,
        track_switching=True,
        banner_name=banner.display_name,
    )
    scanner.scan(
        start_seed=start_seed,
        number_of_seeds=number_of_seeds,
        ids=ids,
        within_rolls=within_rolls,
        min_ubers=min_ubers,
        min_best11=min_best11,
        retain_all_results=False,
    )
    scanner.summary()

    print("\nTop Seeds:\n")
    for result in scanner.results():
        line = (
            f"Seed {result.seed:10d} | "
            f"Ubers {result.ubers:2d} | "
            f"Legends {result.legends:2d} | "
            f"Streak {result.longest_streak:2d}"
        )
        if rolls > 11:
            line += f" | Best11 {result.best11:2d}"
        print(line)

    if ids is not None or min_ubers is not None or min_best11 is not None:
        print(f"\nRetained {len(scanner.all_results):,} matching seeds.")
        scanner.search(
            ids=ids,
            within_rolls=within_rolls,
            min_ubers=min_ubers,
            min_best11=min_best11,
            limit=10,
        )
    else:
        print(
            "\nNo scan filters were selected; only the top seeds were retained."
        )

    export_scan_results(scanner)


if __name__ == "__main__":
    main()
