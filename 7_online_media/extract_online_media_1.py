import csv
import json
import re
import random
from langdetect import detect, LangDetectException
from tqdm import tqdm

# ========= CONFIG =========
input_csv = "[path to source 1 CSV input]"
output_json = "[path to source 1 JSON output]"

max_final_rows = 1500
max_langdetect_candidates = 3000

random.seed(24)
# ==========================


# Regex patterns
url_pattern = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)
repetitive_symbol_pattern = re.compile(r"([^A-Za-z0-9\s])\1{2,}")  # "!!!", "???", "~~~~"
mention_pattern = re.compile(r"@[A-Za-z0-9_]+")

def is_english(text: str) -> bool:
    """Use langdetect to check if text is English."""
    try:
        return detect(text) == "en"
    except LangDetectException:
        return False


# ---------------------------
# Pass 1: read CSV and apply all filters EXCEPT language detection
# ---------------------------
candidates = []

with open(input_csv, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)

    for row in tqdm(reader, desc="Filtering tweets (pre-langdetect)"):
        author = (row.get("author_id") or "").strip()
        raw_text = (row.get("text") or "")

        # Require both values
        if not author or not raw_text.strip():
            continue

        # Normalize whitespace and flatten newlines
        text = raw_text.replace("\n", " ").replace("\r", " ")
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            continue

        # Remove leading @user mentions at start (may be multiple)
        # e.g. "@user1 @user2: hello there" -> "hello there"
        text = re.sub(r"^(?:@[A-Za-z0-9_]+[\s:,-]*)+", "", text).strip()
        if not text:
            continue

        # Reject hyperlinks
        if url_pattern.search(text):
            continue

        # Reject unusual / repetitive symbols (spammy pattern like "!!!", "????")
        if repetitive_symbol_pattern.search(text):
            continue

        # Reject any remaining @mentions anywhere in the sentence
        if mention_pattern.search(text):
            continue

        # Split into words and enforce word count between 10 and 30
        words = text.split()
        word_count = len(words)
        if word_count < 10 or word_count > 30:
            continue

        # Enforce "all alphabets" for words (allowing punctuation around them)
        all_alpha = True
        for w in words:
            core = w.strip(".,!?;:'\"()[]{}<>-")
            if core and not core.isalpha():
                all_alpha = False
                break

        if not all_alpha:
            continue

        # Passed all cheap checks -> candidate for language detection
        candidates.append({
            "author": author,
            "sentence": text,
            "type": "tweet",
        })

print(f"Pre-filtered candidates (before langdetect): {len(candidates)}")

# ---------------------------
# Pass 2: sample up to 3000 candidates, then apply langdetect only to them
# ---------------------------

if len(candidates) > max_langdetect_candidates:
    candidates_sample = random.sample(candidates, max_langdetect_candidates)
else:
    candidates_sample = candidates

print(f"Running langdetect on {len(candidates_sample)} sampled candidates...")

final_data = []

for entry in tqdm(candidates_sample, desc="Applying langdetect"):
    text = entry["sentence"]
    words = text.split()

    # Only run langdetect on reasonable-length text (extra safety)
    if len(words) >= 5 and not is_english(text):
        continue

    final_data.append(entry)

# ---------------------------
# Final sampling to max_final_rows
# ---------------------------
if len(final_data) > max_final_rows:
    final_data = random.sample(final_data, max_final_rows)

with open(output_json, "w", encoding="utf-8") as f:
    json.dump(final_data, f, ensure_ascii=False, indent=2)

print(f"Saved {len(final_data)} records to {output_json}")
