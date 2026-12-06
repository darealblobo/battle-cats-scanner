from core.tracks import Tracks
from core.switches import Switches


def rarity_name(rarity):
    return {
        2: "Rare",
        3: "Super",
        4: "Uber",
        5: "Legend"
    }.get(rarity, str(rarity))


class Node:

    def __init__(self, cat, track):

        self.cat = cat
        self.track = track

        # Next node in the graph
        self.next = None

    @property
    def name(self):
        return f"{self.cat.sequence}{self.track}"


class Graph:

    def __init__(self, pool, seed):

        self.pool = pool
        self.seed = seed

        self.track_a = []
        self.track_b = []

    def build(self, rolls):

        tracks = Tracks(self.pool, self.seed)

        a, b = tracks.simulate(rolls)

        self.track_a = [Node(cat, "A") for cat in a]
        self.track_b = [Node(cat, "B") for cat in b]

        checker = Switches(self.pool)

        # Normal progression
        for i in range(rolls - 1):

            self.track_a[i].next = self.track_a[i + 1]
            self.track_b[i].next = self.track_b[i + 1]

        # Duplicate switches
        for i in range(rolls - 1):

            # A -> B
            if checker.check(a[i], a[i + 1]):
                self.track_a[i].next = self.track_b[i + 1]

            # B -> A
            if checker.check(b[i], b[i + 1]):
                self.track_b[i].next = self.track_a[i + 1]

    def print(self):

        print("TRACK A\n")

        for node in self.track_a:

            target = "END"

            if node.next is not None:
                target = node.next.name

            print(
                f"{node.name:>4}  "
                f"{rarity_name(node.cat.rarity):<7}  "
                f"Cat {node.cat.id:<3}  "
                f"-> {target}"
            )

        print("\nTRACK B\n")

        for node in self.track_b:

            target = "END"

            if node.next is not None:
                target = node.next.name

            print(
                f"{node.name:>4}  "
                f"{rarity_name(node.cat.rarity):<7}  "
                f"Cat {node.cat.id:<3}  "
                f"-> {target}"
            )