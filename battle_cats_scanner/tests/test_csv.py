from pathlib import Path
import csv

ROOT = Path(__file__).resolve().parent.parent
file = ROOT / "data" / "GatyaDataSetR1.csv"

with open(file, encoding="utf-8") as f:

    reader = csv.reader(f)

    for i, row in enumerate(reader):

        if i > 20:
            break

        comment = ""

        if row:
            comment = row[-1]

        print(i, comment)