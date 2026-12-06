from collections import deque

from core.gacha import BASE, Gacha, LEGEND, RARE, SUPER, UBER


class Tracks:
    def __init__(self, pool, seed):
        self.gacha = Gacha(pool, seed)
        self.sequence = 1

    def roll(self):
        result = self.gacha.roll_both(self.sequence)
        self.sequence += 1
        return result

    def roll_seeds(self):
        result = self.gacha.roll_both_seeds()
        self.sequence += 1
        return result

    def simulate(self, rolls):
        result_a = []
        result_b = []

        for _ in range(rolls):
            cat_a, cat_b = self.roll()
            result_a.append(cat_a)
            result_b.append(cat_b)

        return result_a, result_b


class TrackPath:
    def __init__(self, pool, seed, track_switching=True):
        self.tracks = Tracks(pool, seed)
        self.track_switching = track_switching
        self.position = 1
        self.track = 0
        self.last_roll = None
        self._last_roll_id = None
        self._rows = deque()
        self._first_sequence = 1

    def roll_summary(self, guaranteed=False):
        while self.tracks.sequence <= self.position:
            self._rows.append(self.tracks.roll_seeds())

        if self.position < self._first_sequence:
            raise RuntimeError("Track positions must advance monotonically.")

        row = self._rows[self.position - self._first_sequence]
        rarity_seed = row[self.track]
        slot_seed = row[self.track + 1] if self.track == 0 else row[2]
        score = rarity_seed % BASE
        pool = self.tracks.gacha.pool

        if not pool.rates_configured:
            rarity = self.tracks.gacha.rarity_from_score(score)
        elif score < pool.rare:
            rarity = RARE
        elif score < pool.rare + pool.super:
            rarity = SUPER
        elif score < pool.rare + pool.super + pool.uber:
            rarity = UBER
        else:
            rarity = LEGEND

        slots = pool.get_slots(rarity)
        slot = slot_seed % len(slots) if slots else 0
        cat_id = slots[slot] if slots else -1
        roll_track = self.track
        steps = 0
        switched = False
        was_guaranteed = False

        if guaranteed:
            uber_slots = pool.get_slots(UBER)
            if not uber_slots:
                raise ValueError(
                    "A guaranteed 11-draw requires Uber cats in the banner."
                )
            cat_id = uber_slots[rarity_seed % len(uber_slots)]
            rarity = UBER
            was_guaranteed = True
            self.track ^= 1
        else:
            if (
                self.track_switching
                and self._last_roll_id is not None
                and rarity == RARE
                and cat_id == self._last_roll_id
                and cat_id > 0
            ):
                rare_slots = pool.get_slots(RARE)
                if len(set(rare_slots)) >= 2:
                    rerolling_slots = list(rare_slots)
                    next_seed = slot_seed
                    for reroll_step in range(1, rare_slots.count(cat_id) + 1):
                        next_seed = self.tracks.gacha.advance_seed_value(next_seed)
                        rerolling_slots.pop(slot)
                        if not rerolling_slots:
                            break

                        slot = next_seed % len(rerolling_slots)
                        rerolled_id = rerolling_slots[slot]
                        if rerolled_id != cat_id:
                            cat_id = rerolled_id
                            slot_seed = next_seed
                            steps = reroll_step
                            switched = True
                            break

            if steps:
                self.position += (roll_track + steps) // 2 + 1
                self.track = ((roll_track + steps - 1) ^ 1) & 1
            else:
                self.position += 1

        self._last_roll_id = cat_id
        self._discard_passed_rows()
        return cat_id, rarity, roll_track, was_guaranteed, switched

    def _cat_at(self, sequence, track):
        while self.tracks.sequence <= sequence:
            self._rows.append(self.tracks.roll_seeds())

        if sequence < self._first_sequence:
            raise RuntimeError("Track positions must advance monotonically.")

        row = self._rows[sequence - self._first_sequence]
        rarity_seed = row[track]
        slot_seed = row[track + 1] if track == 0 else row[2]
        rarity = self.tracks.gacha.rarity_from_score(rarity_seed % BASE)
        cat = self.tracks.gacha.new_cat(rarity, slot_seed, rarity_seed)
        cat.sequence = sequence
        cat.track = track
        return cat

    def _discard_passed_rows(self):
        while self._rows and self._first_sequence < self.position:
            self._rows.popleft()
            self._first_sequence += 1
        if not self._rows:
            self._first_sequence = self.position

    def roll(self, guaranteed=False):
        cat = self._cat_at(self.position, self.track)

        if guaranteed:
            cat = self.tracks.gacha.guaranteed_uber(cat)
            self.track ^= 1
        else:
            if (
                self.track_switching
                and self._last_roll_id is not None
                and cat.rarity == RARE
                and cat.id == self._last_roll_id
                and cat.id > 0
            ):
                cat = self.tracks.gacha.reroll_rare(cat)

            if cat.steps:
                self.position += (self.track + cat.steps) // 2 + 1
                self.track = ((self.track + cat.steps - 1) ^ 1) & 1
            else:
                self.position += 1

        self.last_roll = cat
        self._last_roll_id = cat.id
        self._discard_passed_rows()
        return cat
