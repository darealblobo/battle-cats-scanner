from dataclasses import dataclass
from typing import Optional

RARE = 2
SUPER = 3
UBER = 4
LEGEND = 5

BASE = 10000


@dataclass
class Cat:
    id: int
    rarity: int

    rarity_seed: int = 0
    score: int = 0

    slot_seed: int = 0
    slot: int = 0

    sequence: int = 0
    track: int = 0

    steps: int = 0

    next: Optional["Cat"] = None
    parent: Optional["Cat"] = None

    rerolled: Optional["Cat"] = None
    guaranteed: Optional["Cat"] = None

    switch: bool = False
    was_guaranteed: bool = False


class GachaPool:

    def __init__(self,
                 rare_rate,
                 super_rate,
                 uber_rate,
                 legend_rate,
                 slots):

        self.slots = slots
        self.rare = None
        self.super = None
        self.uber = None
        self.legend = None
        self.rates_configured = False

        rates = (rare_rate, super_rate, uber_rate, legend_rate)
        if all(rate is None for rate in rates):
            return
        if any(rate is None for rate in rates):
            raise ValueError("All four rarity rates must be provided together.")

        self.set_rates(*rates)

    def set_rates(self, rare, super_, uber, legend):
        rates = (rare, super_, uber, legend)

        if any(not isinstance(rate, int) or isinstance(rate, bool) for rate in rates):
            raise ValueError("Rarity rates must be whole numbers.")
        if any(rate < 0 for rate in rates):
            raise ValueError("Rarity rates cannot be negative.")
        if sum(rates) != BASE:
            raise ValueError(f"Rarity rates must add up to {BASE}.")

        rarity_rates = (
            (RARE, rare, "Rare"),
            (SUPER, super_, "Super Rare"),
            (UBER, uber, "Uber Rare"),
            (LEGEND, legend, "Legend Rare"),
        )
        missing_pools = [
            name
            for rarity, rate, name in rarity_rates
            if rate > 0 and not self.get_slots(rarity)
        ]
        if missing_pools:
            names = ", ".join(missing_pools)
            raise ValueError(
                f"Positive odds require cats in the matching banner pool: {names}."
            )

        self.rare, self.super, self.uber, self.legend = rates
        self.rates_configured = True

    def get_slots(self, rarity):

        return self.slots.get(rarity, [])


