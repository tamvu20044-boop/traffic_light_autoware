"""Offline analysis of a single-pass roi_audit.csv."""
import argparse
import csv
from bisect import bisect_right
from collections import Counter, defaultdict
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("folder", type=Path)
folder = parser.parse_args().folder
bins = ["<5", "5-9", "10-19", "20-29", "30-49", ">=50"]
sizes = {b: Counter() for b in bins}
ids = defaultdict(Counter)
total = Counter()
seen = set()
examples = {}
with (folder / "roi_audit.csv").open(newline="") as src:
    reader = csv.DictReader(src)
    fields = reader.fieldnames
    for r in reader:
        key = (r["stamp_ns"], r["id"], r["type"])
        if key in seen:
            raise ValueError(f"Duplicate key {key}")
        seen.add(key)
        h = int(r["expected_height"])
        group = bins[bisect_right([5,10,20,30,50], h)]
        ident = r["id"] + "/" + r["type"]
        state = r["fine_state"]
        unknown = state == "nonempty" and r["merged_color"] == "UNKNOWN"
        for c in (sizes[group], ids[ident], total):
            c["all"] += 1
            c[state] += 1
            c["unknown_valid_size"] += int(unknown)
        if state == "zero_area" or unknown:
            k = (ident, group, state)
            if k not in examples or h > int(examples[k]["expected_height"]):
                examples[k] = r
if not seen:
    raise ValueError("Empty roi_audit.csv")

def report(name, groups):
    with (folder / (name + ".csv")).open("w", newline="") as out:
        writer = csv.writer(out)
        def emit(*row):
            writer.writerow(row)
            print(*row, sep="\t")
        emit(name, "all", "no_msg", "other", "zero", "nonempty", "zero_pct", "unknown_nonempty")
        for label, c in [*groups.items(), ("TOTAL", total)]:
            n = c["zero_area"] + c["nonempty"]
            pct = round(100*c["zero_area"]/n, 2) if n else "NA"
            emit(label, c["all"], c["no_fine_message"], c["all"]-n-c["no_fine_message"],
                 c["zero_area"], c["nonempty"], pct, c["unknown_valid_size"])
report("expected_height_px", sizes)
report("id_type", dict(sorted(ids.items())))
with (folder / "review_samples.csv").open("w", newline="") as out:
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    writer.writerows(sorted(examples.values(), key=lambda r: -int(r["expected_height"])))
