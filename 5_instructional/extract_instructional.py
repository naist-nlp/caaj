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
        raw_headline = (row.get("headline") or "")
        raw_title = (row.get("title") or "")
        raw_text = (row.get("text") or "")

        # Basic presence checks
        if not raw_headline.strip() or not raw_title.strip() or not raw_text.strip():
            continue

        # --- Clean and split headline into lines ---
        # Split on actual newlines
        lines = raw_headline.splitlines()

        cleaned_lines = []
        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Remove trailing comma (but keep commas inside the line)
            line = re.sub(r",\s*$", "", line)

            # Skip if it becomes empty after removing comma
            if not line.strip():
                continue

            cleaned_lines.append(line)

        # If we end up with no valid headline lines, skip this row
        if not cleaned_lines:
            continue

        # --- Clean and normalize title ---
        title = raw_title.strip()
        title = re.sub(r"\s+", " ", title)

        # Remove a single trailing digit stuck to letters at the end of the title
        # e.g. "Title3" -> "Title", "SomeName2 " -> "SomeName"
        # Does NOT affect "Version 1.4.0" or "Model 10"
        title = re.sub(r"([A-Za-z]+)(\d)\s*$", r"\1", title)

        # Final validation after cleanup
        title = title.strip()
        if not title:
            continue

        # Store the row with its possible headline lines
        data.append({
            "title": title,
            "headline_lines": cleaned_lines
        })

# Randomly sample up to max_rows rows
if len(data) > max_rows:
    # random.seed(42)  # uncomment for reproducibility
    data = random.sample(data, max_rows)

# Build final JSON records: pick one random headline line per row
output = []
for row in data:
    chosen_headline = random.choice(row["headline_lines"])
    output.append({
        "title": row["title"],
        "headline": chosen_headline,
        "type": "instruction"
    })

with open(output_json, "w", encoding="utf-8") as f:
    json.dump(output, f, ensure_ascii=False, indent=2)

print(f"Saved {len(output)} records to {output_json}")
