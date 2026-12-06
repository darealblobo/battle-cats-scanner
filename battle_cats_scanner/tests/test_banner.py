from core.banner_loader import load_all_banners

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

banners = load_all_banners(ROOT / "data")

print(f"Loaded {len(banners)} banners")

for banner in banners[:10]:
    print(
        banner.name,
        len(banner.uber_ids)
    )