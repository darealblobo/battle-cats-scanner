import csv
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.banner import Banner
from core.banner_loader import load_all_banners
from core.banner_odds import load_banner_odds
from core.cat_database import CATS, CatDatabase
from core.gacha import Gacha, GachaPool, RARE, SUPER, UBER
from core.scanner_result import SeedResult
from core.scanner import SeedScanner
from core.scanner_search import match_result
from core.tracks import TrackPath, Tracks
from main import (
    export_scan_results,
    find_banners,
    prompt_banner_odds,
    prompt_percentage,
    prompt_scan_filters,
    select_banner,
)


class BannerSetupTests(unittest.TestCase):
    def test_summary_tracks_most_ubers_outside_top_composite_seed(self):
        scanner = SeedScanner(
            GachaPool(10000, 0, 0, 0, {RARE: [1], SUPER: [], UBER: [], 5: []}),
            rolls=11,
            keep_best=1,
        )
        results = (
            SeedResult(
                seed=1,
                ubers=4,
                legends=1,
                longest_streak=1,
                best11=2,
                first_uber=1,
                uber_positions=[1, 2, 3, 4],
                best11_start=1,
                best11_window=[],
                rolls=[],
            ),
            SeedResult(
                seed=2,
                ubers=5,
                legends=0,
                longest_streak=1,
                best11=2,
                first_uber=1,
                uber_positions=[1, 2, 3, 4, 5],
                best11_start=1,
                best11_window=[],
                rolls=[],
            ),
        )

        for result in results:
            scanner.consider(result, retain=False)
            scanner.consider_summary_result(result, scanner.summary_results)

        self.assertEqual(scanner.results()[0].seed, 1)
        self.assertEqual(scanner.summary_results["ubers"][1].seed, 2)

        output = StringIO()
        with redirect_stdout(output):
            scanner.summary()

        most_ubers = output.getvalue().split("Most Ubers\n", 1)[1].split("\n\n", 1)[0]
        self.assertIn("Seed : 2", most_ubers)
        self.assertIn("Ubers: 5", most_ubers)

    def test_banner_search_matches_cat_name_without_banner_translation(self):
        matching = Banner(
            "日本語のバナー名",
            7000,
            2500,
            500,
            0,
            [0],
            [2],
            [3, 153],
            [153],
        )
        other = Banner(
            "別のバナー",
            7000,
            2500,
            500,
            0,
            [4],
            [5],
            [6],
            [7],
        )

        self.assertEqual(find_banners([matching, other], "Cat Projector"), [matching])
        self.assertEqual(
            find_banners([matching, other], "Macho Cat + Cat Projector"),
            [matching],
        )

    def test_banner_selection_searches_and_then_shows_pool_cats(self):
        banner = Banner(
            "日本語のバナー名",
            7000,
            2500,
            500,
            0,
            [0],
            [1],
            [2],
            [153],
        )
        output = StringIO()

        with patch(
            "builtins.input",
            side_effect=["Cat Projector", "1", "y"],
        ), redirect_stdout(output):
            selected = select_banner([banner])

        self.assertIs(selected, banner)
        printed = output.getvalue()
        self.assertIn("1. 日本語のバナー名", printed)
        self.assertIn("Cats in 日本語のバナー名", printed)
        self.assertIn("Cat Toaster", printed)

    def test_banner_page_selection_uses_local_numbers(self):
        banners = [
            Banner(
                f"Banner {index}",
                7000,
                2500,
                500,
                0,
                [1],
                [2],
                [3],
                [4],
            )
            for index in range(1, 22)
        ]

        with patch(
            "builtins.input",
            side_effect=["n", "1", "y"],
        ), redirect_stdout(StringIO()):
            selected = select_banner(banners)

        self.assertIs(selected, banners[20])

    def test_all_banners_displays_and_selects_beyond_first_page(self):
        banners = [
            Banner(
                f"Banner {index}",
                7000,
                2500,
                500,
                0,
                [1],
                [2],
                [3],
                [4],
            )
            for index in range(1, 22)
        ]
        output = StringIO()

        with patch(
            "builtins.input",
            side_effect=["a", "21", "y"],
        ), redirect_stdout(output):
            selected = select_banner(banners)

        self.assertIs(selected, banners[20])
        self.assertIn("21. Banner 21", output.getvalue())

    def test_loader_uses_only_r1_and_preserves_japanese_name(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)
            for filename in (
                "GatyaDataSetR1.csv",
                "GatyaDataSetR2.csv",
                "GatyaDataSetR3.csv",
            ):
                (data_dir / filename).write_text(
                    "153,152,-1,\t// 0:NG【3.4.0】テストガチャ\n",
                    encoding="utf-8",
                )

            banners = load_all_banners(data_dir)

        self.assertEqual(len(banners), 1)
        self.assertIn("テストガチャ", banners[0].name)
        self.assertFalse(banners[0].pool.rates_configured)

    def test_manual_odds_update_gacha_thresholds(self):
        banner = Banner(
            "Test",
            7000,
            2500,
            500,
            0,
            [1],
            [2],
            [3],
            [4],
        )

        banner.set_rates(6500, 2500, 1000, 0)

        self.assertEqual(banner.pool.uber, 1000)
        self.assertEqual(Gacha(banner.pool, 1).rarity_from_score(9500), UBER)

    def test_cat_display_uses_base_name_but_search_keeps_aliases(self):
        self.assertEqual(CATS.display_name(51), "Fortune Teller Cat")
        self.assertEqual(CATS.search("Fisherman Cat", {51}), [(51, "Fortune Teller Cat")])

    def test_festival_picker_labels_distinguish_uberfest_and_epicfest(self):
        uberfest = Banner("超ネコ祭", None, None, None, None, [], [], [], [])
        epicfest = Banner("極ネコ祭", None, None, None, None, [], [], [], [])

        self.assertEqual(uberfest.display_name, "Uberfest (超ネコ祭)")
        self.assertEqual(epicfest.display_name, "Epicfest (極ネコ祭)")

    def test_reported_seed_matches_uberfest_pool_not_epicfest(self):
        banners = load_all_banners(ROOT / "data")
        uberfest = max(
            (
                banner for banner in banners
                if banner.name == "超ネコ祭"
                and {138, 158, 439, 361}.issubset(
                    banner.pool.get_slots(UBER)
                )
                and 441 not in banner.pool.get_slots(UBER)
                and 378 not in banner.pool.get_slots(UBER)
            ),
            key=lambda banner: len(banner.pool.get_slots(UBER)),
        )
        epicfest = max(
            (
                banner for banner in banners
                if banner.name == "極ネコ祭"
                and {138, 158, 439, 361, 441, 378}.issubset(
                    banner.pool.get_slots(UBER)
                )
            ),
            key=lambda banner: len(banner.pool.get_slots(UBER)),
        )

        expected = [138, 58, 51, 158, 147, 439, 361]
        epicfest_sequence = [138, 58, 51, 158, 147, 441, 378]
        for banner, expected_sequence in (
            (uberfest, expected),
            (epicfest, epicfest_sequence),
        ):
            banner.set_rates(6470, 2600, 900, 30)
            result = SeedScanner(banner.pool, rolls=7).scan_seed(7905195)
            self.assertEqual([roll.id for roll in result.rolls], expected_sequence)

    def test_tracks_are_adjacent_rng_paths_for_known_seed(self):
        pool = GachaPool(
            6500,
            2600,
            900,
            0,
            {
                RARE: list(range(1, 51)),
                SUPER: list(range(51, 81)),
                UBER: list(range(81, 91)),
            },
        )

        track_a, track_b = Tracks(pool, 123456789).simulate(2)

        self.assertEqual(
            [
                track_a[0].rarity_seed,
                track_a[0].slot_seed,
                track_b[0].rarity_seed,
                track_b[0].slot_seed,
                track_a[1].rarity_seed,
            ],
            [
                3620590185,
                265569449,
                265569449,
                348497673,
                348497673,
            ],
        )

    def test_duplicate_rare_rerolls_and_switches_track(self):
        pool = GachaPool(
            10000,
            0,
            0,
            0,
            {RARE: [10, 20], SUPER: [30], UBER: [40], 5: [50]},
        )
        path = TrackPath(pool, seed=1)

        first = path.roll()
        rerolled = path.roll()
        next_roll = path.roll()

        self.assertEqual((first.id, rerolled.id), (20, 10))
        self.assertTrue(rerolled.switch)
        self.assertEqual((next_roll.sequence, next_roll.track), (3, 1))

    def test_guaranteed_11th_draw_uses_alternate_track_afterward(self):
        pool = GachaPool(
            0,
            10000,
            0,
            0,
            {RARE: [10], SUPER: [30], UBER: [40, 41], 5: [50]},
        )
        seed = 123456789
        expected_tracks = Tracks(pool, seed).simulate(11)
        result = SeedScanner(
            pool,
            rolls=12,
            guaranteed_11=True,
        ).scan_seed(seed)

        guaranteed = result.rolls[10]
        following = result.rolls[11]
        expected_uber = pool.get_slots(UBER)[
            expected_tracks[0][10].rarity_seed % 2
        ]

        self.assertTrue(guaranteed.guaranteed)
        self.assertEqual((guaranteed.id, guaranteed.rarity), (expected_uber, UBER))
        self.assertEqual(guaranteed.track, 0)
        self.assertEqual(
            (following.id, following.track),
            (expected_tracks[1][10].id, 1),
        )

    def test_scanner_counts_ubers_in_overlapping_11_roll_windows(self):
        pool = GachaPool(
            6500,
            2600,
            900,
            0,
            {
                RARE: list(range(1, 51)),
                SUPER: list(range(51, 81)),
                UBER: list(range(81, 91)),
            },
        )

        result = SeedScanner(
            pool,
            rolls=22,
            guaranteed_11=True,
        ).scan_seed(1)

        self.assertEqual(
            (result.ubers, result.best11, result.best11_start, result.first_uber),
            (5, 3, 1, 2),
        )
        self.assertEqual(result.best11_window, result.rolls[:11])

    def test_odds_are_saved_and_reused_for_matching_pool(self):
        banner = Banner(
            "Test banner",
            None,
            None,
            None,
            None,
            [1],
            [2],
            [3],
            [4],
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            odds_path = Path(temp_dir) / "banner_odds.json"
            with patch("builtins.input", side_effect=["69.7", "25", "5", "0.3"]):
                prompt_banner_odds(banner, odds_path)

            same_banner = Banner(
                "Test banner",
                None,
                None,
                None,
                None,
                [1],
                [2],
                [3],
                [4],
            )
            self.assertEqual(
                load_banner_odds(same_banner, odds_path),
                (6970, 2500, 500, 30),
            )

            with patch("builtins.input", side_effect=[""]):
                prompt_banner_odds(same_banner, odds_path)

            self.assertEqual(same_banner.pool.rare, 6970)
            self.assertEqual(same_banner.pool.legend, 30)

            different_pool = Banner(
                "Test banner",
                None,
                None,
                None,
                None,
                [5],
                [2],
                [3],
                [4],
            )
            self.assertIsNone(load_banner_odds(different_pool, odds_path))

    def test_csv_export_contains_readable_result_columns_only(self):
        pool = GachaPool(
            0,
            10000,
            0,
            0,
            {RARE: [10], SUPER: [30], UBER: [40], 5: [50]},
        )
        scanner = SeedScanner(
            pool,
            rolls=11,
            guaranteed_11=True,
            banner_name="Test banner",
        )
        scanner.consider(scanner.scan_seed(123456789))
        scanner.scan_metadata = {
            "banner": "Test banner",
            "odds": {"rare": 0, "super": 10000, "uber": 0, "legend": 0},
            "start_seed": 123456789,
            "number_of_seeds": 1,
            "rolls_per_seed": 11,
            "guaranteed_11": True,
            "track_switching": True,
            "filters": {
                "ids": None,
                "within_rolls": None,
                "min_ubers": None,
                "min_best11": None,
            },
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "results.csv"
            self.assertEqual(scanner.export_csv(output_path), 1)

            with output_path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file))

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["Banner"], "Test banner")
        self.assertEqual(rows[0]["Type"], "top")
        self.assertEqual(rows[0]["Seed"], "123456789")
        self.assertEqual(rows[0]["Ubers"], "1")
        self.assertEqual(rows[0]["First Uber Roll"], "11")
        self.assertEqual(rows[0]["Uber Rolls"], "11")
        self.assertNotIn("Scan Start Seed", rows[0])
        self.assertNotIn("Seeds Scanned", rows[0])
        self.assertNotIn("Rolls Per Seed", rows[0])
        self.assertNotIn("Guaranteed 11th Draw", rows[0])
        self.assertNotIn("Roll History", rows[0])

    def test_csv_export_defaults_to_scan_results_filename(self):
        scanner = Mock()
        scanner.export_csv.return_value = 10
        output = StringIO()

        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("main.ROOT", Path(temp_dir)):
                with patch("builtins.input", side_effect=["", ""]):
                    with redirect_stdout(output):
                        export_scan_results(scanner)

            scanner.export_csv.assert_called_once_with(
                Path(temp_dir) / "scan_results.csv"
            )
        self.assertIn("Exported 10 seeds", output.getvalue())

    def test_csv_export_appends_new_scans_without_losing_existing_rows(self):
        pool = GachaPool(
            0,
            10000,
            0,
            0,
            {RARE: [10], SUPER: [30], UBER: [40], 5: [50]},
        )

        def make_scanner(seed):
            scanner = SeedScanner(pool, rolls=11, banner_name="Test banner")
            scanner.consider(scanner.scan_seed(seed))
            scanner.scan_metadata = {
                "banner": "Test banner",
                "rolls_per_seed": 11,
                "filters": {
                    "ids": None,
                    "within_rolls": None,
                    "min_ubers": None,
                    "min_best11": None,
                },
            }
            return scanner

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "results.csv"
            make_scanner(123456789).export_csv(output_path)
            make_scanner(987654321).export_csv(output_path)

            with output_path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file))

        self.assertEqual(len(rows), 2)
        self.assertEqual(
            {row["Seed"] for row in rows},
            {"123456789", "987654321"},
        )
        self.assertTrue(all(row["Banner"] == "Test banner" for row in rows))

    def test_csv_export_preserves_rows_from_the_previous_wide_format(self):
        old_columns = [
            "Result Type",
            "Seed",
            "Banner",
            "Rare Odds (%)",
            "Super Rare Odds (%)",
            "Uber Odds (%)",
            "Legend Odds (%)",
            "Scan Start Seed",
            "Seeds Scanned",
            "Rolls Per Seed",
            "Guaranteed 11th Draw",
            "Duplicate Rare Track Switching",
            "Filter Criteria",
            "Filter Matches",
            "Ubers",
            "Legends",
            "Longest Uber Streak",
            "Best Ubers in 11 Rolls",
            "First Uber Roll",
            "Uber Rolls",
            "Roll History",
        ]
        old_row = {
            "Result Type": "top",
            "Seed": "123",
            "Banner": "Older banner",
            "Ubers": "4",
            "Legends": "1",
            "Longest Uber Streak": "2",
            "Best Ubers in 11 Rolls": "3",
            "First Uber Roll": "2",
            "Uber Rolls": "2,5,7,9",
        }
        pool = GachaPool(
            0,
            10000,
            0,
            0,
            {RARE: [10], SUPER: [30], UBER: [40], 5: [50]},
        )
        scanner = SeedScanner(pool, rolls=11, banner_name="New banner")
        scanner.consider(scanner.scan_seed(987654321))
        scanner.scan_metadata = {
            "banner": "New banner",
            "rolls_per_seed": 11,
            "filters": {
                "ids": None,
                "within_rolls": None,
                "min_ubers": None,
                "min_best11": None,
            },
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "results.csv"
            with output_path.open("w", encoding="utf-8-sig", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=old_columns)
                writer.writeheader()
                writer.writerow(old_row)

            scanner.export_csv(output_path)

            with output_path.open(encoding="utf-8-sig", newline="") as file:
                reader = csv.DictReader(file)
                rows = list(reader)
                columns = reader.fieldnames

        self.assertEqual(len(rows), 2)
        self.assertIn("Best Ubers in 11 Rolls", columns)
        self.assertNotIn("Scan Start Seed", columns)
        self.assertEqual(rows[0]["Seed"], "123")
        self.assertEqual(rows[0]["Best Ubers in 11 Rolls"], "3")
        self.assertEqual(rows[1]["Seed"], "987654321")
        self.assertEqual(rows[1]["Best Ubers in 11 Rolls"], "")

    def test_parallel_scan_applies_guaranteed_11_draw_setting(self):
        banner = Banner(
            "Guaranteed test",
            0,
            10000,
            0,
            0,
            [10],
            [30],
            [40],
            [50],
        )
        scanner = SeedScanner(
            banner.pool,
            rolls=11,
            guaranteed_11=True,
        )

        with patch("sys.stdout", new=StringIO()):
            scanner.scan(
                start_seed=123456789,
                number_of_seeds=1,
                retain_all_results=True,
            )

        self.assertTrue(scanner.all_results[0].rolls[10].guaranteed)
        self.assertTrue(scanner.scan_metadata["guaranteed_11"])

    def test_invalid_manual_odds_are_reprompted(self):
        banner = Banner(
            "Test",
            7000,
            2500,
            500,
            0,
            [1],
            [2],
            [3],
            [4],
        )
        user_inputs = [
            "69.99",
            "25",
            "5",
            "0",
            "69.7",
            "25",
            "5",
            "0.3",
        ]

        with patch("builtins.input", side_effect=user_inputs):
            with redirect_stdout(StringIO()) as output:
                prompt_banner_odds(banner)

        self.assertIn("must total 100%", output.getvalue())
        self.assertEqual(banner.pool.rare, 6970)
        self.assertEqual(banner.pool.uber, 500)
        self.assertEqual(banner.pool.legend, 30)

    def test_percentage_input_converts_decimal_percent_to_internal_rate(self):
        with patch("builtins.input", side_effect=["0.001", "0.3"]):
            with redirect_stdout(StringIO()) as output:
                rate = prompt_percentage("Rate (%): ")

        self.assertIn("at most two decimal places", output.getvalue())
        self.assertEqual(rate, 30)

    def test_positive_odds_require_a_nonempty_rarity_pool(self):
        banner = Banner(
            "Test",
            7000,
            2500,
            500,
            0,
            [1],
            [2],
            [3],
            [],
        )

        with self.assertRaisesRegex(ValueError, "Legend Rare"):
            banner.set_rates(6970, 2500, 500, 30)

    def test_unconfigured_pool_cannot_roll(self):
        banner = Banner(
            "Test",
            None,
            None,
            None,
            None,
            [1],
            [2],
            [3],
            [4],
        )

        with self.assertRaisesRegex(ValueError, "not configured"):
            Gacha(banner.pool, 1).roll()

    def test_scan_filters_validate_banner_cats_and_accept_thresholds(self):
        banner = Banner(
            "Test",
            7000,
            2500,
            500,
            0,
            [0],
            [1],
            [2],
            [3],
        )

        with patch(
            "builtins.input",
            side_effect=["Macho Cat", "", "5", "2", "1"],
        ):
            filters = prompt_scan_filters(banner, rolls=11)

        self.assertEqual(filters, ([0], 5, 2, 1))

    def test_ambiguous_cat_name_shows_a_choice_menu(self):
        banner = Banner(
            "Test",
            7000,
            2500,
            500,
            0,
            [0],
            [1],
            [2],
            [3],
        )

        with patch(
            "builtins.input",
            side_effect=["Cat", "2", "", "5", "", ""],
        ), redirect_stdout(StringIO()):
            filters = prompt_scan_filters(banner, rolls=11)

        second_match_id = CATS.search("Cat", {0, 1, 2, 3})[1][0]
        self.assertEqual(filters, ([second_match_id], 5, None, None))

    def test_cat_database_searches_alternate_and_japanese_names(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_file = Path(temp_dir) / "cat_ids.csv"
            data_file.write_text(
                "7\tUR\tねこ武者\tSamurai Cat / Warrior Cat\n",
                encoding="utf-8",
            )
            database = CatDatabase()
            database.load(data_file)

        self.assertEqual(database.id("Warrior Cat"), 7)
        self.assertEqual(
            database.search("ねこ武者"),
            [(7, "Samurai Cat")],
        )
        self.assertEqual(database.search("samurai"), [(7, "Samurai Cat")])

    def test_match_result_requires_all_ids_within_limit(self):
        banner = Banner(
            "Test",
            7000,
            2500,
            500,
            0,
            [1],
            [2],
            [3],
            [4],
        )
        scanner = SeedScanner(banner.pool, rolls=2)
        result = scanner.scan_seed(1)
        first_id = result.rolls[0].id
        second_id = result.rolls[1].id

        found = match_result(
            result,
            ids=[first_id, second_id],
            within_rolls=2,
            min_ubers=0,
        )
        self.assertEqual(found, {first_id: 1, second_id: 2})
        self.assertIsNone(
            match_result(
                result,
                ids=[first_id, second_id],
                within_rolls=1,
            )
        )

    def test_scan_merges_results_from_multiple_batches(self):
        banner = Banner(
            "Test",
            7000,
            2500,
            500,
            0,
            [1],
            [2],
            [3],
            [4],
        )
        scanner = SeedScanner(banner.pool, rolls=1, keep_best=5)
        expected_seeds = {
            seed
            for seed in range(1, 502)
            if scanner.scan_seed(seed).rolls[0].id == 3
        }

        with patch("sys.stdout", new=StringIO()):
            scanner.scan(
                start_seed=1,
                number_of_seeds=501,
                ids=[3],
                within_rolls=1,
                retain_all_results=False,
            )

        self.assertEqual(
            {result.seed for result in scanner.all_results},
            expected_seeds,
        )
        self.assertEqual(len(scanner.results()), 5)
        self.assertTrue(
            all(
                hasattr(roll, "id") and hasattr(roll, "rarity")
                for result in scanner.all_results
                for roll in result.rolls
            )
        )

        with patch("sys.stdout", new=StringIO()):
            scanner.scan(
                start_seed=1,
                number_of_seeds=5,
                retain_all_results=False,
            )

        self.assertEqual(scanner.all_results, [])
        self.assertEqual(len(scanner.results()), 5)


if __name__ == "__main__":
    unittest.main()
