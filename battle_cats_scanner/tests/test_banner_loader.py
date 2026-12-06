from core.banner_loader import load_all_banners

banners = load_all_banners("../data")

print(f"Loaded {len(banners)} banners.\n")

for banner in banners[:5]:

    print(banner.name)

    print("Rare   :", len(banner.pool.get_slots(2)))
    print("Super  :", len(banner.pool.get_slots(3)))
    print("Uber   :", len(banner.pool.get_slots(4)))
    print("Legend :", len(banner.pool.get_slots(5)))

    print()