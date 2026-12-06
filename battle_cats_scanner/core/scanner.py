from array import array
from collections import deque
import heapq
import multiprocessing as mp
import sys
import threading
import time
from pathlib import Path
from typing import NamedTuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.gacha import UBER, LEGEND
from core.scanner_result import SeedResult
from core.scanner_summary import print_summary
from core.scanner_search import find_cat
from core.scanner_search import search as search_results
from core.scanner_export import export_csv
from core.tracks import TrackPath


SCAN_BATCH_SIZE = 500


class RollSummary(NamedTuple):
    id: int
    rarity: int
    track: int = 0
    guaranteed: bool = False
    switched: bool = False


class RollHistory:
    def __init__(self):
        self._values = array("I")
        self._tracks = bytearray()
        self._flags = bytearray()

    def append(self, cat_id, rarity, track, guaranteed, switched):
        self._values.append((cat_id << 3) | rarity)
        self._tracks.append(track)
        flags = int(guaranteed) | (int(switched) << 1)
        self._flags.append(flags)

    def __len__(self):
        return len(self._values)

    def __iter__(self):
        for index in range(len(self)):
            yield self[index]

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[i] for i in range(*index.indices(len(self)))]

        value = self._values[index]
        flags = self._flags[index]
        return RollSummary(
            value >> 3,
            value & 7,
            self._tracks[index],
            bool(flags & 1),
            bool(flags & 2),
        )

    @staticmethod
    def pack_summary(cat_id, rarity, track, guaranteed, switched):
        flags = (int(guaranteed) << 5) | (int(switched) << 4)
        return (cat_id << 6) | flags | (track << 3) | rarity

    @staticmethod
    def unpack_summary(value):
        return RollSummary(
            value >> 6,
            value & 7,
            (value >> 3) & 1,
            bool(value & (1 << 5)),
            bool(value & (1 << 4)),
        )


def _scan_worker(args):

    (
        pool,
        rolls,
        keep_best,
        start_seed,
        count,
        ids,
        within_rolls,
        min_ubers,
        min_best11,
        retain_all_results,
        guaranteed_11,
        track_switching,
    ) = args

    scanner = SeedScanner(
        pool=pool,
        rolls=rolls,
        keep_best=keep_best,
        guaranteed_11=guaranteed_11,
        track_switching=track_switching,
    )
    if ids is not None:
        ids = frozenset(ids)

    end = start_seed + count
    has_filter = (
        ids is not None
        or min_ubers is not None
        or min_best11 is not None
    )
    summary_results = {}

    for seed in range(start_seed, end):

        if retain_all_results:
            result = scanner.scan_seed(seed)
            found_ids = None
        else:
            result, found_ids = scanner._scan_seed(
                seed,
                collect_details=False,
                ids=ids,
                within_rolls=within_rolls,
            )

        scanner.consider_summary_result(result, summary_results)

        if retain_all_results:
            scanner.consider(result, retain=True)
            continue

        retain_result = has_filter and (
            (min_ubers is None or result.ubers >= min_ubers)
            and (min_best11 is None or result.best11 >= min_best11)
            and (
                ids is None
                or all(cat_id in found_ids for cat_id in ids)
            )
        )
        if retain_result:
            scanner.all_results.append(scanner.scan_seed(seed))

        scanner.consider(result, retain=False)

    return scanner.best, scanner.all_results, summary_results, count


