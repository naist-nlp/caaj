import csv
import json
import random
import re
from pathlib import Path

# ========= CONFIG =========
existing_json_path = "[path to source 1 JSON output]"
blog_csv_path = "[path to source 2 CSV input]"
output_json_path = "[path to source 2 JSON output]"
max_blog_entries = 500

random.seed(24)
# ==========================


# ---- Load existing JSON (if present) ----
existing_data = []
json_file = Path(existing_json_path)

if json_file.exists():
    with open(existing_json_path, "r", encoding="utf-8") as f:
        try:
            existing_data = json.load(f)
        except json.JSONDecodeError:
            existing_data = []
else:
    existing_data = []

blog_entries = []
seen_blog_sentences = set()  # to avoid duplicates among blog sentences

# Simple sentence splitter: split on . ! ? followed by whitespace
sentence_splitter = re.compile(r"(?<=[.!?])\s+")

with open(blog_csv_path, newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)

    # First collect candidate blog entries (one per row, if possible)
    candidates = []

    for row in reader:
        blog_id = (row.get("id") or "").strip()
        title = (row.get("title") or "").strip()
        content = (row.get("content_plain") or "").strip()

        # Basic validation: all required fields present
        if not blog_id or not title or not content:
            continue

        # Normalize whitespace in content
        content = content.replace("\n", " ").replace("\r", " ")
        content = re.sub(r"\s+", " ", content).strip()
        if not content:
            continue

        # Split into sentences
        raw_sentences = sentence_splitter.split(content)

        # Collect valid sentences (10–30 words)
        valid_sentences = []
        for s in raw_sentences:
            s_clean = s.strip()
            if not s_clean:
                continue

            words = s_clean.split()
            word_count = len(words)
            if 10 <= word_count <= 30:
                valid_sentences.append(s_clean)

        # If no valid sentences, skip this blog row
        if not valid_sentences:
            continue

        # Randomly pick ONE sentence from this blog post
        chosen_sentence = random.choice(valid_sentences)

        # Store candidate; we’ll dedupe & sample later
        candidates.append({
            "id": blog_id,
            "title": title,
            "sentence": chosen_sentence,
            "type": "blog",
        })

    # Shuffle candidates to randomize selection order
    random.shuffle(candidates)

    # Build final blog_entries, enforcing max_blog_entries and no duplicate sentences
    for entry in candidates:
        if len(blog_entries) >= max_blog_entries:
            break

        sent = entry["sentence"]
        if sent in seen_blog_sentences:
            continue

        seen_blog_sentences.add(sent)
        blog_entries.append(entry)

# Combine existing JSON + new blog entries
combined = existing_data + blog_entries

# Save back to JSON
with open(output_json_path, "w", encoding="utf-8") as f:
    json.dump(combined, f, ensure_ascii=False, indent=2)

print(f"Existing entries: {len(existing_data)}")
print(f"New blog entries added: {len(blog_entries)}")
print(f"Total entries written to {output_json_path}: {len(combined)}")
