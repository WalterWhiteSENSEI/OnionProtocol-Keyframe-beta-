"""Explicit research runner for a configured chat-completions-compatible HTTP endpoint.
No API call unless --endpoint and --model are supplied. Answers can also be scored offline.
"""
import argparse, hashlib, json, os, time, urllib.request, urllib.error
from pathlib import Path
import sys
from collections import Counter

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import ARCHIVE, question_file
from kkai.game_master import jsonl
from kkai.benchmark import score

p = argparse.ArgumentParser(description="运行实机题库，或用 --score-only 离线评分")
p.add_argument("--data", type=Path, default=ARCHIVE / "实机题库")
p.add_argument("--split", choices=["train", "dev", "test"], default="test")
p.add_argument("--arm", choices=["A", "B", "C"], required=True)
p.add_argument("--answers", required=True)
p.add_argument("--score-only", action="store_true")
p.add_argument("--endpoint")
p.add_argument("--model")
p.add_argument("--key-env", default="KKAI_LLM_API_KEY")
p.add_argument("--temperature", type=float)
p.add_argument("--timeout", type=float, default=120)
p.add_argument("--limit", type=int)
a = p.parse_args()
root=Path(a.data); out=Path(a.answers); out.parent.mkdir(parents=True,exist_ok=True); existing=jsonl(out) if out.exists() else []
all_questions = jsonl(question_file(root))
key = [r for r in all_questions if r["split"] == a.split]
expected = {r["id"] for r in key}
if not a.score_only:
    if not a.endpoint or not a.model: p.error('--endpoint (complete request URL) and --model required; or use --score-only')
    prompt_path = question_file(root, a.arm)
    prompts = [r for r in jsonl(prompt_path) if r["split"] == a.split]
    prompt_by_id = {r["id"]: r for r in prompts}
    if set(prompt_by_id)!=expected: raise ValueError('prompt/key mismatch')
    config={'endpoint':a.endpoint,'model':a.model,'temperature':a.temperature,'arm':a.arm,'split':a.split,'prompt_file_sha256':hashlib.sha256(prompt_path.read_bytes()).hexdigest()}
    meta=out.with_suffix(out.suffix+'.meta.json')
    if existing and not meta.exists(): raise ValueError('existing answers lack run metadata')
    if meta.exists() and json.loads(meta.read_text(encoding='utf-8'))!=config: raise ValueError('resume configuration differs')
    meta.write_text(json.dumps(config,indent=2),encoding='utf-8'); done={r['id'] for r in existing}
    pending=[r for r in prompts if r['id'] not in done]
    if a.limit is not None:
        if a.limit<1: p.error('--limit must be positive')
        pending=pending[:a.limit]
    headers={'Content-Type':'application/json'}; secret=os.environ.get(a.key_env)
    if secret: headers['Authorization']='Bearer '+secret
    for r in pending:
        data={'model':a.model,'messages':r['messages']}
        if a.temperature is not None: data['temperature']=a.temperature
        request=urllib.request.Request(a.endpoint,json.dumps(data,ensure_ascii=False).encode(),headers,method='POST'); start=time.perf_counter()
        try:
            with urllib.request.urlopen(request,timeout=a.timeout) as response: payload=json.load(response)
            content=payload['choices'][0]['message']['content']; answer=content.strip() if isinstance(content,str) else ''
            result=dict(id=r['id'],answer=answer,raw_response=content,returned_model=payload.get('model'),usage=payload.get('usage'),elapsed_s=time.perf_counter()-start)
        except (urllib.error.URLError,TimeoutError,KeyError,IndexError,ValueError) as e:
            print(f"Request stopped at {r['id']}: {type(e).__name__}; rerun with same configuration to resume.")
            break
        with out.open('a',encoding='utf-8') as f: f.write(json.dumps(result,ensure_ascii=False,allow_nan=False)+'\n')
        existing.append(result); print(r['id'],len(existing),'/ ',len(key),flush=True)
# Missing answers remain in denominator; explicit exact-string scoring, no fuzzy model judge.
result=score(key,existing); train=[r for r in all_questions if r['split']=='train']; majority={c:Counter(r['answer'] for r in train if r['category']==c).most_common(1)[0][0] for c in {r['category'] for r in train}}
result['majority_train_baseline']=score(key,[{'id':r['id'],'answer':majority[r['category']]} for r in key]); result['response_count']=len(existing); result['complete']=len(existing)==len(key)
(out.with_suffix(out.suffix+'.score.json')).write_text(json.dumps(result,indent=2),encoding='utf-8'); print(json.dumps(result,indent=2))
