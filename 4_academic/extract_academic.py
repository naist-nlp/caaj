import csv
import json
import random
import re

# ========= CONFIG =========
input_csv = "[path to CSV input]"
output_json = "[path to JSON output]"
max_rows = 2000

random.seed(24)
# ==========================

data = []

with open(input_csv, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)

    for row in reader:
        raw_title = (row.get("title") or "")
        raw_author = (row.get("first_author") or "")
        category = (row.get("category") or "").strip()

        # clean and normalize title
        title = raw_title.replace("\n", " ").replace("\r", " ").strip()
        title = re.sub(r"\s+", " ", title)

        # clean and normalize author
        author = raw_author.strip()

        # remove wrapping single or double quotes
        if (author.startswith("'") and author.endswith("'")) or \
           (author.startswith('"') and author.endswith('"')):
            author = author[1:-1].strip()

        # normalize spaces and remove ellipsis-like dots
        author = re.sub(r"\.+", "", author)
        author = re.sub(r"\s+", " ", author).strip()

        # skip rows with missing or blank required fields
        if not title or not category or not author:
            continue

        item = {
            "first_author": author,
            "title": title,
            "category": category,
            "type": "academic",
        }
        data.append(item)

# randomly sample up to max_rows entries
if len(data) > max_rows:
    data = random.sample(data, max_rows)

with open(output_json, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Saved {len(data)} records to {output_json}")
