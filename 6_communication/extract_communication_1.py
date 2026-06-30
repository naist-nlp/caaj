import os
import re
import json
import random
from collections import Counter
from tqdm import tqdm

# ========= CONFIG =========
INPUT_FOLDER = "[path to source 1 gutenberg folder]"
OUTPUT_FILE = "[path to source 1 JSON output]"
SPEECH_TARGET = 1000   # how many speech sentences you want

random.seed(24)
# ==========================


# ============================================================
# Stage 1 — Read & Normalize (same as before)
# ============================================================

def load_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def strip_gutenberg_headers(text: str) -> str:
    start_markers = [
        "*** START OF THIS PROJECT GUTENBERG",
        "***START OF THE PROJECT GUTENBERG",
        "START OF THE PROJECT GUTENBERG",
    ]
    end_markers = [
        "*** END OF THIS PROJECT GUTENBERG",
        "END OF THE PROJECT GUTENBERG",
    ]

    start = 0
    for m in start_markers:
        idx = text.find(m)
        if idx != -1:
            start = idx + len(m)
            break

    end = len(text)
    for m in end_markers:
        idx = text.find(m)
        if idx != -1:
            end = idx
            break

    return text[start:end]


def remove_front_matter(text: str) -> str:
    patterns = [
        r"(?is)preface.*?chapter",
        r"(?is)table of contents.*?chapter",
        r"(?is)contents.*?chapter",
    ]
    for p in patterns:
        text = re.sub(p, "chapter", text)
    return text


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def remove_inner_ocr_dots(text: str) -> str:
    """
    Fix OCR like "st.nes" -> "stnes" without guessing letters.
    Only remove '.' when surrounded by lowercase letters and NOT part of ".." or "..."
    """
    return re.sub(
        r'(?<!\.)'        # not preceded by another dot
        r'(?<=[a-z])'     # letter before
        r'\.'             # the dot
        r'(?=[a-z])'      # letter after
        r'(?!\.)',        # not followed by another dot
        '',
        text
    )


def base_normalize(path: str) -> str:
    text = load_text(path)
    text = strip_gutenberg_headers(text)
    text = remove_front_matter(text)
    text = normalize_newlines(text)
    text = remove_inner_ocr_dots(text)
    return text


def reflow_paragraphs(text: str) -> str:
    paragraphs = []
    block = []

    for line in text.split("\n"):
        stripped = line.strip()
        if stripped:
            block.append(stripped)
        else:
            if block:
                paragraphs.append(" ".join(block))
                block = []

    if block:
        paragraphs.append(" ".join(block))

    return "\n\n".join(paragraphs)


def parse_filename(filename: str):
    name = filename.replace(".txt", "")
    if "___" in name:
        author, title = name.split("___", 1)
    else:
        author = "Unknown"
        title = name
    return author.strip(), title.strip()


# ============================================================
# Speech detection (same keywords as exclusion)
# ============================================================

SPEECH_KEYWORDS = [
    "address", "addresses",
    "speech", "speeches",
    "lecture", "lectures",
    "sermon", "sermons",
    "proclamation", "proclamations",
    "letter", "letters",
    "oration", "orations",
    "message", "messages",
    "memorandum",
    "essay", "essays"
]


def looks_like_speech_text(title: str) -> bool:
    t = title.lower()
    for word in SPEECH_KEYWORDS:
        if re.search(rf"\b{re.escape(word)}\b", t):
            return True
    return False


# ============================================================
# Poetry detection (to EXCLUDE poetry books from speech set)
# ============================================================

POETRY_HINTS = [
    "poem", "poems", "poetry", "verse", "verses",
    "sonnet", "ballad", "ballads", "odes", "songs", "lyrics", "rhymes"
]


def looks_like_poetry_title(title: str) -> bool:
    t = title.lower()
    return any(w in t for w in POETRY_HINTS)


