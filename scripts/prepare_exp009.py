import argparse
import json
from pathlib import Path
from kkai.benchmark import export, score

p=argparse.ArgumentParser(); p.add_argument('--out',default='data/synthetic/exp009'); p.add_argument('--poses',type=int,default=24); p.add_argument('--answers'); args=p.parse_args()
if args.answers:
    def read(path): return [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    print(json.dumps(score(read(Path(args.out)/'answer_key.jsonl'),read(args.answers)),indent=2))
else:
    if args.poses<1: p.error('--poses must be positive')
    print(f'Prepared {export(args.out,args.poses)} questions per group; no LLM called.')