class SeedScanner:

    def __init__(
        self,
        pool,
        rolls,
        keep_best=100,
        guaranteed_11=False,
        track_switching=True,
        banner_name="",
    ):

        self.pool = pool
        self.rolls = rolls
        self.keep_best = keep_best
        self.guaranteed_11 = guaranteed_11
        self.track_switching = track_switching
        self.banner_name = banner_name

        self.best = []
        self.all_results = []
        self.summary_results = {}
        self.scan_metadata = {}

    def scan_seed(self, seed):
        result, _ = self._scan_seed(seed, collect_details=True)
        return result

    def _scan_seed(
        self,
        seed,
        collect_details,
        ids=None,
        within_rolls=None,
    ):

        path = TrackPath(
            self.pool,
            seed,
            track_switching=self.track_switching,
        )

        ubers = 0
        legends = 0
        streak = 0
        longest = 0
        first_uber = self.rolls + 1
        uber_positions = [] if collect_details else None
        history = deque(maxlen=11)
        all_rolls = RollHistory() if collect_details else None
        best11_window = [] if collect_details else None
        required_ids = (
            ids if isinstance(ids, (set, frozenset)) else set(ids)
        ) if ids is not None else None
        found_ids = {} if required_ids is not None else None
        current11 = 0
        best11 = 0
        best11_start = 1

        for roll in range(1, self.rolls + 1):
            guaranteed = self.guaranteed_11 and roll % 11 == 0
            if collect_details:
                cat = path.roll(guaranteed=guaranteed)
                cat_id = cat.id
                rarity = cat.rarity
                track = cat.track
                was_guaranteed = cat.was_guaranteed
                switched = cat.switch
            else:
                (
                    cat_id,
                    rarity,
                    track,
                    was_guaranteed,
                    switched,
                ) = path.roll_summary(guaranteed=guaranteed)

            if all_rolls is not None:
                all_rolls.append(
                    cat_id,
                    rarity,
                    track,
                    was_guaranteed,
                    switched,
                )

            if (
                required_ids is not None
                and (within_rolls is None or roll <= within_rolls)
                and cat_id in required_ids
                and cat_id not in found_ids
            ):
                found_ids[cat_id] = roll

            if collect_details:
                packed_summary = RollHistory.pack_summary(
                    cat_id,
                    rarity,
                    track,
                    was_guaranteed,
                    switched,
                )
                previous_rarity = history[0] & 7 if len(history) == history.maxlen else None
                history.append(packed_summary)
            else:
                previous_rarity = history[0] if len(history) == history.maxlen else None
                history.append(rarity)

            if previous_rarity == UBER:
                current11 -= 1
            if rarity == UBER:
                current11 += 1

            if current11 > best11:
                best11 = current11
                best11_start = roll - len(history) + 1
                if collect_details:
                    best11_window = [
                        RollHistory.unpack_summary(value)
                        for value in history
                    ]

            if rarity == UBER:
                ubers += 1
                streak += 1
                longest = max(longest, streak)
                if first_uber == self.rolls + 1:
                    first_uber = roll
                if uber_positions is not None:
                    uber_positions.append(roll)
            else:
                streak = 0

            if rarity == LEGEND:
                legends += 1

        return (
            SeedResult(
                seed=seed,
                ubers=ubers,
                legends=legends,
                longest_streak=longest,
                best11=best11,
                first_uber=first_uber,
                uber_positions=uber_positions,
                best11_start=best11_start,
                best11_window=best11_window,
                rolls=all_rolls,
                roll_count=self.rolls,
            ),
            found_ids,
        )

    def consider(self, result, retain=True):

        if retain:
            self.all_results.append(result)

        item = (
            result.score(),
            result.seed,
            result,
        )

        if len(self.best) < self.keep_best:

            heapq.heappush(
                self.best,
                item,
            )

            return

        if item > self.best[0]:

            heapq.heapreplace(
                self.best,
                item,
            )

    @staticmethod
    def consider_summary_result(result, summary_results):
        score = result.score()
        metric_values = {
            "ubers": result.ubers,
            "legends": result.legends,
            "longest_streak": result.longest_streak,
            "earliest_uber": -result.first_uber,
        }
        if result.roll_count is None or result.roll_count > 11:
            metric_values["best11"] = result.best11

        for metric, value in metric_values.items():
            candidate = ((value, score), result)
            current = summary_results.get(metric)
            if current is None or candidate[0] > current[0]:
                summary_results[metric] = candidate

    def restore_roll_details(self):
        detailed_results = {
            result.seed: result
            for result in self.all_results
        }

        def detailed_result(result):
            if result.rolls is not None:
                return result
            if result.seed not in detailed_results:
                detailed_results[result.seed] = self.scan_seed(result.seed)
            return detailed_results[result.seed]

        self.best = [
            (score, seed, detailed_result(result))
            for score, seed, result in self.best
        ]
        self.summary_results = {
            metric: (key, detailed_result(result))
            for metric, (key, result) in self.summary_results.items()
        }

    def scan(
        self,
        start_seed,
        number_of_seeds,
        ids=None,
        within_rolls=None,
        min_ubers=None,
        min_best11=None,
        retain_all_results=True,
    ):

                if hasattr(sys.stdout, "reconfigure"):
                    sys.stdout.reconfigure(encoding="utf-8")

                if start_seed < 0:
                    raise ValueError("start_seed cannot be negative.")
                if number_of_seeds <= 0:
                    raise ValueError("number_of_seeds must be positive.")
                if start_seed + number_of_seeds > 0x100000000:
                    raise ValueError("The scan range exceeds the 32-bit seed space.")
                if within_rolls is not None and not 1 <= within_rolls <= self.rolls:
                    raise ValueError("within_rolls must be between 1 and rolls.")
                if min_ubers is not None and min_ubers < 0:
                    raise ValueError("min_ubers cannot be negative.")
                if min_ubers is not None and min_ubers > self.rolls:
                    raise ValueError("min_ubers cannot exceed rolls.")
                if min_best11 is not None and min_best11 < 0:
                    raise ValueError("min_best11 cannot be negative.")
                if min_best11 is not None and min_best11 > min(11, self.rolls):
                    raise ValueError(
                        "min_best11 cannot exceed the number of rolls in a window."
                    )

                self.scan_metadata = {
                    "banner": self.banner_name,
                    "odds": {
                        "rare": self.pool.rare,
                        "super": self.pool.super,
                        "uber": self.pool.uber,
                        "legend": self.pool.legend,
                    },
                    "start_seed": start_seed,
                    "number_of_seeds": number_of_seeds,
                    "rolls_per_seed": self.rolls,
                    "guaranteed_11": self.guaranteed_11,
                    "track_switching": self.track_switching,
                    "filters": {
                        "ids": list(ids) if ids is not None else None,
                        "within_rolls": within_rolls,
                        "min_ubers": min_ubers,
                        "min_best11": min_best11,
                    },
                }

                jobs = []
                for offset in range(0, number_of_seeds, SCAN_BATCH_SIZE):
                    count = min(SCAN_BATCH_SIZE, number_of_seeds - offset)
                    jobs.append(
                        (
                            self.pool,
                            self.rolls,
                            self.keep_best,
                            start_seed + offset,
                            count,
                            ids,
                            within_rolls,
                            min_ubers,
                            min_best11,
                            retain_all_results,
                            self.guaranteed_11,
                            self.track_switching,
                        )
                    )
                workers = min(mp.cpu_count(), 4, len(jobs))

                self.best.clear()
                self.all_results.clear()
                self.summary_results.clear()

                progress = [0]
                stop = threading.Event()
                start = time.perf_counter()

                def print_progress():
                    scanned = progress[0]
                    percent = scanned / number_of_seeds
                    filled = int(percent * 30)
                    bar = "█" * filled + "░" * (30 - filled)
                    elapsed = time.perf_counter() - start
                    speed = scanned / elapsed if elapsed else 0
                    remaining = number_of_seeds - scanned
                    eta = remaining / speed if speed else 0

                    print(
                        f"\r[{bar}] "
                        f"{percent * 100:5.1f}%  "
                        f"{scanned:,}/{number_of_seeds:,}  "
                        f"{speed:,.0f} seeds/s  "
                        f"ETA {eta:4.1f}s",
                        end="",
                        flush=True,
                    )

                def progress_printer():
                    while True:
                        print_progress()
                        if stop.wait(0.2):
                            break
                    print_progress()
                    print()

                thread = threading.Thread(target=progress_printer)

                thread.start()

                try:
                    with mp.Pool(workers) as pool:
                        for (
                            worker_best,
                            worker_results,
                            worker_summaries,
                            scanned_count,
                        ) in pool.imap_unordered(
                            _scan_worker,
                            jobs,
                            chunksize=1,
                        ):
                            self.all_results.extend(worker_results)
                            for metric, candidate in worker_summaries.items():
                                current = self.summary_results.get(metric)
                                if current is None or candidate[0] > current[0]:
                                    self.summary_results[metric] = candidate

                            for item in worker_best:
                                if len(self.best) < self.keep_best:
                                    heapq.heappush(self.best, item)
                                elif item > self.best[0]:
                                    heapq.heapreplace(self.best, item)

                            progress[0] += scanned_count

                    self.restore_roll_details()
                finally:
                    stop.set()
                    thread.join()

                elapsed = time.perf_counter() - start

                print(
                    f"\nFinished scanning "
                    f"{number_of_seeds:,} seeds "
                    f"in {elapsed:.2f} seconds "
                    f"({number_of_seeds / elapsed:,.0f} seeds/sec)"
                )

    def results(self):

                    return [

                        item[2]

                        for item in sorted(
                            self.best,
                            reverse=True,
                        )

                    ]

    def summary(self):

        print_summary(self)

    def search(
        self,
        ids=None,
        within_rolls=None,
        min_ubers=None,
        min_best11=None,
        limit=5,
    ):

        search_results(
            self,
            ids=ids,
            within_rolls=within_rolls,
            min_ubers=min_ubers,
            min_best11=min_best11,
            limit=limit,
        )

    def find_cat(
        self,
        cat_id,
        within_rolls=None,
    ):

        find_cat(
            self,
            cat_id,
            within_rolls,
        )

    def export_csv(
        self,
        filename,
    ):

        return export_csv(
            self,
            filename,
        )