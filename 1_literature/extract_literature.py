import os
import re
import json
import random
from collections import Counter
from tqdm import tqdm

# ========= CONFIG =========
INPUT_FOLDER = "[path to gutenberg folder]"
OUTPUT_FILE = "[path to JSON output]"

TOTAL_TARGET = 2000
MAX_POETRY = 300

random.seed(24)
# ==========================


# ============================================================
# Stage 1 — Read & Normalize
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
    # crude but useful: remove obvious preface/contents blocks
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
    """Normalize book text for poetry + classification (keep original line breaks)."""
    text = load_text(path)
    text = strip_gutenberg_headers(text)
    text = remove_front_matter(text)
    text = normalize_newlines(text)
    text = remove_inner_ocr_dots(text)
    return text


def reflow_paragraphs(text: str) -> str:
    """
    For prose only: join wrapped lines within paragraphs.
    Paragraphs = blocks separated by blank lines.
    """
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
# Stage 2 — Poetry vs Prose Classification
# ============================================================

POETRY_HINTS = [
    "poem", "poems", "poetry", "verse", "verses",
    "sonnet", "ballad", "ballads", "odes", "songs", "lyrics", "rhymes"
]

END_BAD_WORDS = {
    "and", "or", "but", "for", "nor", "so", "yet",
    "of", "in", "on", "at", "by", "to", "from", "with",
    "into", "onto", "than", "as", "like"
}


def looks_like_poetry_title(title: str) -> bool:
    t = title.lower()
    return any(w in t for w in POETRY_HINTS)


