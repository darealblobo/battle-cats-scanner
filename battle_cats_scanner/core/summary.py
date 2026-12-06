from core.gacha import RARE, SUPER, UBER, LEGEND

RARITY_NAMES = {
    RARE: "Rare",
    SUPER: "Super",
    UBER: "Uber",
    LEGEND: "Legend",
}


def print_summary(results):

    if not results:
        print("No results.")
        return

    best_total = max(results, key=lambda r: r.ubers)
    best11 = max(results, key=lambda r: r.best11)
    best_streak = max(results, key=lambda r: r.longest_streak)
    earliest = min(results, key=lambda r: r.first_uber)
    legends = max(results, key=lambda r: r.legends)

    print("\n========== SCAN SUMMARY ==========\n")

    print("Most Ubers")
    print(f" Seed : {best_total.seed}")
    print(f" Ubers: {best_total.ubers}")
    print(f" Rolls: {best_total.uber_positions}")
    print()

    print("Best 11 Roll")
    print(f" Seed : {best11.seed}")
    print(
        f" Rolls: {best11.best11_start}-"
        f"{best11.best11_start + len(best11.best11_window) - 1}"
    )
    print(f" Ubers: {best11.best11}")
    print("Window:")

    roll = best11.best11_start

    for cat in best11.best11_window:

        print(
            f"  Roll {roll:3}A  "
            f"{RARITY_NAMES.get(cat.rarity, '?'):<6}  "
            f"ID {cat.id}"
        )

        roll += 1

    print()

    print("Longest Uber Streak")
    print(f" Seed  : {best_streak.seed}")
    print(f" Streak: {best_streak.longest_streak}")
    print()

    print("Earliest Uber")
    print(f" Seed : {earliest.seed}")
    print(f" Roll : {earliest.first_uber}")
    print()

    print("Most Legends")
    print(f" Seed   : {legends.seed}")
    print(f" Legends: {legends.legends}")
    print()