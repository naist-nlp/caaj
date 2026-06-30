import csv
import json
import re
import random
import sys
from collections import Counter
from tqdm import tqdm

# ========= CONFIG =========
EXISTING_JSON = "[path to source 1 JSON output]"
INPUT_CSV = "[path to source 2 CSV input]"
OUTPUT_JSON = "[path to source 2 JSON output]"

TARGET_TOTAL = 2000
MIN_WORDS = 10
MAX_WORDS = 30

random.seed(24)
# ==========================


# allow very large text fields in CSV (safety from previous experience)
csv.field_size_limit(sys.maxsize)


# ---------------------------------
# JSON helpers
# ---------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


# ---------------------------------
# Text + sentence handling (contract-style rules)
# ---------------------------------

def sentence_tokenize(text: str):
    """
    Simple sentence splitter: normalize whitespace and split on . ! ? boundaries.
    """
    if text is None:
        return []

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # collapse all whitespace to single spaces so line breaks don't fragment
    text = re.sub(r"\s+", " ", text)

    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def looks_like_heading_or_meta(s: str) -> bool:
    stripped = s.strip()

    # very short lines are likely headings
    words = stripped.split()
    if len(words) <= 3:
        # all caps short lines -> heading
        if stripped.isupper():
            return True
        # ARTICLE I, SECTION 3, etc.
        if re.match(r"^(article|section)\b", stripped, flags=re.IGNORECASE):
            return True
        # roman numeral headings like "I.", "II.", "III."
        if re.match(r"^[IVXLCDM]+\.", stripped):
            return True

    # numbered clause headers like "1.", "1.1", "2.3.4"
    if re.match(r"^\d+(\.\d+)*\s", stripped):
        return True

    lower = stripped.lower()
    # table of contents and typical top-page junk
    if "table of contents" in lower:
        return True
    if "page" in lower and re.match(r"^page\s+\d+", lower):
        return True

    # big all-caps lines (long headings)
    if len(words) > 0:
        caps_ratio = sum(1 for w in words if w.isupper()) / len(words)
        if caps_ratio > 0.7 and len(words) <= 10:
            return True

    return False


def is_valid_legal_sentence(s: str) -> bool:
    """
    Same philosophy as contract sentences:
    - 10–30 words
    - looks like a complete sentence
    - no digits
    - only letters + basic punctuation
    - not headings / meta
    """
    if not s:
        return False

    s = s.strip()
    if not s:
        return False

    # basic heading/meta filter
    if looks_like_heading_or_meta(s):
        return False

    # must end with proper sentence punctuation
    if not s.endswith((".", "!", "?")):
        return False

    # must start with a capital letter
    first_char = s.lstrip()[0]
    if not first_char.isalpha() or not first_char.isupper():
        return False

    words = s.split()
    if not (MIN_WORDS <= len(words) <= MAX_WORDS):
        return False

    # reject any digits
    if re.search(r"\d", s):
        return False

    # reject non-alphabetic symbol soup; allow only letters, spaces, and basic punctuation
    if re.search(r"[^A-Za-z\s,.;:?!'\-]", s):
        return False

    # avoid sentences that end on weak connective/preposition (likely broken)
    last_word = re.sub(r"[^\w]+$", "", words[-1]).lower()
    if last_word in {
        "and", "or", "but", "for", "nor", "so", "yet",
        "of", "in", "on", "at", "by", "to", "from", "with",
        "as", "than", "like", "into", "onto"
    }:
        return False

    # require at least one verb-like token (rough heuristic)
    VERB_HINTS = {
        "shall", "will", "may", "must", "is", "are", "was", "were",
        "be", "become", "have", "has", "hereby", "agrees", "covenants"
    }
    if not any(w.lower().strip(".,;:?!'\"-") in VERB_HINTS for w in words):
        return False

    return True


def extract_legal_sentence_from_text(case_text: str):
    sentences = sentence_tokenize(case_text)
    random.shuffle(sentences)

    for s in sentences:
        if is_valid_legal_sentence(s):
            return s
    return None


# ---------------------------------
# Main pipeline
# ---------------------------------

def main():
    data = load_json(EXISTING_JSON)
    current_count = len(data)
    print(f"Existing entries: {current_count}")

    needed = TARGET_TOTAL - current_count
    if needed <= 0:
        print("No new entries needed; already at or above target.")
        return

    print(f"Need {needed} new legal entries to reach {TARGET_TOTAL}.")

    # track duplicates across everything
    seen = {(d.get("name"), d["sentence"], d["type"]) for d in data}

    added = 0
    stats = Counter()

    with open(INPUT_CSV, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    random.shuffle(rows)

    for row in tqdm(rows, desc="Processing legal CSV rows", unit="row"):
        if added >= needed:
            break

        case_id = (row.get("case_id") or "").strip()
        case_text = (row.get("case_text") or "").strip()

        if not case_id or not case_text:
            stats["missing_fields"] += 1
            continue

        sentence = extract_legal_sentence_from_text(case_text)
        if not sentence:
            stats["no_valid_sentence"] += 1
            continue

        entry = {
            "name": case_id,
            "sentence": sentence.strip(),
            "type": "legal"
        }

        key = (entry["name"], entry["sentence"], entry["type"])
        if key in seen:
            stats["duplicates_skipped"] += 1
            continue

        data.append(entry)
        seen.add(key)
        added += 1
        stats["added"] += 1

    save_json(OUTPUT_JSON, data)

    print("\n============= LEGAL APPEND SUMMARY =============")
    print("Started with:          ", current_count)
    print("Added legal entries:   ", added)
    print("Final total:           ", len(data))
    print("\nSkip / issue counts:")
    for k, v in stats.items():
        print(f"  {k}: {v}")
    print("Saved to:              ", OUTPUT_JSON)
    print("================================================\n")


if __name__ == "__main__":
    main()
