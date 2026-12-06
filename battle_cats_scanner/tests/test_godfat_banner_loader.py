import json
import sys
import tempfile
import unittest
import warnings
from contextlib import redirect_stdout
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.banner_loader import load_all_banners
from main import prompt_banner_odds, prompt_guaranteed_11, select_banner


def godfat_data(today=None):
    today = today or date.today()
    start = today - timedelta(days=1)
    end = today + timedelta(days=1)
    upcoming = today + timedelta(days=2)
    expired = today - timedelta(days=2)
    return {
        "_meta": {"built_on": today.isoformat()},
        "cats": {
            "31": ["Bodhisattva Cat", 3],
            "38": ["Pogo Cat", 2],
            "43": ["Ice Cat", 4],
            "449": ["Musashi Miyamoto", 5],
            "900001": ["Unlisted Cat", 2],
        },
        "gacha": {
            "100": [38, 31, 43, 449, 900001],
        },
        "events": {
            "running": {
                "start_on": start.isoformat(),
                "end_on": end.isoformat(),
                "name": "Running Banner",
                "id": 100,
                "rare": 6000,
                "supa": 2500,
                "uber": 1000,
            },
            "upcoming": {
                "start_on": upcoming.isoformat(),
                "end_on": (upcoming + timedelta(days=3)).isoformat(),
                "name": "Upcoming Banner",
                "id": 100,
                "rare": 7000,
                "supa": 2000,
                "uber": 1000,
                "guaranteed": True,
            },
            "expired": {
                "start_on": (expired - timedelta(days=1)).isoformat(),
                "end_on": expired.isoformat(),
                "name": "Expired Banner",
                "id": 100,
                "rare": 6000,
                "supa": 2500,
                "uber": 1000,
            },
            "step-up": {
                "start_on": start.isoformat(),
                "end_on": end.isoformat(),
                "name": "Step-up Banner",
                "id": 999,
                "rare": 6000,
                "supa": 2500,
                "uber": 1000,
                "step_up": True,
            },
            "ticket": {
                "start_on": start.isoformat(),
                "end_on": end.isoformat(),
                "name": "Ticket Banner",
                "id": 999,
                "rare": 0,
                "supa": 0,
                "uber": 10000,
                "platinum": "platinum",
            },
        },
    }


