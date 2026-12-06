UBER_SCORE = 100
LEGEND_SCORE = 300
BEST11_SCORE = 60
UBER_STREAK_SCORE = 40


class SeedResult:

    def __init__(
        self,
        seed,
        ubers,
        legends,
        longest_streak,
        best11,
        first_uber,
        uber_positions,
        best11_start,
        best11_window,
        rolls,
        roll_count=None,
    ):

        self.seed = seed
        self.ubers = ubers
        self.legends = legends
        self.longest_streak = longest_streak
        self.best11 = best11
        self.first_uber = first_uber
        self.uber_positions = uber_positions
        self.best11_start = best11_start
        self.best11_window = best11_window
        self.rolls = rolls
        self.roll_count = (
            roll_count
            if roll_count is not None
            else len(rolls) if rolls is not None else None
        )

    def score(self):
        """
        Returns a weighted score used for ranking seeds.

        Higher is better.
        """

        best11_score = (
            self.best11 * BEST11_SCORE
            if self.roll_count is None or self.roll_count > 11
            else 0
        )
        lucky_score = (
            self.ubers * UBER_SCORE
            + self.legends * LEGEND_SCORE
            + best11_score
            + self.longest_streak * UBER_STREAK_SCORE
        )

        return (
            lucky_score,
            self.legends,
            self.ubers,
            self.best11 if self.roll_count is None or self.roll_count > 11 else 0,
            self.longest_streak,
            -self.first_uber,
        )