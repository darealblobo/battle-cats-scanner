import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

filename = ROOT / "data" / "GatyaDataSetR2.csv"

print(filename)

with open(filename, encoding="utf-8-sig") as f:

    reader = csv.reader(f, delimiter="\t")

    for i, row in enumerate(reader):

        print("=" * 70)
        print("ROW", i)

        for j, cell in enumerate(row):

            if cell.strip():
                print(f"{j:2}: {repr(cell)}")

        if i == 25:
            break