def poetry_content_likely(text: str) -> bool:
    lines = [l.strip() for l in text.split("\n")]
    nonempty = [l for l in lines if l]

    if not nonempty:
        return False

    sample = nonempty[:400]
    short = sum(1 for l in sample if len(l.split()) <= 8)
    return (short / len(sample)) > 0.35


def classify_book_as_poetry(title: str, base_text: str) -> bool:
    """
    A book is poetry ONLY if:
    - title suggests poetry AND
    - layout looks poetic (many short lines)
    """
    if not looks_like_poetry_title(title):
        return False
    if not poetry_content_likely(base_text):
        return False
    return True


# ============================================================
# Sentence pipeline (prose-style, adapted with extra filters)
# ============================================================

ABBREVIATIONS = [
    "mr.", "mrs.", "ms.", "dr.", "prof.", "capt.", "col.", "gen.",
    "rev.", "sen.", "gov.", "st.", "jr.", "sr."
]

ROMAN_RE = re.compile(r'\b[IVXLCDM]{2,}\b')
INITIALS_RE = re.compile(r'(?:\b[A-Z]\.){2,}')  # A. B. C.

BAD_META_KEYWORDS = [
    "macmillan", "new york", "london",
    "limited", "press", "university press",
    "rights reserved", "copyright",
    "printed", "publication", "footnote"
]


def sentence_tokenize(text: str):
    """
    Sentence tokenizer with safe abbreviation protection.
    We protect abbreviations with a placeholder so '.' won't split them.
    """
    protected = {}
    t = text

    for ab in ABBREVIATIONS:
        base = ab[:-1]  # 'mr.' -> 'mr'
        pattern = r"\b" + re.escape(base) + r"\."
        token = base.upper() + "_ABBR"
        protected[token] = ab
        t = re.sub(pattern, token, t, flags=re.IGNORECASE)

    parts = re.split(r"(?<=[.!?])\s+", t)

    sentences = []
    for s in parts:
        for token, real in protected.items():
            s = re.sub(token, real, s, flags=re.IGNORECASE)
        s = s.strip()
        if s:
            sentences.append(s)

    return sentences


def is_valid_speech_sentence(s: str) -> bool:
    """
    Stricter than general prose: avoid headings, footnotes, publishers,
    chopped initials, weird numeric fragments, and formatting junk.
    """
    if not s:
        return False

    # remove leading/trailing whitespace for checks
    s = s.strip()

    # --- hard formatting junk filters ---
    # italics markers / underscores
    if "_" in s:
        return False

    # comment-style markers from stray formatting
    if "/*" in s or "*/" in s:
        return False

    # bracketed / parenthetical clutter (we'll be conservative)
    if "[" in s or "]" in s or "(" in s or ")" in s:
        return False

    # reject if starts with number or roman numeral ("234, ..." or "III ...")
    if re.match(r'^\s*(\d+|[IVXLCDM]{1,4})\b', s):
        return False

    # reject footnote markers explicitly
    if "Footnote" in s or "FOOTNOTE" in s:
        return False

    # reject if contains obvious publisher / metadata keywords
    lower = s.lower()
    if any(k in lower for k in BAD_META_KEYWORDS):
        return False

    # reject many initials ("L. B. W. H.", "A. D.")
    if INITIALS_RE.search(s):
        return False

    # reject if ends in an initial like "of M."
    if re.search(r"\b[A-Z]\.\s*$", s):
        return False

    # reject if a lot of ALLCAPS words (headings, PROCLAMATION, etc.)
    words = s.split()
    if words:
        caps = sum(1 for w in words if w.isupper())
        if caps >= 3:
            return False

    # reject if contains "PROCLAMATION" or similar strong heading words
    if re.search(r"\bPROCLAMATION\b", s):
        return False

    # --- general prose-style filters you already liked ---

    # no quotes/dialogue
    if '"' in s or "'" in s:
        return False

    # no narrative tags
    if re.search(r"\b(said|asked|replied|cried|answered)\b", s, re.IGNORECASE):
        return False

    # no em-dash speech fragments
    if "—" in s or "--" in s:
        return False

    # no big headings
    if re.search(r"\bCHAPTER\b|\bBOOK\b|\bPART\b", s, re.IGNORECASE):
        return False

    # no all-caps sentences
    if s.isupper():
        return False

    # must end in sentence punctuation
    if not s.endswith((".", "!", "?")):
        return False

    # length bounds
    if len(words) < 10 or len(words) > 30:
        return False

    # avoid long lists
    if s.count(",") > 4:
        return False

    # avoid weird punctuation repetition
    if "??" in s or "!!" in s:
        return False

    # avoid obvious essay-heading pattern like "Essay 9: The Expansion of England."
    if re.match(r"^\s*Essay\s+\d+\b", s, flags=re.IGNORECASE):
        return False

    return True


