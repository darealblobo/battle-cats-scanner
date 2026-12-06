"""
rng.py

Battle Cats 32-bit Xorshift RNG

Ported from the battle-cats-rolls Ruby implementation.
"""

MASK = 0xFFFFFFFF


class BattleCatsRNG:
    def __init__(self, seed: int):
        self.seed = seed & MASK

    def next_seed(self) -> int:
        """Advance the RNG and return the new seed."""
        x = self.seed

        x ^= (x << 13) & MASK
        x ^= (x >> 17)
        x ^= (x << 15) & MASK

        self.seed = x & MASK
        return self.seed

    def randint(self, maximum: int) -> int:
        """
        Returns a number between 0 and maximum-1.
        Equivalent to Ruby's % maximum.
        """
        return self.next_seed() % maximum

    def random_float(self) -> float:
        """
        Returns a float between 0.0 and 1.0.
        """
        return self.next_seed() / MASK

    def skip(self, amount: int):
        """Skip forward N RNG calls."""
        for _ in range(amount):
            self.next_seed()

    def copy(self):
        """Clone the RNG."""
        return BattleCatsRNG(self.seed)

    def __repr__(self):
        return f"BattleCatsRNG(seed={self.seed})"