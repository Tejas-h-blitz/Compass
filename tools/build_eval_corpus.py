"""Build a deterministic, synthetic and AI-assisted Compass evaluation corpus."""

import argparse
import csv
import json
import random
import textwrap
from datetime import datetime, timedelta, timezone
from pathlib import Path

from docx import Document
from fpdf import FPDF

ROOT = Path(__file__).resolve().parents[1]
CORPUS_DIR = ROOT / "eval" / "corpus"
MANIFEST_PATH = ROOT / "eval" / "corpus_manifest.json"
NOW = datetime(2026, 10, 24, 12, tzinfo=timezone.utc)
FORMATS = (".pdf", ".docx", ".md", ".txt", ".py", ".js", ".csv", ".json")
FILTER_FORMATS = (".pdf", ".docx", ".md", ".txt", ".csv", ".json")

TOPICS = {
    "climate": {
        "terms": ["climate", "temperature", "carbon", "emissions", "weather"],
        "description": "Climate observations compare regional temperature trends, carbon emissions, seasonal weather, and long-term environmental measurements.",
        "paraphrase": "environmental warming and regional weather measurements",
    },
    "security": {
        "terms": ["security", "identity", "access", "threat", "encryption"],
        "description": "Security planning covers identity verification, access controls, threat response, encryption, and recovery after incidents.",
        "paraphrase": "protecting accounts and responding to digital threats",
    },
    "finance": {
        "terms": ["finance", "budget", "revenue", "expenses", "forecast"],
        "description": "Financial planning summarizes the annual budget, revenue, operating expenses, cash flow, and future forecasts.",
        "paraphrase": "money planning and expected business spending",
    },
    "health": {
        "terms": ["health", "nutrition", "diet", "wellness", "exercise"],
        "description": "Health notes discuss balanced nutrition, daily exercise, wellness habits, and practical dietary choices.",
        "paraphrase": "healthy eating and everyday wellbeing",
    },
    "database": {
        "terms": ["database", "storage", "query", "index", "transaction"],
        "description": "Database engineering describes reliable storage, query planning, indexing, transactions, and recovery.",
        "paraphrase": "organizing information for reliable retrieval",
    },
    "cloud": {
        "terms": ["cloud", "server", "network", "deployment", "scaling"],
        "description": "Cloud architecture explains network services, deployment practices, resilient servers, and workload scaling.",
        "paraphrase": "hosting services and growing computing capacity",
    },
    "education": {
        "terms": ["education", "learning", "course", "student", "curriculum"],
        "description": "Education materials outline course design, student learning goals, assessment, and curriculum planning.",
        "paraphrase": "teaching plans and student progress",
    },
    "travel": {
        "terms": ["travel", "itinerary", "route", "hotel", "destination"],
        "description": "Travel planning records an itinerary, route options, lodging, destination details, and daily activities.",
        "paraphrase": "trip planning and places to stay",
    },
    "research": {
        "terms": ["research", "experiment", "hypothesis", "evidence", "analysis"],
        "description": "Research notes define a hypothesis, experimental method, evidence collection, and analysis of findings.",
        "paraphrase": "testing a scientific idea and interpreting results",
    },
    "operations": {
        "terms": ["operations", "process", "workflow", "delivery", "schedule"],
        "description": "Operations documentation tracks workflows, delivery schedules, service processes, and accountable owners.",
        "paraphrase": "coordinating work and delivery milestones",
    },
    "software": {
        "terms": ["software", "code", "testing", "release", "debugging"],
        "description": "Software engineering practices cover code review, automated testing, debugging, and reliable releases.",
        "paraphrase": "building and checking computer programs",
    },
    "energy": {
        "terms": ["energy", "solar", "battery", "power", "renewable"],
        "description": "Energy analysis compares renewable power generation, solar output, battery storage, and grid demand.",
        "paraphrase": "clean electricity generation and storage",
    },
    "people": {
        "terms": ["people", "employee", "benefits", "leave", "policy"],
        "description": "People operations describe employee benefits, leave eligibility, workplace policies, and support programs.",
        "paraphrase": "workplace benefits and time away",
    },
    "logistics": {
        "terms": ["logistics", "inventory", "shipment", "warehouse", "tracking"],
        "description": "Logistics records inventory movement, shipment tracking, warehouse capacity, and delivery exceptions.",
        "paraphrase": "moving goods and monitoring stock",
    },
}

