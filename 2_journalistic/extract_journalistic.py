import json
import random

# ========= CONFIG =========
INPUT_FILE = "[path to JSON input]"
OUTPUT_FILE = "[path to JSON output]"
MAX_SAMPLE = 2000

random.seed(24)
# ==========================


def load_records(path):
    with open(path, "r", encoding="utf-8") as f:
        first_non_ws = None
        while True:
            ch = f.read(1)
            if not ch:
                break
            if not ch.isspace():
                first_non_ws = ch
                break

        f.seek(0)

        if first_non_ws == "[":
            return json.load(f)

        records = []
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
        return records


def main():
    records = load_records(INPUT_FILE)
    total = len(records)
    if total == 0:
        print("No records found in input file.")
        return

    # 1) Filter first — keep only records with non-empty authors
    filtered = []
    for item in records:
        author = (item.get("authors") or "").strip()
        if not author:
            continue
        filtered.append({
            "author": author,
            "headline": item.get("headline"),
            "type": "news"
        })

    valid_total = len(filtered)
    if valid_total == 0:
        print("No records with valid authors found.")
        return

    # 2) Now sample up to MAX_SAMPLE from the valid set
    sample_size = min(MAX_SAMPLE, valid_total)
    sampled = random.sample(filtered, sample_size) if valid_total > sample_size else filtered

    # 3) Save result
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(sampled, f, indent=2, ensure_ascii=False)

    print(f"Done. Output contains {len(sampled)} records (from {valid_total} valid in source).")
    print(f"New file written to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
