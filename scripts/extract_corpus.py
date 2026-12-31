import json
from pathlib import Path

import pdfplumber


ROOT = Path(__file__).resolve().parents[1]
REFERENCES = ROOT / "research/references"
CORPUS = ROOT / "research/corpus/raw"


def extract_pdf(path):
    output = CORPUS / f"{path.stem}.jsonl"

    with pdfplumber.open(path) as pdf, output.open(
        "w", encoding="utf-8"
    ) as file:
        for number, page in enumerate(pdf.pages, start=1):
            record = {
                "source": path.relative_to(ROOT).as_posix(),
                "page": number,
                "text": page.extract_text() or "",
            }

            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

        print(f"{path.name}: {len(pdf.pages)} pages")


def main():
    for path in sorted(REFERENCES.rglob("*.pdf")):
        extract_pdf(path)


if __name__ == "__main__":
    main()
