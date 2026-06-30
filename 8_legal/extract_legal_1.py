import os
import re
import json
import random
from collections import Counter
from tqdm import tqdm

# ========= CONFIG =========
INPUT_FOLDER = "[path to source 1 CUAD_v1/full_contract_txt folder]"
OUTPUT_FILE = "[path to source 1 JSON output]"
MAX_SENTENCES_PER_FILE = 2
MIN_WORDS = 10
MAX_WORDS = 30

random.seed(24)
# ==========================


# ---------------------------------
# Filename parsing
# ---------------------------------

def parse_filename(filename: str):
    """
    Extract:
      name     = text before ' - ' if present, otherwise before first underscore
      contract = '<word> agreement' (word before 'agreement'), lowercased
    """
    base = os.path.basename(filename)
    name_no_ext = re.sub(r'\.[^.]+$', '', base)  # strip extension

    # -------- NAME ----------
    # Prefer text before " - " if present
    if " - " in name_no_ext:
        name = name_no_ext.split(" - ", 1)[0].strip()
    else:
        # fallback: text before first underscore
        parts = name_no_ext.split("_", 1)
        name = parts[0].strip()

    # -------- CONTRACT ----------
    tokens = re.split(r"[ _\-]+", name_no_ext)  # split on _, -, spaces
    contract = "agreement"

    for i in range(len(tokens) - 1):
        if tokens[i + 1].lower() == "agreement":
            # take the immediately preceding token
            word = tokens[i].lower()

            # skip numeric / exhibit-like junk e.g. 2020, ex-4, 3rd
            if re.search(r"[0-9]", word):
                continue

            contract = f"{word} agreement"
            break

    return name, contract


# ---------------------------------
# Text + sentence handling
# ---------------------------------

def load_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def sentence_tokenize(text: str):
    """
    Simple sentence splitter: normalize whitespace and split on . ! ? boundaries.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # collapse all whitespace to single spaces so line breaks don't fragment
    text = re.sub(r"\s+", " ", text)

    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


# Heuristics for rejecting non-content (titles, headers, TOC, etc.)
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

    # big all-caps lines (longest headings)
    if len(words) > 0:
        caps_ratio = sum(1 for w in words if w.isupper()) / len(words)
        if caps_ratio > 0.7 and len(words) <= 10:
            return True

    return False


def is_valid_contract_sentence(s: str) -> bool:
    """
    Decide whether a sentence looks like real contract content.
    """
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

    # word length bounds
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

    # require at least one verb-like token (very rough, but helps avoid fragments)
    VERB_HINTS = {
        "shall", "will", "may", "must", "is", "are", "was", "were",
        "be", "become", "have", "has", "hereby", "agrees", "covenants"
    }
    if not any(w.lower().strip(".,;:?!'\"-") in VERB_HINTS for w in words):
        return False

    return True


def extract_sentences_from_file(path: str):
    """
    Return up to MAX_SENTENCES_PER_FILE valid contract sentences from the file.
    """
    text = load_text(path)
    sentences = sentence_tokenize(text)
    random.shuffle(sentences)

    picked = []
    for s in sentences:
        if len(picked) >= MAX_SENTENCES_PER_FILE:
            break
        if is_valid_contract_sentence(s):
            picked.append(s)

    return picked


# ---------------------------------
# Main pipeline
# ---------------------------------

def main():
    files = [f for f in os.listdir(INPUT_FOLDER) if f.lower().endswith(".txt")]
    files.sort()

    results = []
    stats = Counter()

    for fname in tqdm(files, desc="Processing contracts", unit="file"):
        path = os.path.join(INPUT_FOLDER, fname)
        name, contract = parse_filename(fname)

        try:
            sentences = extract_sentences_from_file(path)
        except Exception:
            stats["read_fail"] += 1
            continue

        if not sentences:
            stats["files_no_valid_sentences"] += 1
            continue

        stats["files_with_sentences"] += 1
        stats["total_sentences"] += len(sentences)

        for s in sentences:
            results.append({
                "name": name,
                "contract": contract,
                "sentence": s.strip(),
                "type": "contract"
            })

    # Save JSON
    with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
        json.dump(results, out, indent=4, ensure_ascii=False)

    # Summary
    print("\n============= SUMMARY =============")
    print("Files processed:          ", len(files))
    print("Files with sentences:     ", stats["files_with_sentences"])
    print("Files without sentences:  ", stats["files_no_valid_sentences"])
    print("Read failures:            ", stats["read_fail"])
    print("Total sentences collected:", stats["total_sentences"])
    print("Saved to:                 ", OUTPUT_FILE)
    print("===================================\n")


if __name__ == "__main__":
    main()
