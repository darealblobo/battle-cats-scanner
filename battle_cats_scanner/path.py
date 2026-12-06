from dataclasses import dataclass
from typing import Optional

from core.gacha import Cat


@dataclass
class PathNode:

    sequence: int
    track: int          # 0 = A, 1 = B

    cat: Cat

    parent: Optional["PathNode"] = None
    next: Optional["PathNode"] = None

    switched: bool = False
    guaranteed: bool = False

    def name(self):

        letter = "A" if self.track == 0 else "B"

        return f"{self.sequence}{letter}"