class GodfatBannerLoaderTests(unittest.TestCase):
    def test_prefers_local_json_and_imports_current_and_upcoming_banners(self):
        today = date.today()
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "godfat_bcen.json").write_text(
                json.dumps(godfat_data(today)),
                encoding="utf-8",
            )
            (folder / "GatyaDataSetR1.csv").write_text(
                "37,-1\t//: Legacy Banner\n",
                encoding="utf-8",
            )

            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                banners = load_all_banners(folder)

        self.assertEqual(len(banners), 3)
        running, upcoming = banners[:2]
        self.assertEqual(
            running.name,
            "Running Banner "
            f"({(today - timedelta(days=1)).isoformat()} to "
            f"{(today + timedelta(days=1)).isoformat()})",
        )
        self.assertEqual(
            upcoming.name,
            "Upcoming Banner "
            f"({(today + timedelta(days=2)).isoformat()} to "
            f"{(today + timedelta(days=5)).isoformat()})",
        )
        self.assertEqual(running.pool.get_slots(2), [37, 900000])
        self.assertEqual(running.pool.get_slots(3), [30])
        self.assertEqual(running.pool.get_slots(4), [42])
        self.assertEqual(running.pool.get_slots(5), [448])
        self.assertEqual(
            (running.pool.rare, running.pool.super, running.pool.uber, running.pool.legend),
            (6000, 2500, 1000, 500),
        )
        self.assertTrue(running.pool.rates_configured)
        self.assertTrue(
            any("game ID 900000" in str(item.message) for item in caught)
        )
        self.assertEqual(
            (
                upcoming.pool.rare,
                upcoming.pool.super,
                upcoming.pool.uber,
                upcoming.pool.legend,
            ),
            (7000, 2000, 1000, 0),
        )
        self.assertFalse(running._godfat_guaranteed)
        self.assertTrue(upcoming._godfat_guaranteed)
        self.assertEqual(banners[2].name, "Legacy Banner")
        self.assertEqual(banners[2]._banner_source, "r1")

    def test_warns_and_skips_step_up_and_ticket_only_events(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            file = Path(temp_dir) / "godfat_bcen.json"
            file.write_text(json.dumps(godfat_data()), encoding="utf-8")

            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                banners = load_all_banners(file.parent)

        warning_text = "\n".join(str(item.message) for item in caught)
        self.assertEqual(len(banners), 2)
        self.assertIn("Skipping step-up Godfat event 'Step-up Banner'", warning_text)
        self.assertIn("Skipping ticket-only Godfat event 'Ticket Banner'", warning_text)

    def test_picker_starts_with_new_banners_and_pages_the_r1_list_on_request(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "godfat_bcen.json").write_text(
                json.dumps(godfat_data()),
                encoding="utf-8",
            )
            (folder / "GatyaDataSetR1.csv").write_text(
                "".join(
                    f"37,-1\t//: Legacy Banner {index}\n"
                    for index in range(22)
                ),
                encoding="utf-8",
            )
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                banners = load_all_banners(folder)

            output = StringIO()
            with patch(
                "builtins.input",
                side_effect=["o", "n", "23", "y"],
            ), redirect_stdout(output):
                selected = select_banner(banners)

        printed = output.getvalue()
        self.assertEqual(selected.name, "Legacy Banner 20")
        self.assertLess(
            printed.index("Available Godfat banners"),
            printed.index("Available R1 banners"),
        )
        self.assertIn("page 1/2", printed)
        self.assertIn("page 2/2", printed)

    def test_imported_odds_bypass_manual_prompt_and_saved_odds(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            file = Path(temp_dir) / "godfat_bcen.json"
            file.write_text(json.dumps(godfat_data()), encoding="utf-8")
            banner = load_all_banners(file.parent)[0]
            odds_file = Path(temp_dir) / "banner_odds.json"
            output = StringIO()

            with patch("builtins.input", side_effect=AssertionError("unexpected prompt")):
                with redirect_stdout(output):
                    prompt_banner_odds(banner, odds_file)

        self.assertIn("Using imported rarity odds", output.getvalue())
        self.assertFalse(odds_file.exists())
        self.assertEqual(banner.pool.legend, 500)

    def test_imported_guarantee_bypasses_prompt_but_r1_still_prompts(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            file = Path(temp_dir) / "godfat_bcen.json"
            file.write_text(json.dumps(godfat_data()), encoding="utf-8")
            banners = load_all_banners(file.parent)
            output = StringIO()

            with patch("builtins.input", side_effect=AssertionError("unexpected prompt")):
                with redirect_stdout(output):
                    self.assertTrue(prompt_guaranteed_11(banners[1]))
                    self.assertFalse(prompt_guaranteed_11(banners[0]))

            file.unlink()
            (file.parent / "GatyaDataSetR1.csv").write_text(
                "37,-1\t//: Legacy Banner\n",
                encoding="utf-8",
            )
            r1_banner = load_all_banners(file.parent)[0]
            with patch("builtins.input", side_effect=["y"]):
                self.assertTrue(prompt_guaranteed_11(r1_banner))

        self.assertIn("guarantee setting: active", output.getvalue())
        self.assertIn("guarantee setting: not active", output.getvalue())

    def test_uses_r1_csv_when_local_json_is_absent(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            file = Path(temp_dir) / "GatyaDataSetR1.csv"
            file.write_text("37,-1\t//: Legacy Banner\n", encoding="utf-8")

            banners = load_all_banners(file.parent)

        self.assertEqual(len(banners), 1)
        self.assertEqual(banners[0].name, "Legacy Banner")
        self.assertEqual(banners[0].pool.get_slots(2), [37])
        self.assertFalse(banners[0].pool.rates_configured)

    def test_malformed_local_json_does_not_fall_back_to_csv(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "godfat_bcen.json").write_text("{invalid", encoding="utf-8")
            (folder / "GatyaDataSetR1.csv").write_text(
                "37,-1\t//: Legacy Banner\n",
                encoding="utf-8",
            )

            with self.assertRaises(json.JSONDecodeError):
                load_all_banners(folder)

    def test_invalid_json_structure_does_not_fall_back_to_csv(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            (folder / "godfat_bcen.json").write_text(
                json.dumps({"cats": [], "gacha": {}, "events": {}}),
                encoding="utf-8",
            )
            (folder / "GatyaDataSetR1.csv").write_text(
                "37,-1\t//: Legacy Banner\n",
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "'cats' must be an object"):
                load_all_banners(folder)


if __name__ == "__main__":
    unittest.main()
