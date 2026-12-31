"""Read-only verification of the KKAI research catalog. Python 3.11+."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote

catalog = Path(__file__).resolve().parent
root = catalog.parents[1]


def rows(name):
    with (catalog / name).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def check_digest(entry):
    path = root / entry["path"]
    try:
        with path.open("rb") as stream:
            value = hashlib.file_digest(stream, "sha256").hexdigest()
        if value != entry["sha256"]:
            return f"SHA-256 mismatch: {entry['path']}"
    except OSError as error:
        return str(error)
    return None


def verify(all_files, checkout=False):
    data = rows("逐文件索引.jsonl")
    files = rows("全量清单.jsonl")
    changes = rows("变更记录.jsonl")
    paths = {item["path"]: item for item in files}
    ids = {item["id"] for item in data}
    domains = {item["domain"] for item in rows("跨领域关联.jsonl")}
    errors = []
    tracked = set()
    omitted = set()
    if checkout:
        tracked = set(subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
                      .decode("utf-8").rstrip("\0").split("\0"))
        if not {"README.md", "agentreadme.md", "研究文档/资料索引/逐文件索引.jsonl"} <= tracked:
            raise ValueError("Run --checkout in the KKAI repository")
        errors.extend("Missing tracked file " + p for p in sorted(tracked) if not (root / p).is_file())
        candidates = {p for p in paths if paths[p]["scope"] == "indexed"} - tracked
        candidates.update(row["path"] for row in changes
                          if row["path"] not in tracked and row["path"].startswith("临时（已归档）/"))
        ignored = subprocess.check_output(["git", "check-ignore", "--no-index", "--stdin", "-z"],
                                          input=("\0".join(sorted(candidates)) + "\0").encode(), cwd=root)
        omitted = set(ignored.decode().rstrip("\0").split("\0"))
        errors.extend("Unpublished index entry " + p for p in sorted(candidates - omitted))

    def local_only(path):
        return path in omitted

    if len(ids) != len(data) or len(domains) != 14:
        errors.append("Inconsistent IDs or taxonomy")
    if {item["original_path"] for item in data} != {p for p in paths if paths[p]["scope"] == "indexed"}:
        errors.append("Inventory and index paths differ")
    for item in data:
        entry = paths.get(item["original_path"], {})
        if (entry.get("id"), entry.get("sha256")) != (item["id"], item["sha256"]):
            errors.append("Inconsistent inventory entry " + item["id"])
        if set(item["related_ids"]) - ids:
            errors.append("Missing related ID for " + item["id"])
        if {item["primary_category"], *item["secondary_categories"]} - domains:
            errors.append("Unknown domain for " + item["id"])
        for key in ("notes_path", "source_context_path", "archive_path", "license_path"):
            if item.get(key) and not local_only(item[key]) and not (root / item[key]).is_file():
                errors.append("Missing reference " + item[key])
    for row in rows("跨领域关联.jsonl"):
        if set(row["evidence_ids"]) - ids or set(row["related"]) - domains:
            errors.append("Unresolved domain " + row["domain"])
    # 旧稿使用首次登记时的路径生成 SRC 编号，目录调整后仍可按编号查证据。
    for item in data:
        source = item.get("previous_path", item["original_path"])
        expected = "SRC-" + hashlib.sha256(source.encode()).hexdigest()[:12].upper()
        if item["id"] != expected:
            errors.append("Unexpected source ID " + item["id"])
    for filename, columns in [("成果表.csv", ("原始记录或脚本", "结果文件")),
                              ("图表来源.csv", ("文档", "外部文件或对照记录"))]:
        table = root / "研究文档/论文/成果与图源" / filename
        with table.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                for key in columns:
                    value = row[key]
                    if value and value not in paths and not (root / value).is_file():
                        errors.append(f"Missing table reference {filename} -> {value}")
    historical = {(r["origin"], r["target"]): r["current_path"] for r in rows("历史断链.jsonl")}
    selected = [r for r in files if r.get("sha256") and
                (r["path"] in tracked if checkout else all_files or r["scope"] == "indexed")]
    for row in changes:
        if local_only(row["path"]):
            continue
        path = root / row["path"]
        if not path.exists():
            errors.append("Missing output " + row["path"])
        if row.get("sha256"):
            selected.append(row)
        if path.suffix.lower() == ".md" and path.is_file():
            for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
                if target.startswith(("https://", "http://", "#")):
                    continue
                relative = unquote(target.split("#")[0])
                destination = (path.parent / relative).resolve()
                if checkout and destination.is_relative_to(root) and local_only(destination.relative_to(root).as_posix()):
                    continue
                replacement = historical.get((row["path"], target))
                if replacement and (root / replacement).is_file():
                    continue
                if not destination.exists():
                    errors.append(f"Broken link {path.name} -> {target}")
    unique = {}
    for row in selected:
        if unique.setdefault(row["path"], row)["sha256"] != row["sha256"]:
            errors.append("Conflicting checksums for " + row["path"])
    selected = list(unique.values())
    with ThreadPoolExecutor(max_workers=8) as pool:
        errors.extend(result for result in pool.map(check_digest, selected) if result)
    summary = {"domains": len(domains), "indexed": len(data), "checked_hashes": len(selected),
               "errors": len(errors), "details": errors[:20]}
    if checkout:
        summary.update(tracked=len(tracked), local_only_indexed=sum(local_only(i["original_path"]) for i in data))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--all", action="store_true", help="Include dependencies and build caches")
    group.add_argument("--checkout", action="store_true", help="Verify published files in a Git checkout")
    args = parser.parse_args()
    raise SystemExit(verify(args.all, args.checkout))