def poetry_content_likely(text: str) -> bool:
    """Content-based poetry check: many short lines."""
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
    - the title strongly suggests poetry AND
    - the content layout also looks like poetry (many short lines).

    If either condition fails → treat as prose.
    """
    title_hint = looks_like_poetry_title(title)
    if not title_hint:
        return False

    content_hint = poetry_content_likely(base_text)
    if not content_hint:
        return False

    return True


# ============================================================
# Stage 3 — Poetry Pipeline
# ============================================================

ROMAN_RE = re.compile(r'\b[IVXLCDM]{2,}\b')
INITIALS_RE = re.compile(r'(?:\b[A-Z]\.){2,}')  # A. B. C.
TITLE_CASE_RE = re.compile(r'^[A-Z][a-z]+(?: [A-Z][a-z]+)+$')

BAD_KEYWORDS = [
    "rights reserved", "copyright", "publisher", "printed",
    "translation", "translator", "edition", "university press",
    "preface", "contents", "table of contents"
]

END_BAD_WORDS = {
    "and", "or", "but", "for", "nor", "so", "yet",
    "of", "in", "on", "at", "by", "to", "from", "with",
    "into", "onto", "than", "as", "like"
}


def is_poetry_line_valid(line: str) -> bool:
    """
    Very conservative: try hard NOT to accept broken prose fragments.
    """
    s = line.strip()
    if not s:
        return False

    words = s.split()
    # length bounds
    if len(words) < 3 or len(words) > 20:
        return False

    # must start with a capital letter (most verse lines do)
    first_char = s.lstrip()[0]
    if not first_char.isalpha() or not first_char.isupper():
        return False

    # reject all-caps or mostly caps
    if s.isupper():
        return False
    cap_ratio = sum(1 for w in words if w.isupper()) / len(words)
    if cap_ratio > 0.4:
        return False

    # reject digits / roman numerals / initials
    if any(ch.isdigit() for ch in s):
        return False
    if ROMAN_RE.search(s):
        return False
    if INITIALS_RE.search(s):
        return False

    # reject brackets
    if any(c in s for c in "[]{}()"):
        return False

    # reject "By ..." lines
    if re.match(r"^\s*by\b", s, flags=re.IGNORECASE):
        return False

    # reject chorus / scene / act
    if re.search(r"\b(chorus|scene|act)\b", s, flags=re.IGNORECASE):
        return False

    # reject legal / publishing boilerplate
    lower = s.lower()
    if any(k in lower for k in BAD_KEYWORDS):
        return False

    # reject obvious title-case metadata like "The Lover's Tale"
    if TITLE_CASE_RE.match(s):
        return False

    # reject anything with '.', '!' or '?' anywhere
    # (this kills broken prose lines like "years old. Elizabeth, ...")
    if "." in s or "!" in s or "?" in s:
        return False

    # reject dashy prose fragments like "reach--The Day!" etc.
    if "—" in s or "--" in s:
        return False

    # reject lines ending in a weak function word (and/or/of/etc.)
    last_word = re.sub(r"[^\w']+$", "", words[-1]).lower()
    if last_word in END_BAD_WORDS:
        return False

    return True


def extract_poetry_lines_from_text(base_text: str):
    """
    Use original line breaks.
    Return up to THREE valid poetry lines per book.
    """
    lines = [l.rstrip() for l in base_text.split("\n") if l.strip()]

    # shuffle indices so we don't always pull from the same region
    idxs = list(range(len(lines)))
    random.shuffle(idxs)

    picked = []
    for i in idxs:
        if len(picked) >= 3:
            break
        line = lines[i]
        if is_poetry_line_valid(line):
            picked.append(line)

    return picked


# ============================================================
# Stage 4 — Prose Pipeline (stable version)
# ============================================================

ABBREVIATIONS = [
    "mr.", "mrs.", "ms.", "dr.", "prof.", "capt.", "col.", "gen.",
    "rev.", "sen.", "gov.", "st.", "jr.", "sr."
]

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


def is_valid_sentence(s: str) -> bool:
    if not s:
        return False

    # reject dialogue
    if '"' in s or "'" in s:
        return False
    if re.search(r"\b(said|asked|replied|cried|answered)\b", s, re.IGNORECASE):
        return False
    if "—" in s:
        return False

    # reject headings
    if re.search(r"\bCHAPTER\b|\bBOOK\b|\bPART\b", s, re.IGNORECASE):
        return False
    if s.isupper():
        return False

    # must end in sentence punctuation
    if not s.endswith((".", "!", "?")):
        return False

    words = s.split()
    if len(words) < 10 or len(words) > 30:
        return False

    if s.count(",") > 4:
        return False

    if "??" in s or "!!" in s:
        return False

    return True


def extract_prose_sentence_from_text(prose_text: str):
    sentences = sentence_tokenize(prose_text)
    random.shuffle(sentences)

    for s in sentences:
        if is_valid_sentence(s):
            return s
    return None


# ============================================================
# Stage 5 — Sampling Logic
# ============================================================

files = [f for f in os.listdir(INPUT_FOLDER) if f.lower().endswith(".txt")]
random.shuffle(files)

results = []
stats = Counter()

poetry_books = []
prose_books = []

# Stage 5.1 — Scan, normalize, classify
scan_bar = tqdm(files, desc="Scanning & classifying", leave=True)
for fname in scan_bar:
    path = os.path.join(INPUT_FOLDER, fname)
    author, title = parse_filename(fname)

    try:
        base_text = base_normalize(path)
    except Exception:
        stats["read_fail"] += 1
        continue

    if not base_text.strip():
        stats["empty_after_normalize"] += 1
        continue

    if classify_book_as_poetry(title, base_text):
        poetry_books.append((fname, author, title, base_text))
    else:
        prose_books.append((fname, author, title, base_text))

    stats["files_scanned"] += 1

scan_bar.close()

# Stage 5.2 — Collect poetry first (max 3 lines per poetry book)
poetry_count = 0
random.shuffle(poetry_books)

poetry_bar = tqdm(poetry_books, desc="Collecting poetry", leave=True)
for fname, author, title, base_text in poetry_bar:
    if poetry_count >= MAX_POETRY or len(results) >= TOTAL_TARGET:
        break

    lines = extract_poetry_lines_from_text(base_text)
    if not lines:
        stats["poetry_books_no_line"] += 1
        continue

    stats["poetry_books_used"] += 1

    for line in lines:
        if poetry_count >= MAX_POETRY or len(results) >= TOTAL_TARGET:
            break

        results.append({
            "author": author,
            "title": title,
            "sentence": line.strip(),
            "type": "poetry"
        })
        poetry_count += 1

poetry_bar.close()

# Stage 5.3 — Fill remainder with prose
remaining_needed = TOTAL_TARGET - len(results)
prose_count = 0
random.shuffle(prose_books)

prose_bar = tqdm(prose_books, desc="Collecting prose", leave=True)
for fname, author, title, base_text in prose_bar:
    if prose_count >= remaining_needed or len(results) >= TOTAL_TARGET:
        break

    if looks_like_speech_text(title):
        stats["speech_title_skipped"] += 1
        continue

    prose_text = reflow_paragraphs(base_text)
    sent = extract_prose_sentence_from_text(prose_text)
    if not sent:
        stats["prose_books_no_sentence"] += 1
        continue

    results.append({
        "author": author,
        "title": title,
        "sentence": sent.strip(),
        "type": "prose"
    })
    prose_count += 1
    stats["prose_books_used"] += 1

prose_bar.close()

# ============================================================
# Stage 6 — Save + Validation Summary
# ============================================================

with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
    json.dump(results, out, indent=4, ensure_ascii=False)

print("\n================ SUMMARY ================")
print("Files scanned:           ", stats["files_scanned"])
print("Poetry books detected:   ", len(poetry_books))
print("Poetry books used:       ", stats["poetry_books_used"])
print("Poetry items collected:  ", poetry_count)
print("Prose books used:        ", stats["prose_books_used"])
print("Prose items collected:   ", prose_count)
print("Total dataset size:      ", len(results))
print("\nSkip / issue counts:")
for k, v in stats.items():
    if k not in ["files_scanned", "poetry_books_used", "prose_books_used"]:
        print(f"  {k}: {v}")
print("Saved to:", OUTPUT_FILE)
print("=========================================\n")