class Gacha:

    def __init__(self, pool: GachaPool, seed: int):

        self.pool = pool

        self.seed = seed & 0xffffffff

        self.last_roll = None
        self.last_both = [None, None]

        self.advance_seed()

    # -----------------------
    # RNG
    # -----------------------

    def _shift(self, value, direction, bits):

        if direction == "<<":
            value ^= (value << bits) & 0xffffffff
        else:
            value ^= (value >> bits)

        return value & 0xffffffff

    def advance_seed_value(self, seed):

        mask = 0xffffffff
        seed ^= (seed << 13) & mask
        seed &= mask
        seed ^= seed >> 17
        seed &= mask
        seed ^= (seed << 15) & mask
        return seed & mask

    def retreat_seed_value(self, seed):

        seed = self._shift(seed, "<<", 15)
        seed = self._shift(seed, "<<", 30)

        seed = self._shift(seed, ">>", 17)

        seed = self._shift(seed, "<<", 13)
        seed = self._shift(seed, "<<", 26)

        return seed & 0xffffffff

    def advance_seed(self):

        self.seed = self.advance_seed_value(self.seed)
        return self.seed

    def retreat_seed(self):

        self.seed = self.retreat_seed_value(self.seed)
        return self.seed

    # -----------------------
    # rarity
    # -----------------------

    def rarity_from_score(self, score):

        if not self.pool.rates_configured:
            raise ValueError(
                "Gacha pool odds are not configured. "
                f"Set rarity rates totaling {BASE} before rolling."
            )

        rare_super = self.pool.rare + self.pool.super

        if score < self.pool.rare:
            return RARE

        if score < rare_super:
            return SUPER

        if score < rare_super + self.pool.uber:
            return UBER

        return LEGEND

    # -----------------------
    # cat generation
    # -----------------------

    def new_cat(self,
                rarity,
                slot_seed,
                rarity_seed):

        slots = self.pool.get_slots(rarity)

        if len(slots) == 0:

            return Cat(
                id=-1,
                rarity=rarity,
                rarity_seed=rarity_seed,
                score=rarity_seed % BASE,
                slot_seed=slot_seed,
            )

        slot = slot_seed % len(slots)

        return Cat(

            id=slots[slot],
            rarity=rarity,

            rarity_seed=rarity_seed,
            score=rarity_seed % BASE,

            slot_seed=slot_seed,
            slot=slot

        )

    # -----------------------
    # roll
    # -----------------------

    def roll(self):

        rarity_seed = self.seed

        self.advance_seed()

        score = rarity_seed % BASE

        rarity = self.rarity_from_score(score)

        slot_seed = self.seed

        self.advance_seed()

        cat = self.new_cat(

            rarity,
            slot_seed,
            rarity_seed

        )

        self.last_roll = cat

        return cat

    # -----------------------
    # Track A/B
    # -----------------------

    def roll_fast(self):

        rarity_seed = self.seed
        self.advance_seed()

        score = rarity_seed % BASE
        rarity = self.rarity_from_score(score)

        slot_seed = self.seed
        self.advance_seed()

        slots = self.pool.get_slots(rarity)

        if slots:
            cat_id = slots[slot_seed % len(slots)]
        else:
            cat_id = -1

        return cat_id, rarity

    def roll_both(self, sequence):

        a_rarity_seed, b_rarity_seed, b_slot_seed = self.roll_both_seeds()
        a_slot_seed = b_rarity_seed

        a = self.new_cat(
            self.rarity_from_score(a_rarity_seed % BASE),
            a_slot_seed,
            a_rarity_seed,
        )
        b = self.new_cat(
            self.rarity_from_score(b_rarity_seed % BASE),
            b_slot_seed,
            b_rarity_seed,
        )

        a.track = 0
        b.track = 1

        a.sequence = sequence
        b.sequence = sequence

        self.last_both = [a, b]

        return a, b

    def roll_both_seeds(self):
        a_rarity_seed = self.seed
        b_rarity_seed = self.advance_seed()
        b_slot_seed = self.advance_seed()
        return a_rarity_seed, b_rarity_seed, b_slot_seed

    def reroll_rare(self, cat):
        if cat.rarity != RARE or cat.id <= 0:
            return cat

        slots = list(self.pool.get_slots(RARE))
        if len(set(slots)) < 2:
            return cat

        rerolling_slots = slots[:]
        next_seed = cat.slot_seed
        slot = cat.slot

        for steps in range(1, slots.count(cat.id) + 1):
            next_seed = self.advance_seed_value(next_seed)
            rerolling_slots.pop(slot)
            if not rerolling_slots:
                return cat

            slot = next_seed % len(rerolling_slots)
            cat_id = rerolling_slots[slot]
            if cat_id != cat.id:
                rerolled = Cat(
                    id=cat_id,
                    rarity=cat.rarity,
                    rarity_seed=cat.rarity_seed,
                    score=cat.score,
                    slot_seed=next_seed,
                    slot=slot,
                    sequence=cat.sequence,
                    track=cat.track,
                    steps=steps,
                    switch=True,
                )
                cat.rerolled = rerolled
                return rerolled

        return cat

    def guaranteed_uber(self, cat):
        if not self.pool.get_slots(UBER):
            raise ValueError("A guaranteed 11-draw requires Uber cats in the banner.")

        guaranteed = self.new_cat(
            UBER,
            cat.rarity_seed,
            cat.rarity_seed,
        )
        guaranteed.sequence = cat.sequence
        guaranteed.track = cat.track
        guaranteed.was_guaranteed = True
        return guaranteed