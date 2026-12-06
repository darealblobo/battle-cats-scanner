import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from core.banner import Banner
from core.cat_database import CATS
from main import select_banner


def make_banner(name, rare_ids=None):
    return Banner(
        name,
        None,
        None,
        None,
        None,
        rare_ids or [],
        [],
        [],
        [],
    )


class BannerPickerTests(unittest.TestCase):
    def test_page_numbers_keep_the_original_catalog_numbers(self):
        banners = [make_banner(f"Banner {index}") for index in range(1, 81)]
        output = StringIO()

        with patch(
            "builtins.input",
            side_effect=["n", "n", "n", "61", "y"],
        ), redirect_stdout(output):
            selected = select_banner(banners)

        self.assertIs(selected, banners[60])
        self.assertIn("61. Banner 61", output.getvalue())
        self.assertIn("80. Banner 80", output.getvalue())

    def test_cat_search_shows_and_accepts_original_banner_number(self):
        cat_id = 153
        cat_name = CATS.display_name(cat_id)
        banners = [
            make_banner(
                f"Banner {index}",
                rare_ids=[cat_id] if index == 23 else [],
            )
            for index in range(1, 41)
        ]
        output = StringIO()

        with patch(
            "builtins.input",
            side_effect=[cat_name, "23", "y"],
        ), redirect_stdout(output):
            selected = select_banner(banners)

        self.assertIs(selected, banners[22])
        self.assertIn("23. Banner 23", output.getvalue())


if __name__ == "__main__":
    unittest.main()