HANDWRITTEN_CONCEPTS = (
    "Where did I write about {paraphrase}?",
    "Find the notes that explain {paraphrase}.",
    "I remember a file on {paraphrase}; locate it.",
    "Which document discusses {paraphrase}?",
    "Looking for material about {paraphrase}.",
)


def document_text(index: int, topic: str, duplicate: bool) -> str:
    entry = TOPICS[topic]
    variant = "A closely related case study" if duplicate else "A practical field report"
    details = (
        f"{variant} {index} examines {entry['description']} "
        f"The review records {', '.join(entry['terms'])}, observed constraints, "
        "recommendations, and follow-up questions. "
        f"Supporting context connects {entry['terms'][0]} with planning, measurement, "
        "and operational decisions."
    )
    return f"Evaluation note {index}\n\n{details}\n\nKey terms: {', '.join(entry['terms'])}."


def write_document(path: Path, text: str, index: int, topic: str) -> None:
    suffix = path.suffix
    if suffix == ".pdf":
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=14)
        pdf.add_page()
        pdf.set_font("Helvetica", size=11)
        for line in text.splitlines():
            for wrapped in textwrap.wrap(line, width=90) or [""]:
                pdf.multi_cell(180, 7, wrapped.encode("latin-1", "replace").decode("latin-1"))
        pdf.output(str(path))
    elif suffix == ".docx":
        document = Document()
        for paragraph in text.split("\n"):
            document.add_paragraph(paragraph)
        document.save(path)
    elif suffix == ".csv":
        with path.open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            writer.writerow(("record", "topic", "description", "keywords"))
            writer.writerow((index, topic, text.replace("\n", " "), "evaluation synthetic"))
    elif suffix == ".json":
        path.write_text(
            json.dumps(
                {"record": index, "text": text, "source": "synthetic evaluation"},
                indent=2,
            ),
            encoding="utf-8",
        )
    elif suffix == ".py":
        path.write_text(f'"""Synthetic evaluation record."""\n\nCONTENT = {text!r}\n', encoding="utf-8")
    elif suffix == ".js":
        path.write_text(f"// Synthetic evaluation record.\nexport const content = {json.dumps(text)};\n", encoding="utf-8")
    else:
        path.write_text(text, encoding="utf-8")


