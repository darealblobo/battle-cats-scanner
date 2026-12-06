from core.gacha import GachaPool
from core.tracks import Tracks

pool = GachaPool(

    rare_rate=7000,
    super_rate=2500,
    uber_rate=500,
    legend_rate=0,

    slots={
        2: list(range(1, 60)),
        3: list(range(60, 80)),
        4: list(range(80, 90)),
        5: [99],
    }

)

tracks = Tracks(pool, 123456789)

a, b = tracks.simulate(10)

print("Track A")

for cat in a:
    print(cat.sequence, cat.id, cat.rarity)

print()

print("Track B")

for cat in b:
    print(cat.sequence, cat.id, cat.rarity)