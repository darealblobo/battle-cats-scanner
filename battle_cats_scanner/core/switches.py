from core.gacha import RARE


class Switches:

    def __init__(self, pool):
        self.pool = pool

    def check(self, current_cat, next_cat):
        """
        Returns True if rolling next_cat after current_cat
        causes a track switch.

        A consecutive duplicate rare cat is rerolled and can change tracks.
        """

        return (
            current_cat.rarity == RARE
            and next_cat.rarity == RARE
            and current_cat.id == next_cat.id
            and current_cat.id > 0
        )