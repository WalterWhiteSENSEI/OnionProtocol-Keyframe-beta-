import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import ARCHIVE, RESULTS, question_file
from kkai.benchmark import export, score

p = argparse.ArgumentParser(description="生成合成题库，或核对已有答卷")
p.add_argument("--out", type=Path, help="题库目录，评分时从此目录读取标准答案")
p.add_argument("--poses", type=int, default=24)
p.add_argument("--answers", type=Path)
args = p.parse_args()
output = args.out or RESULTS / "合成题库"
if args.answers:
    def read(path): return [json.loads(line) for line in Path(path).read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    if args.out is None and not question_file(output).is_file():
        output = ARCHIVE / "合成样本" / "合成题库"
    print(json.dumps(score(read(question_file(output)), read(args.answers)), indent=2))
else:
    if args.poses<1: p.error('--poses must be positive')
    print(f'Prepared {export(output,args.poses)} questions per group; no LLM called.')
