import csv
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from core.gacha import GachaPool, RARE, SUPER, UBER
from core.scanner_export import export_csv
from core.scanner_search import search
from core.scanner import SeedScanner, _scan_worker
from core.scanner_result import SeedResult
from main import prompt_scan_filters


def make_result(
    ubers=0,
    legends=0,
    best11=0,
    longest_streak=0,
    roll_count=22,
):
    return SeedResult(
        seed=1,
        ubers=ubers,
        legends=legends,
        longest_streak=longest_streak,
        best11=best11,
        first_uber=11,
        uber_positions=[],
        best11_start=1,
        best11_window=[],
        rolls=[],
        roll_count=roll_count,
    )


class SeedResultScoringTests(unittest.TestCase):
    def test_legends_remain_valuable_without_dominating_every_other_metric(self):
        one_legend = make_result(legends=1)
        two_ubers = make_result(ubers=2)
        three_ubers = make_result(ubers=3)

        self.assertGreater(one_legend.score()[0], two_ubers.score()[0])
        self.assertEqual(one_legend.score()[0], three_ubers.score()[0])

    def test_uber_count_best_window_and_streak_all_raise_rank_score(self):
        baseline = make_result(ubers=4)

        self.assertGreater(
            make_result(ubers=5).score()[0],
            baseline.score()[0],
        )
        self.assertGreater(
            make_result(ubers=4, best11=2).score()[0],
            baseline.score()[0],
        )
        self.assertGreater(
            make_result(ubers=4, longest_streak=2).score()[0],
            baseline.score()[0],
        )

    def test_best11_does_not_double_count_scans_of_11_rolls_or_less(self):
        baseline = make_result(ubers=4, best11=0, roll_count=11)
        duplicate_window = make_result(ubers=4, best11=4, roll_count=11)

        self.assertEqual(baseline.score(), duplicate_window.score())

    def test_short_scan_summary_and_search_hide_best11(self):
        scanner = SeedScanner(pool=None, rolls=11)
        scanner.consider(make_result(ubers=2, best11=2, roll_count=11), retain=True)
        output = StringIO()

        with redirect_stdout(output):
            scanner.summary()
            search(scanner)

        self.assertNotIn("Best 11 Roll", output.getvalue())
        self.assertNotIn("Best 11     :", output.getvalue())

    def test_short_scan_does_not_prompt_for_best11_filter(self):
        banner = SimpleNamespace(
            pool=GachaPool(
                10000,
                0,
                0,
                0,
                {RARE: [1], SUPER: [], UBER: [], 5: []},
            )
        )
        output = StringIO()

        with patch("builtins.input", side_effect=["", ""]), redirect_stdout(output):
            filters = prompt_scan_filters(banner, rolls=11)

        self.assertEqual(filters, (None, None, None, None))
        self.assertNotIn("11-roll window", output.getvalue())

    def test_short_scan_csv_omits_redundant_best11_column(self):
        scanner = SeedScanner(pool=None, rolls=11)
        scanner.consider(make_result(ubers=2, best11=2, roll_count=11), retain=False)
        scanner.scan_metadata = {
            "rolls_per_seed": 11,
            "filters": {
                "ids": None,
                "within_rolls": None,
                "min_ubers": None,
                "min_best11": None,
            },
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "short_scan.csv"
            export_csv(scanner, path)
            with path.open(encoding="utf-8-sig", newline="") as file:
                header = next(csv.reader(file))

        self.assertNotIn("Best Ubers in 11 Rolls", header)

    def test_top_seed_ranking_uses_each_weighted_metric(self):
        scanner = SeedScanner(pool=None, rolls=11, keep_best=3)
        candidates = [
            make_result(ubers=5, best11=2, longest_streak=2),
            make_result(ubers=1, legends=1, best11=1, longest_streak=1),
            make_result(ubers=4, best11=4, longest_streak=1),
        ]

        for result in candidates:
            scanner.consider(result, retain=False)

        self.assertEqual(
            [result.score()[0] for result in scanner.results()],
            [700, 680, 500],
        )

    def test_scan_worker_rebuilds_full_details_for_kept_results(self):
        pool = GachaPool(
            9100,
            0,
            900,
            0,
            {
                RARE: [1, 2],
                SUPER: [4],
                UBER: [3],
            },
        )
        scanner = SeedScanner(pool, rolls=12, keep_best=3)
        expected = [
            scanner.scan_seed(seed)
            for seed in range(30)
        ]
        best, matches, summaries, scanned = _scan_worker(
            (
                pool,
                12,
                3,
                0,
                30,
                [1],
                12,
                None,
                None,
                False,
                False,
                True,
            )
        )
        scanner.best = best
        scanner.all_results = matches
        scanner.summary_results = summaries
        scanner.restore_roll_details()
        best = scanner.best
        matches = scanner.all_results
        summaries = scanner.summary_results

        expected_match_seeds = [
            result.seed
            for result in expected
            if any(roll.id == 1 for roll in result.rolls)
        ]
        self.assertEqual(scanned, 30)
        self.assertEqual(
            [result.seed for result in matches],
            expected_match_seeds,
        )
        self.assertTrue(all(len(result.rolls) == 12 for result in matches))
        self.assertTrue(all(len(item[2].rolls) == 12 for item in best))
        self.assertTrue(
            all(len(result.rolls) == 12 for _, result in summaries.values())
        )

        expected_metrics = {
            "ubers": lambda result: result.ubers,
            "legends": lambda result: result.legends,
            "longest_streak": lambda result: result.longest_streak,
            "best11": lambda result: result.best11,
            "earliest_uber": lambda result: -result.first_uber,
        }
        for metric, value in expected_metrics.items():
            expected_result = max(
                expected,
                key=lambda result: (value(result), result.score()),
            )
            self.assertEqual(summaries[metric][1].seed, expected_result.seed)

        expected_top = sorted(
            expected,
            key=lambda result: (result.score(), result.seed),
            reverse=True,
        )[:3]
        self.assertEqual(
            [item[2].seed for item in sorted(best, reverse=True)],
            [result.seed for result in expected_top],
        )


if __name__ == "__main__":
    unittest.main()