def extract_speech_sentences_from_text(text: str, max_per_book=3):
    """
    Return up to `max_per_book` valid sentences from a speech book.
    Order is randomized to avoid always picking the opening passage.
    """
    sentences = sentence_tokenize(text)
    random.shuffle(sentences)

    picked = []
    for s in sentences:
        if len(picked) >= max_per_book:
            break
        if is_valid_speech_sentence(s):
            picked.append(s)

    return picked


# ============================================================
# Main: collect only speech books (excluding poetry books)
# ============================================================

files = [f for f in os.listdir(INPUT_FOLDER) if f.lower().endswith(".txt")]
random.shuffle(files)

results = []
stats = Counter()

speech_books = []

# 1) Scan and pick speech candidates (excluding poetry books)
scan_bar = tqdm(files, desc="Scanning for speech books", leave=True)
for fname in scan_bar:
    author, title = parse_filename(fname)
    path = os.path.join(INPUT_FOLDER, fname)

    try:
        base_text = base_normalize(path)
    except Exception:
        stats["read_fail"] += 1
        continue

    if not base_text.strip():
        stats["empty_after_normalize"] += 1
        continue

    # Exclude poetry-looking books
    if classify_book_as_poetry(title, base_text):
        stats["excluded_poetry_like"] += 1
        continue

    # Only keep the ones we previously treated as "speech-like"
    if not looks_like_speech_text(title):
        continue

    speech_books.append((fname, author, title, base_text))
    stats["speech_books_detected"] += 1

scan_bar.close()

# 2) Extract 1 sentence per speech book (you can later increase this)
speech_count = 0
random.shuffle(speech_books)

speech_bar = tqdm(speech_books, desc="Collecting speech sentences", leave=True)
for fname, author, title, base_text in speech_bar:
    if speech_count >= SPEECH_TARGET:
        break

    prose_text = reflow_paragraphs(base_text)
    
    sentences = extract_speech_sentences_from_text(prose_text, max_per_book=3)

    if not sentences:
        stats["speech_books_no_sentence"] += 1
        continue

    stats["speech_books_used"] += 1

    for s in sentences:
        if speech_count >= SPEECH_TARGET:
            break

        results.append({
            "author": author,
            "title": title,
            "sentence": s.strip(),
            "type": "speech"
        })
        speech_count += 1


speech_bar.close()

# 3) Save JSON
with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
    json.dump(results, out, indent=4, ensure_ascii=False)

# 4) Summary
print("\n================ SPEECH SUMMARY ================")
print("Files scanned:             ", len(files))
print("Speech books detected:     ", stats["speech_books_detected"])
print("Speech books used:         ", stats["speech_books_used"])
print("Speech items collected:    ", speech_count)
print("Target speech items:       ", SPEECH_TARGET)
print("\nSkip / issue counts:")
for k, v in stats.items():
    if k not in ["speech_books_detected", "speech_books_used"]:
        print(f"  {k}: {v}")
print("Saved to:", OUTPUT_FILE)
print("===============================================\n")
