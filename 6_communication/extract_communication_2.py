import csv
import json
import re
import random
import sys

csv.field_size_limit(sys.maxsize)

# ========= CONFIG =========
INPUT_JSON = "[path to source 1 JSON output]"
INPUT_CSV = "[path to source 2 CSV input]"
OUTPUT_JSON = "[path to source 1 JSON output]"   # overwrite same file

TARGET_TOTAL = 2000

random.seed(24)
# ==========================


# -----------------------------
# Helpers
# -----------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)


def sentence_tokenize(text: str):
    """
    Split into sentences on . ! ? boundaries.
    Normalize whitespace so linebreaks don't create fake chunks.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\s+", " ", text)  # collapse all whitespace to single spaces

    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def is_valid_email_sentence(s: str) -> bool:
    s = s.strip()
    if not s:
        return False

    lower = s.lower()

    # ---- obvious header / quote / boilerplate junk ----
    header_prefixes = (
        "subject:", "from:", "to:", "cc:", "bcc:", "sent:",
        "re:", "fw:", "fwd:", "x-from:", "x-to:", "x-cc:", "x-bcc:",
        "x-filename:"
    )
    if any(lower.startswith(p) for p in header_prefixes):
        return False

    # header-ish fragments appearing anywhere in the sentence
    if re.search(r"\b(to|cc|bcc|subject):", lower):
        return False

    if "original message" in lower:
        return False

    # quoted email blocks like "> Sent: ..."
    if s.lstrip().startswith(">"):
        return False

    # any '>' (quoted UI lines etc.) or triple dashes like '---'
    if ">" in s or "---" in s:
        return False

    # ---- encoding / symbol junk ----
    # quoted-printable artefacts like "=20", "=09", or lots of '='
    if "=20" in s or "=09" in s or "=" in s:
        return False

    # plain email addresses (we already filter mailto:, now also '@')
    if "mailto:" in lower or "@" in s:
        return False

    # money-style formatting (you don't want too many symbols)
    if "$" in s:
        return False

    # links, attachments
    if "http://" in lower or "https://" in lower or "www." in lower:
        return False
    if "<<" in s or ">>" in s:
        return False
    if re.search(r"\b(xls|doc|pdf|ppt)\b", lower):
        return False

    # weird formatting: underscores, comment markers, parentheses
    if "_" in s:
        return False
    if "/*" in s or "*/" in s:
        return False
    if "(" in s or ")" in s:
        return False

    # numeric / table-ish garbage:
    if re.match(r'^\s*(\d+|[IVXLCDM]{1,4})\b', s):
        return False

    digits = sum(c.isdigit() for c in s)
    words = s.split()
    if digits > len(words):  # too many numbers for natural text
        return False

    # strange punctuation (???? etc.)
    if "??" in s or "!!" in s or "????" in s:
        return False

    # must end with proper sentence punctuation
    if not s.endswith((".", "!", "?")):
        return False

    # length 10–30 words
    if not (10 <= len(words) <= 30):
        return False

    # require mostly alphabetic characters
    letters = sum(c.isalpha() for c in s)
    if letters == 0:
        return False
    if letters / max(len(s), 1) < 0.6:
        return False

    return True


def extract_headers_and_body(message):
    """
    Split message into header-lines and body.
    Headers = lines that look like 'Key: value'
    Body = everything after headers (first non-header block)
    """
    lines = message.splitlines()

    headers = {}
    body_lines = []

    in_headers = True

    for line in lines:
        stripped = line.strip()

        # blank line after headers → switch to body
        if in_headers and stripped == "":
            in_headers = False
            continue

        if in_headers and ":" in stripped:
            key, value = stripped.split(":", 1)
            headers[key.strip()] = value.strip()
        else:
            in_headers = False
            body_lines.append(line)

    body = "\n".join(body_lines).strip()
    return headers, body


def extract_email_fields(message):
    headers, body = extract_headers_and_body(message)

    author = headers.get("X-From", "").strip()
    title = headers.get("Subject", "").strip()

    # clean author: drop everything after "<" (Exchange paths, email etc.)
    if author:
        author = re.split(r'\s*<', author, maxsplit=1)[0].strip()

    if not author or not title or not body:
        return None

    sentences = sentence_tokenize(body)
    random.shuffle(sentences)

    for s in sentences:
        if is_valid_email_sentence(s):
            return {
                "author": author,
                "title": title,
                "sentence": s.strip(),
                "type": "email"
            }

    return None


# -----------------------------
# Main
# -----------------------------

data = load_json(INPUT_JSON)
current_count = len(data)

needed = TARGET_TOTAL - current_count
if needed <= 0:
    print("No new items needed. Already at or above target.")
    exit()

print(f"Currently {current_count} items — need {needed} emails to reach {TARGET_TOTAL}")

added = 0

# Track duplicates (author, title, sentence, type)
seen = {(d["author"], d["title"], d["sentence"], d["type"]) for d in data}

with open(INPUT_CSV, newline="", encoding="utf-8", errors="ignore") as f:
    reader = csv.DictReader(f)

    rows = list(reader)
    random.shuffle(rows)

    for row in rows:
        if added >= needed:
            break

        message = (row.get("message") or "").strip()
        if not message:
            continue

        parsed = extract_email_fields(message)
        if not parsed:
            continue

        key = (parsed["author"], parsed["title"], parsed["sentence"], parsed["type"])
        if key in seen:
            continue

        data.append(parsed)
        seen.add(key)
        added += 1

print(f"Added {added} email entries.")

save_json(OUTPUT_JSON, data)
print(f"Saved updated dataset to: {OUTPUT_JSON}")
print(f"Final total: {len(data)}")
