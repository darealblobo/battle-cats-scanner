from core.gacha import Gacha, GachaPool, RARE, SUPER, UBER, LEGEND

# Temporary test pool
slots = {
    RARE: list(range(1, 51)),
    SUPER: list(range(51, 81)),
    UBER: list(range(81, 91)),
    LEGEND: [91]
}

pool = GachaPool(
    rare_rate=6500,
    super_rate=2600,
    uber_rate=900,
    legend_rate=0,
    slots=slots
)

gacha = Gacha(pool, 1157628417)

print("First 20 rolls:\n")

for i in range(20):
    cat = gacha.roll()

    print(
        f"{i+1:2d}: "
        f"ID={cat.id:3d} "
        f"Rarity={cat.rarity}"
    )