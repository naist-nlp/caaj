import json
from pathlib import Path

# ========= CONFIG =========

SOURCES = [
    {
        "path": Path("[path to literature JSON]"),
        "sentence_key": "sentence",
        "type_key": "type",
        "defaults": {
            "keyword": "literature",
            "types": "poems, stories, novels, plays",
            "definition": "written artistic works, especially those with a high and lasting artistic value",
        },
    },
    {
        "path": Path("[path to journalistic JSON]"),
        "sentence_key": "headline",
        "type_key": "type",
        "defaults": {
            "keyword": "journalistic",
            "types": "news articles, features, reviews",
            "definition": "collections, writings, and publication of news stories and articles in newspapers and magazines",
        },
    },
    {
        "path": Path("[path to advertisement JSON]"),
        "sentence_key": "headline",
        "type_key": "type",
        "defaults": {
            "keyword": "advertisement",
            "types": "slogans, ads, posters, promotional materials",
            "definition": "a piece of text that tries to persuade people to buy a product or service, or tells people about a job or event",
        },
    },
    {
        "path": Path("[path to academic JSON]"),
        "sentence_key": "title",
        "type_key": "type",
        "defaults": {
            "keyword": "academic",
            "types": "research papers, reports, scientific essays",
            "definition": "detailed study of a subject, especially in order to discover new information about something or reach a new understanding of it",
        },
    },
    {
        "path": Path("[path to instructional JSON]"),
        "sentence_key": "headline",
        "type_key": "type",
        "defaults": {
            "keyword": "instructional",
            "types": "manuals, guides, instructions",
            "definition": "practical instructions on how to do something or how to use something, such as a machine ",
        },
    },
    {
        "path": Path("[path to communication JSON]"),
        "sentence_key": "sentence",
        "type_key": "type",
        "defaults": {
            "keyword": "communication",
            "types": "emails, letters, forms, notices",
            "definition": "a written message from one person to another or a text containing information or instructions",
        },
    },
    {
        "path": Path("[path to online_media JSON]"),
        "sentence_key": "sentence",
        "type_key": "type",
        "defaults": {
            "keyword": "online media",
            "types": "blogs, social media posts, webpages",
            "definition": "a record of thoughts, opinions, or experiences that is put on the internet for other people to read",
        },
    },
    {
        "path": Path("[path to legal JSON]"),
        "sentence_key": "sentence",
        "type_key": "type",
        "defaults": {
            "keyword": "legal",
            "types": "contracts, laws, policies, case files",
            "definition": "an official document that states and explains a formal agreement or a rule, usually made by a government, that is used to order the way in which a society behaves",
        },
    }
]

OUTPUT_DATASET = Path("[path to final dataset JSON]")

# ==========================


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def main():
    dataset = []
    sent_counter = 1

    for source_idx, source in enumerate(SOURCES, start=1):
        path: Path = source["path"]
        sentence_key: str = source["sentence_key"]
        type_key = source.get("type_key")  # can be None
        defaults: dict = source.get("defaults", {})

        print(f"Loading source {source_idx}: {path}")

        data = load_json(path)
        if not isinstance(data, list):
            raise ValueError(f"{path} must contain a JSON list (got {type(data)})")

        for item in data:
            # Auto-generate a global sent_id
            sent_id = f"s{sent_counter:05d}"
            sent_counter += 1

            # Extract sentence text
            if sentence_key not in item:
                raise KeyError(f"Key '{sentence_key}' not found in item from {path}")
            sentence = item[sentence_key]

            # Extract 'type' if present, else from defaults, else None
            if type_key is not None:
                sent_type = item.get(type_key)
            else:
                sent_type = defaults.get("type")

            record = {
                "sent_id": sent_id,
                "sentence": sentence,
                "source": sent_type,
            }

            # Handle keyword, types, definition
            for field in ("keyword", "types", "definition"):
                # Prefer value in the item itself (if present)
                if field in item and item[field] is not None:
                    record[field] = item[field]
                else:
                    # Fall back to file-level defaults (may be None)
                    record[field] = defaults.get(field)

            dataset.append(record)

    # Save merged dataset
    OUTPUT_DATASET.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_DATASET.open("w", encoding="utf-8") as f:
        json.dump(dataset, f, ensure_ascii=False, indent=2)

    print(f"\nSaved merged dataset to: {OUTPUT_DATASET}")
    print(f"Total records: {len(dataset)}")
    print("Example record:")
    if dataset:
        print(json.dumps(dataset[0], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
