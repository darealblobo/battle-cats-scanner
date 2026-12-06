import csv
from pathlib import Path


RARITY_MAP = {
    "EX": 1,
    "RR": 2,   # Rare
    "SR": 3,   # Super Rare
    "UR": 4,   # Uber Rare
    "LR": 5,   # Legend Rare
}


class CatDatabase:

    def __init__(self):

        self.id_to_name = {}
        self.id_to_aliases = {}
        self.name_to_id = {}
        self.id_to_rarity = {}

    def load(self, filename):

        with open(filename, encoding="utf-8-sig") as f:

            reader = csv.reader(f, delimiter="\t")

            for row in reader:

                if len(row) < 3:
                    continue

                try:
                    cat_id = int(row[0])
                except ValueError:
                    continue

                rarity = row[1].strip().upper()
                aliases = [value.strip() for value in row[2:] if value.strip()]
                if not aliases:
                    continue

                name = aliases[0]

                self.id_to_name[cat_id] = name
                self.id_to_aliases[cat_id] = aliases
                for alias in aliases:
                    self.name_to_id.setdefault(alias.casefold(), cat_id)
                    for alternative in alias.split("/"):
                        alternative = alternative.strip()
                        if alternative:
                            self.name_to_id.setdefault(
                                alternative.casefold(),
                                cat_id,
                            )
                self.id_to_rarity[cat_id] = RARITY_MAP.get(rarity)

    def name(self, cat_id):

        return self.id_to_name.get(cat_id, f"ID {cat_id}")

    def id(self, name):

        return self.name_to_id.get(name.casefold())

    def display_name(self, cat_id):
        aliases = self.id_to_aliases.get(cat_id)
        if not aliases:
            return self.name(cat_id)

        name = aliases[0]
        if any(
            "\u3040" <= character <= "\u30ff"
            or "\u4e00" <= character <= "\u9fff"
            for character in name
        ):
            name = next(
                (
                    alias
                    for alias in aliases[1:]
                    if not any(
                        "\u3040" <= character <= "\u30ff"
                        or "\u4e00" <= character <= "\u9fff"
                        for character in alias
                    )
                ),
                name,
            )

        return name.split("(", 1)[0].strip().split("/", 1)[0].strip() or name

    def search(self, query, cat_ids=None):
        query = query.strip().casefold()
        if not query:
            return []

        matches = []
        for cat_id, aliases in self.id_to_aliases.items():
            if cat_ids is not None and cat_id not in cat_ids:
                continue

            matching_aliases = [
                alias.casefold()
                for alias in aliases
                if query in alias.casefold()
            ]
            if not matching_aliases:
                continue

            rank = min(
                0 if alias == query else 1 if alias.startswith(query) else 2
                for alias in matching_aliases
            )
            matches.append((rank, self.display_name(cat_id).casefold(), cat_id))

        matches.sort()
        return [
            (cat_id, self.display_name(cat_id))
            for _, _, cat_id in matches
        ]

    def rarity(self, cat_id):

        return self.id_to_rarity.get(cat_id)

    def __contains__(self, cat_id):

        return cat_id in self.id_to_name

    def __len__(self):

        return len(self.id_to_name)


# -----------------------
# Global database
# -----------------------

ROOT = Path(__file__).resolve().parent.parent

CATS = CatDatabase()

try:

    CATS.load(ROOT / "data" / "cat_ids.csv")

    print(f"Loaded {len(CATS)} cats.")

except FileNotFoundError:

    print("Warning: cat_ids.csv not found.")