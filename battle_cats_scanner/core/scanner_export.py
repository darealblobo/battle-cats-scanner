import csv
import tempfile
from pathlib import Path

from core.cat_database import CATS
from core.scanner_search import match_result


def _filter_matches(result, filters):
    ids = filters["ids"]
    if (
        ids is None
        and filters["min_ubers"] is None
        and filters["min_best11"] is None
    ):
        return ""

    matches = match_result(
        result,
        ids=ids,
        within_rolls=filters["within_rolls"],
        min_ubers=filters["min_ubers"],
        min_best11=filters["min_best11"],
    )
    if matches is None:
        return ""

    if ids is None:
        return "Meets configured thresholds"

    return "; ".join(
        f"{CATS.display_name(cat_id)} (ID {cat_id}) at roll {roll}"
        for cat_id, roll in matches.items()
    )


def export_csv(scanner, filename):
    metadata = scanner.scan_metadata
    show_best11 = metadata.get("rolls_per_seed", 0) > 11
    filters = metadata.get(
        "filters",
        {
            "ids": None,
            "within_rolls": None,
            "min_ubers": None,
            "min_best11": None,
        },
    )

    has_filters = any(
        filters.get(key) is not None
        for key in ("ids", "min_ubers", "min_best11")
    )
    results_by_seed = {}
    for result in scanner.results():
        results_by_seed[result.seed] = [result, {"top"}]
    for result in scanner.all_results:
        result_type = (
            "match"
            if has_filters and _filter_matches(result, filters)
            else "scanned"
        )
        if result.seed in results_by_seed:
            results_by_seed[result.seed][1].add(result_type)
            if "top" in results_by_seed[result.seed][1]:
                results_by_seed[result.seed][1].discard("scanned")
        else:
            results_by_seed[result.seed] = [result, {result_type}]

    columns = [
        "Type",
        "Seed",
        "Banner",
        "Ubers",
        "Legends",
        "Longest Uber Streak",
    ]
    if show_best11:
        columns.append("Best Ubers in 11 Rolls")
    columns.extend(
        [
            "First Uber Roll",
            "Uber Rolls",
            "Filter Matches",
        ]
    )

    path = Path(filename)
    new_rows = []
    for result, result_types in results_by_seed.values():
        row = [
            "; ".join(sorted(result_types)),
            result.seed,
            metadata.get("banner", ""),
            result.ubers,
            result.legends,
            result.longest_streak,
        ]
        if show_best11:
            row.append(result.best11)
        row.extend(
            [
                result.first_uber if result.ubers else "",
                ",".join(map(str, result.uber_positions)),
                _filter_matches(result, filters),
            ]
        )
        new_rows.append(row)

    existing_columns = None
    existing_rows = []
    if path.is_file() and path.stat().st_size:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            existing_columns = reader.fieldnames
            if existing_columns is not None:
                existing_rows = list(reader)

    if existing_columns == columns:
        with path.open("a", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerows(new_rows)
    elif existing_columns is None:
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            writer.writerows(new_rows)
    else:
        if (
            "Best Ubers in 11 Rolls" in existing_columns
            and "Best Ubers in 11 Rolls" not in columns
        ):
            columns.insert(
                columns.index("First Uber Roll"),
                "Best Ubers in 11 Rolls",
            )
            for row in new_rows:
                row.insert(len(row) - 3, "")

        old_rows = []
        for existing_row in existing_rows:
            if not any(value is not None for value in existing_row.values()):
                continue
            old_rows.append(
                [
                    existing_row.get("Type")
                    or existing_row.get("Result Type")
                    or "",
                    existing_row.get("Seed", ""),
                    existing_row.get("Banner", ""),
                    existing_row.get("Ubers", ""),
                    existing_row.get("Legends", ""),
                    existing_row.get("Longest Uber Streak", ""),
                    *(
                        [existing_row.get("Best Ubers in 11 Rolls", "")]
                        if "Best Ubers in 11 Rolls" in columns
                        else []
                    ),
                    existing_row.get("First Uber Roll", ""),
                    existing_row.get("Uber Rolls", ""),
                    existing_row.get("Filter Matches", ""),
                ]
            )

        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                newline="",
                encoding="utf-8-sig",
                dir=path.parent,
                suffix=".tmp",
                delete=False,
            ) as file:
                temporary_path = Path(file.name)
                writer = csv.writer(file)
                writer.writerow(columns)
                writer.writerows(old_rows)
                writer.writerows(new_rows)
            temporary_path.replace(path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    return len(results_by_seed)
