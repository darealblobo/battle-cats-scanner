from core.cat_database import CATS


RARITY_NAMES = {
    2: "Rare",
    3: "Super",
    4: "Uber",
    5: "Legend",
}


def find_cat(scanner, cat_id, within_rolls=None):

    print(f"\nSearching for {CATS.display_name(cat_id)} (ID {cat_id})\n")

    found = False

    for result in scanner.all_results:

        for roll, cat in enumerate(result.rolls, start=1):

            if within_rolls is not None and roll > within_rolls:
                break

            if cat.id == cat_id:

                print(
                    f"Seed {result.seed:<10} "
                    f"Roll {roll:<3} "
                    f"{RARITY_NAMES[cat.rarity]:<6} "
                    f"{CATS.display_name(cat.id)}"
                )

                found = True
                break

    if not found:

        print("No matching seeds.")


def match_result(
    result,
    ids=None,
    within_rolls=None,
    min_ubers=None,
    min_best11=None,
):
    if min_ubers is not None and result.ubers < min_ubers:
        return None

    if min_best11 is not None and result.best11 < min_best11:
        return None

    found = {}
    if ids is None:
        return found

    required_ids = tuple(ids)
    required_id_set = set(required_ids)
    for roll, cat in enumerate(result.rolls, start=1):
        if within_rolls is not None and roll > within_rolls:
            break
        if cat.id in required_id_set and cat.id not in found:
            found[cat.id] = roll

    if not all(cat_id in found for cat_id in required_ids):
        return None

    return found


def search(
    scanner,
    ids=None,
    within_rolls=None,
    min_ubers=None,
    min_best11=None,
    limit=5,
):

    matches = []

    for result in scanner.all_results:

        found = match_result(
            result,
            ids=ids,
            within_rolls=within_rolls,
            min_ubers=min_ubers,
            min_best11=min_best11,
        )
        if found is None:
            continue

        score = sum(found.values())
        matches.append((score, result, found))

    matches.sort(key=lambda x: x[0])

    if not matches:

        print("No matching seeds.")
        return

    print(f"\nBest {min(limit, len(matches))} matching seeds:\n")

    for _, result, found in matches[:limit]:

        print(f"Seed {result.seed}")

        if ids is not None:

            for cat_id in ids:

                print(
                    f"   {CATS.display_name(cat_id)} "
                    f"(ID {cat_id}) -> Roll {found[cat_id]}"
                )

        print(f"   Total Ubers : {result.ubers}")
        if scanner.rolls > 11:
            print(f"   Best 11     : {result.best11}")
        print()