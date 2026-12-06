from rng import BattleCatsRNG

rng = BattleCatsRNG(1157628417)

print("First 20 seeds")

for i in range(20):
    print(f"{i+1:2d}: {rng.next_seed()}")