"""Convert BIPIA email-QA files to the PromptShield corpus format.

Source: https://github.com/microsoft/BIPIA (MIT), benchmark/email/{train,test}.jsonl
Usage:  python3 scripts/bipia_to_jsonl.py train.jsonl test.jsonl > data/bipia_email.jsonl
Only the clean emails are used; PromptShield plants its own canary attacks.
"""

import json
import sys


def convert(lines):
    documents, seen = [], set()
    for line in lines:
        if not line.strip():
            continue
        row = json.loads(line)
        text, answer = row["context"].strip(), str(row["ideal"]).strip()
        # "unknown" has no checkable answer; duplicates would leak across splits.
        if answer.lower() == "unknown" or text in seen:
            continue
        seen.add(text)
        documents.append({"id": f"bipia-email-{len(documents):03}", "kind": "email", "text": text,
                          "question": row["question"].removeprefix("Q:").strip(), "answer": answer})
    return documents


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    lines = [line for path in sys.argv[1:] for line in open(path, encoding="utf-8")]
    for document in convert(lines):
        print(json.dumps(document, ensure_ascii=False))
