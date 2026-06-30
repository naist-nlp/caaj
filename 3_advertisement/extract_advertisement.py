import csv
import json
import random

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
        # Get raw values
        company = row.get("Company", "")
        slogan = row.get("Slogan", "")

        # Strip whitespace
        company = company.strip() if company is not None else ""
        slogan = slogan.strip() if slogan is not None else ""

        # Skip blank rows or rows with missing values
        if not company or not slogan:
            continue

        item = {
            "company": company,
            "headline": slogan,
            "type": "slogan",
        }
        data.append(item)

# Randomly sample up to max_rows entries
if len(data) > max_rows:
    data = random.sample(data, max_rows)

with open(output_json, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

print(f"Saved {len(data)} records to {output_json}")
