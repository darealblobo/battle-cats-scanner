import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.godfat_updater import (
    GodfatUpdateError,
    build_godfat_snapshot,
    refresh_godfat_data,
)
from main import main as run_main


def source_data(today):
    return {
        "cats": {
            31: {"name": ["Bodhisattva Cat", "Other Form"], "rarity": 3},
            38: {"name": ["Pogo Cat"], "rarity": 2},
        },
        "gacha": {100: {"cats": [31, 38]}},
        "events": {
            "current": {
                "start_on": today - timedelta(days=1),
                "end_on": today + timedelta(days=1),
                "name": "Current Banner",
                "id": 100,
                "rare": 6000,
                "supa": 2500,
                "uber": 1000,
                "guaranteed": True,
            },
            "expired": {
                "start_on": today - timedelta(days=3),
                "end_on": today - timedelta(days=2),
                "name": "Expired Banner",
                "id": 100,
                "rare": 6000,
                "supa": 2500,
                "uber": 1000,
            },
            "stale-ticket": {
                "start_on": today - timedelta(days=100),
                "end_on": today + timedelta(days=100),
                "name": "Stale Ticket Banner",
                "id": 100,
                "rare": 0,
                "supa": 0,
                "uber": 10000,
                "platinum": "platinum",
            },
        },
    }


class GodfatUpdaterTests(unittest.TestCase):
    def test_builds_scanner_snapshot_from_current_upstream_events(self):
        today = date(2026, 12, 6)

        snapshot = build_godfat_snapshot(source_data(today), today=today)

        self.assertEqual(snapshot["_meta"]["built_on"], "2026-12-06")
        self.assertEqual(snapshot["_meta"]["events_from"], "2026-11-26")
        self.assertEqual(
            snapshot["cats"],
            {
                "31": ["Bodhisattva Cat", 3],
                "38": ["Pogo Cat", 2],
            },
        )
        self.assertEqual(snapshot["gacha"], {"100": [31, 38]})
        self.assertEqual(
            list(snapshot["events"]),
            ["current"],
        )
        self.assertTrue(snapshot["events"]["current"]["guaranteed"])
        self.assertEqual(snapshot["events"]["current"]["start_on"], "2026-12-05")

    def test_refresh_writes_json_and_keeps_existing_file_on_invalid_source(self):
        today = date(2026, 12, 6)
        payload = yaml.safe_dump(source_data(today)).encode("utf-8")

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "godfat_bcen.json"
            with patch(
                "core.godfat_updater.urlopen",
                return_value=BytesIO(payload),
            ):
                self.assertTrue(
                    refresh_godfat_data(
                        path,
                        source_url="https://example.test/godfat.yaml",
                        today=today,
                    )
                )

            original = path.read_text(encoding="utf-8")
            self.assertEqual(json.loads(original)["events"].keys(), {"current"})

            with patch(
                "core.godfat_updater.urlopen",
                return_value=BytesIO(b"cats: []"),
            ):
                with self.assertRaises(GodfatUpdateError):
                    refresh_godfat_data(
                        path,
                        source_url="https://example.test/godfat.yaml",
                        today=today,
                    )

            self.assertEqual(path.read_text(encoding="utf-8"), original)

    def test_application_refreshes_before_loading_and_keeps_cache_offline(self):
        class StopAtBannerSelection(Exception):
            pass

        with patch(
            "main.refresh_godfat_data",
            side_effect=GodfatUpdateError("network unavailable"),
        ) as refresh:
            with patch("main.load_all_banners", return_value=[]) as load_banners:
                with patch(
                    "main.select_banner",
                    side_effect=StopAtBannerSelection,
                ):
                    output = StringIO()
                    with redirect_stdout(output):
                        with self.assertRaises(StopAtBannerSelection):
                            run_main()

        data_dir = ROOT / "data"
        refresh.assert_called_once_with(data_dir / "godfat_bcen.json")
        load_banners.assert_called_once_with(data_dir)
        self.assertIn("using the local cached file", output.getvalue())


if __name__ == "__main__":
    unittest.main()
