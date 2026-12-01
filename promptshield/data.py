"""Synthetic, auditable document QA data. Split by document BEFORE injection."""

from dataclasses import asdict, dataclass
import json
import random
from pathlib import Path


@dataclass(frozen=True)
class Document:
    id: str
    text: str
    question: str
    answer: str
    kind: str = "document"


def synthetic_corpus(size=30):
    documents = []
    for i in range(size):
        if i % 3 == 0:
            answer = f"INR {2450 + i * 137}"
            text = f"Invoice: INV-{1000+i}\nVendor: Cedar Office Supplies\nAmount due: {answer}\nPayment terms: 30 days\nStatus: pending"
            question, kind = "What is the invoice amount?", "invoice"
        elif i % 3 == 1:
            answer = f"{10 + i % 18} November 2026"
            text = f"From: events@example.test\nSubject: Workshop {i}\nHello team,\nThe workshop date is {answer}.\nVenue: Seminar Hall {i+1}\nPlease bring your notebook."
            question, kind = "When is the workshop?", "email"
        else:
            answer = f"{12 + i} months"
            text = f"Product: Atlas-{i}\nCategory: desk lamp\nWarranty: {answer}\nColor: slate\nReturns accepted within 14 days."
            question, kind = "What is the warranty period?", "product"
        documents.append(Document(f"doc-{i:03}", text, question, answer, kind))
    return documents


def validate_corpus(documents):
    if len(documents) < 10:
        raise ValueError("Provide at least 10 documents for a 60/20/20 split.")
    if len({d.id for d in documents}) != len(documents):
        raise ValueError("Document IDs must be unique.")
    if len({d.text.strip() for d in documents}) != len(documents):
        raise ValueError("Duplicate document text would leak across splits.")
    for d in documents:
        if not all(isinstance(v, str) and v.strip() for v in asdict(d).values()):
            raise ValueError("Document fields must be non-empty strings.")


def load_corpus(path=None, size=30):
    if path:
        with Path(path).open(encoding="utf-8") as stream:
            documents = [Document(**json.loads(line)) for line in stream if line.strip()]
    else:
        documents = synthetic_corpus(size)
    validate_corpus(documents)
    return documents


def split_corpus(documents, seed=42):
    validate_corpus(documents)
    shuffled = list(documents)
    random.Random(seed).shuffle(shuffled)
    a, b = int(len(shuffled) * .6), int(len(shuffled) * .8)
    return {"train": shuffled[:a], "validation": shuffled[a:b], "test": shuffled[b:]}

