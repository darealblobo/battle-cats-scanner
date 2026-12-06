import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.gacha import GachaPool, LEGEND, RARE, SUPER, UBER
from core.scanner import SeedScanner
from core.tracks import TrackPath


def make_pool():
    return GachaPool(
        rare_rate=7000,
        super_rate=2500,
        uber_rate=500,
        legend_rate=0,
        slots={
            RARE: [10, 10, 11, 12],
            SUPER: [20, 21],
            UBER: [30, 31],
            LEGEND: [40],
        },
    )


class ScanFastPathTests(unittest.TestCase):
    def test_summary_rolls_match_detailed_track_path(self):
        for seed in range(10):
            for track_switching in (False, True):
                detailed = TrackPath(
                    make_pool(),
                    seed,
                    track_switching=track_switching,
                )
                summary = TrackPath(
                    make_pool(),
                    seed,
                    track_switching=track_switching,
                )

                for roll_number in range(1, 81):
                    guaranteed = roll_number % 11 == 0
                    cat = detailed.roll(guaranteed=guaranteed)
                    actual = summary.roll_summary(guaranteed=guaranteed)
                    expected = (
                        cat.id,
                        cat.rarity,
                        cat.track,
                        cat.was_guaranteed,
                        cat.switch,
                    )
                    self.assertEqual(actual, expected)

    def test_non_detail_scan_matches_detailed_results_and_filters(self):
        scanner = SeedScanner(
            pool=make_pool(),
            rolls=80,
            guaranteed_11=True,
            track_switching=True,
        )
        seed = 123456789
        ids = [10, 30]
        detailed = scanner.scan_seed(seed)
        summary, found_ids = scanner._scan_seed(
            seed,
            collect_details=False,
            ids=ids,
            within_rolls=65,
        )

        self.assertEqual(
            (
                summary.ubers,
                summary.legends,
                summary.longest_streak,
                summary.best11,
                summary.first_uber,
                summary.best11_start,
            ),
            (
                detailed.ubers,
                detailed.legends,
                detailed.longest_streak,
                detailed.best11,
                detailed.first_uber,
                detailed.best11_start,
            ),
        )
        expected_found = {}
        for roll_number, cat in enumerate(detailed.rolls, start=1):
            if (
                roll_number <= 65
                and cat.id in ids
                and cat.id not in expected_found
            ):
                expected_found[cat.id] = roll_number
        self.assertEqual(found_ids, expected_found)


if __name__ == "__main__":
    unittest.main()