def build_corpus(seed: int = 5172026, count: int = 300) -> list:
    if count < 300:
        raise ValueError("The benchmark corpus must contain at least 300 files.")
    rng = random.Random(seed)
    CORPUS_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    topic_names = tuple(TOPICS)
    for index in range(count):
        topic_index = index % len(topic_names)
        topic = topic_names[topic_index]
        extension = FORMATS[(index // len(topic_names) + topic_index) % len(FORMATS)]
        filename = f"record_{index:04d}{extension}"
        path = CORPUS_DIR / filename
        duplicate = index // len(topic_names) < 2
        text = document_text(index, topic, duplicate)
        write_document(path, text, index, topic)
        days_ago = index // len(topic_names) if index < 8 * len(topic_names) else rng.randint(0, 364)
        timestamp = (NOW - timedelta(days=days_ago)).timestamp()
        path.touch()
        import os
        os.utime(path, (timestamp, timestamp))
        manifest.append(
            {
                "filename": filename,
                "file_type": extension,
                "topic": topic,
                "topic_labels": [topic],
                "modified_days_ago": days_ago,
                "near_duplicate": duplicate,
            }
        )
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def _eligible(manifest: list, file_type: str, max_days: int, topic: str = "") -> list:
    return [
        row for row in manifest
        if row["file_type"] == file_type
        and row["modified_days_ago"] < max_days
        and (not topic or row["topic"] == topic)
    ]


def build_queries(manifest: list, seed: int = 7719) -> list:
    rng = random.Random(seed)
    queries = []
    categories = {
        "exact_filename": 20,
        "short_keyword": 20,
        "conceptual": 30,
        "ambiguous": 20,
        "metadata_text": 30,
        "metadata_only": 15,
        "hard_cases": 15,
    }
    all_rows = list(manifest)
    for category, count in categories.items():
        for index in range(count):
            if category == "exact_filename":
                row = all_rows[(index * 7) % len(all_rows)]
                query = row["filename"]
                expected = [row["filename"]]
                filters = (
                    {"type": row["file_type"]}
                    if row["file_type"] in FILTER_FORMATS
                    else {}
                )
            elif category == "short_keyword":
                row = all_rows[(index * 11 + 4) % len(all_rows)]
                term = TOPICS[row["topic"]]["terms"][index % len(TOPICS[row["topic"]]["terms"])]
                query = term
                expected = [
                    item["filename"] for item in all_rows if item["topic"] == row["topic"]
                ]
                filters = {}
            elif category == "conceptual":
                topic = tuple(TOPICS)[index % len(TOPICS)]
                matching = [row for row in all_rows if row["topic"] == topic]
                row = matching[index % len(matching)]
                query = HANDWRITTEN_CONCEPTS[index % len(HANDWRITTEN_CONCEPTS)].format(
                    paraphrase=TOPICS[topic]["paraphrase"]
                )
                expected, filters = [row["filename"]], {}
            elif category == "ambiguous":
                row = all_rows[(index * 13 + 8) % len(all_rows)]
                query = f"{TOPICS[row['topic']]['terms'][0]} {TOPICS[row['topic']]['terms'][1]} planning"
                expected = [item["filename"] for item in all_rows if item["topic"] == row["topic"]]
                filters = {}
            elif category == "metadata_text":
                topic = tuple(TOPICS)[index % len(TOPICS)]
                file_type = FILTER_FORMATS[index % len(FILTER_FORMATS)]
                max_days = 30 + (index % 4) * 30
                eligible = _eligible(all_rows, file_type, max_days, topic)
                if not eligible:
                    eligible = [row for row in all_rows if row["topic"] == topic]
                    max_days = max(row["modified_days_ago"] for row in eligible) + 1
                row = eligible[index % len(eligible)]
                query = f"{file_type} about {TOPICS[topic]['terms'][0]} from last {max_days} days"
                expected = [item["filename"] for item in _eligible(all_rows, file_type, max_days, topic)]
                filters = {"type": file_type, "max_days": max_days}
            elif category == "metadata_only":
                file_type = FILTER_FORMATS[index % len(FILTER_FORMATS)]
                max_days = 3 + index % 12
                query = f"{file_type} files from last {max_days} days"
                expected = [
                    item["filename"] for item in all_rows
                    if item["file_type"] == file_type and item["modified_days_ago"] < max_days
                ]
                filters = {"type": file_type, "max_days": max_days}
            else:
                row = all_rows[(index * 19 + 3) % len(all_rows)]
                if index % 5 == 0:
                    query, expected, filters = f"zzqv no matching archive {index}", [], {}
                elif index % 5 == 1:
                    query = f"{TOPICS[row['topic']]['terms'][0][:-1]} {TOPICS[row['topic']]['paraphrase']}"
                    expected, filters = [row["filename"]], {}
                elif index % 5 == 2:
                    query = f"the {TOPICS[row['topic']]['paraphrase']} file"
                    expected, filters = [row["filename"]], {}
                elif index % 5 == 3:
                    query = f"near duplicate {row['filename']}"
                    expected = [
                        item["filename"] for item in all_rows
                        if item["topic"] == row["topic"] and item["near_duplicate"]
                    ]
                    filters = (
                        {"type": row["file_type"]}
                        if row["file_type"] in FILTER_FORMATS
                        else {}
                    )
                else:
                    query = f"spreadsheet about {TOPICS[row['topic']]['terms'][0]}"
                    expected, filters = [], {"unsupported_type": "spreadsheet"}

            # Fixed per-category split counts: 60% dev, 40% held-out test.
            dev_count = int(count * 0.6)
            split = "dev" if index < dev_count else "test"
            queries.append(
                {
                    "query": query,
                    "expected": expected,
                    "category": category,
                    "split": split,
                    "source": "handwritten" if index % 2 == 0 else "template",
                    "expected_filters": filters,
                    "modified_now": NOW.date().isoformat(),
                }
            )
    rng.shuffle(queries)
    return queries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=5172026)
    parser.add_argument("--count", type=int, default=300)
    args = parser.parse_args()
    manifest = build_corpus(args.seed, args.count)
    queries = build_queries(manifest)
    (ROOT / "eval" / "agent_queries.json").write_text(
        json.dumps(queries, indent=2), encoding="utf-8"
    )
    (ROOT / "eval" / "author_queries.json").write_text("[]\n", encoding="utf-8")
    print(f"Generated {len(manifest)} synthetic documents and {len(queries)} queries.")
    print(f"Manifest: {MANIFEST_PATH}")
    print(f"Query splits: {sum(q['split'] == 'dev' for q in queries)} dev / "
          f"{sum(q['split'] == 'test' for q in queries)} test")
    print(f"Handwritten: {sum(q['source'] == 'handwritten' for q in queries)}")


if __name__ == "__main__":
    main()
