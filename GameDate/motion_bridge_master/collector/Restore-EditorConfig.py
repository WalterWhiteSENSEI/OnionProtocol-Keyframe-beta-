"""Restore the known Runtime Unity Editor UI settings only on an exact original-hash match."""
import argparse
import hashlib
from pathlib import Path
import re

parser = argparse.ArgumentParser()
parser.add_argument("configuration", type=Path)
parser.add_argument("expected_hash", type=Path)
parser.add_argument("backup", type=Path)
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
original = args.configuration.read_bytes()
target = args.expected_hash.read_text(encoding="utf-8-sig").strip().lower()


def sha(data):
    return hashlib.sha256(data).hexdigest()


clean = re.sub(
    rb'(?m)^([^#\r\n=]+ window size = )\{[^\r\n]*\}',
    rb'\g<1>{ "x":0, "y":0, "width":0, "height":0 }',
    original,
).replace(b"REPL console enabled = true", b"REPL console enabled = false")
if sha(original) == target:
    print("Configuration already matches the recorded original.")
elif sha(clean) != target:
    raise ValueError("Candidate changes do not reproduce the original bytes; no write performed.")
elif args.apply:
    with args.backup.open("xb") as fp:
        fp.write(original)
    args.configuration.write_bytes(clean)
    if sha(args.configuration.read_bytes()) != target:
        raise ValueError("Restored file verification failed.")
    print("Restored and verified SHA256:", target)
else:
    print("Restoration candidate matches original SHA256:", target)
