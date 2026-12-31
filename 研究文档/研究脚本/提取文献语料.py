import json
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pdfplumber


ROOT = Path(__file__).resolve().parents[2]
REFERENCES = ROOT / "研究文档" / "参考文献"


def extract_pdf(path, destination=REFERENCES):
    output = destination / path.relative_to(REFERENCES).with_suffix(".jsonl")
    if output.is_file():
        print(f"已有语料，跳过 {output.name}")
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    source = path.relative_to(ROOT).as_posix()
    with pdfplumber.open(path) as pdf, TemporaryDirectory(dir=output.parent) as temp:
        pending = Path(temp) / output.name
        with pending.open("w", encoding="utf-8") as file:
            for number, page in enumerate(pdf.pages, start=1):
                record = {"source": source, "page": number, "text": page.extract_text() or ""}
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
        pending.replace(output)
        print(f"{path.name}: {len(pdf.pages)} pages")


def main():
    parser = argparse.ArgumentParser(description="按领域提取 PDF 每页文字，默认在文献旁补齐同名 JSONL")
    parser.add_argument("--output", type=Path, default=REFERENCES, help="指定新的提取目录，保留领域层级")
    args = parser.parse_args()
    for path in sorted(REFERENCES.rglob("*.pdf")):
        extract_pdf(path, args.output)


if __name__ == "__main__":
    main()
