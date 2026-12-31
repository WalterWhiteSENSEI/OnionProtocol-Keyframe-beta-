"""Same-character, grouped real-pose benchmark. No model invocation or medical labels."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import numpy as np
from .semantics import axis_label
from .game_master import jsonl
from .benchmark import score

SEED=20261129
TOL=.02  # Unity units, experimental, not metres


def split_samples(samples, compact, seed=SEED):
    # Union pose families AND equal local-control pose hashes (including root-only edits).
    families={s['sample_id']:s['pose_family_id'] for s in samples}; parent={f:f for f in families.values()}
    def find(f):
        while parent[f]!=f:
            parent[f]=parent[parent[f]]; f=parent[f]
        return f
    first={}
    for s,f in families.items():
        key=compact[s]['local_key']
        if key in first: parent[find(f)]=find(first[key])
        else: first[key]=f
    groups=defaultdict(list)
    for s,f in families.items(): groups[find(f)].append(s)
    rng=np.random.default_rng(seed); keys=sorted(groups); rng.shuffle(keys)
    # Keep group integrity; allocate by relative deficit from 60/20/20.
    keys.sort(key=lambda k:-len(groups[k])); targets={'train':.6*len(samples),'dev':.2*len(samples),'test':.2*len(samples)}; counts=Counter(); result={}
    for k in keys:
        split=max(targets,key=lambda n:(targets[n]-counts[n])/targets[n]); counts[split]+=len(groups[k]); result.update({s:split for s in groups[k]})
    return result, len(groups)


def p(c,n): return np.array(c['bones'][n]['position_u'])
def rel(c,a,b,frame):
    d=p(c,a)-p(c,b)
    return np.array(c['root_rotation_matrix']).T@d if frame=='root' else d

def geometric_angle(c,a,b,d):
    u=p(c,b)-p(c,a); v=p(c,d)-p(c,b)
    return float(np.degrees(np.arctan2(np.linalg.norm(np.cross(u,v)),u@v)))

def raw(c): return {k:v for k,v in c.items() if k in ('bones','root_rotation_matrix','root_position_u')}

def row(id,split,category,question,options,answer,base,geometry,family,semantic=None):
    return dict(id=id,split=split,category=category,question=question,options=options,answer=answer,family=family,representations={'A':base,'B':{'raw':base,'geometry':geometry},'C':{'raw':base,'geometry':geometry,'semantic':semantic if semantic is not None else {'attribute':category,'label':answer}}})


def build(samples,pairs,compact):
    splits,ngroups=split_samples(samples,compact); rows=[]
    for s in samples:
        sid=s['sample_id']; c=compact[sid]; base=raw(c); f=s['pose_family_id']
        for frame in ('world','root'):
            d=rel(c,'right_wrist','right_shoulder',frame); a=axis_label(d[1],'front','behind',TOL)
            rows.append(row(sid+'_'+frame+'_right_y',splits[sid],frame+'_right_y',f'{frame}参考系中右腕相对右肩的Y轴关系？',['front','behind','approximately_aligned'],a,base,{'relative_vector_u':d.tolist()},f))
        dz=rel(c,'right_wrist','right_shoulder','world'); a=axis_label(dz[2],'above','below',TOL)
        rows.append(row(sid+'_world_z',splits[sid],'world_z','world参考系中右腕相对右肩的Z轴关系？',['above','below','approximately_aligned'],a,base,{'relative_vector_u':dz.tolist()},f))
        dw,db=(rel(c,'right_wrist','right_shoulder',f0) for f0 in ('world','root')); lw,lb=(axis_label(d[1],'front','behind',TOL) for d in (dw,db))
        rows.append(row(sid+'_frame_agreement',splits[sid],'frame_agreement','右腕相对右肩的Y轴关系标签，在world与root参考系是否相同？',['same','different'],'same' if lw==lb else 'different',base,{'world_vector_u':dw.tolist(),'root_vector_u':db.tolist()},f,{'world_y':lw,'root_y':lb}))
        d=rel(c,'left_wrist','left_shoulder','root'); a=axis_label(d[1],'front','behind',TOL)
        rows.append(row(sid+'_root_y',splits[sid],'root_y','root参考系中左腕相对左肩的Y轴关系？',['front','behind','approximately_aligned'],a,base,{'relative_vector_u':d.tolist()},f))
        right=rel(c,'right_wrist','right_shoulder','root'); ar=axis_label(right[1],'front','behind',TOL)
        rows.append(row(sid+'_bilateral_relation',splits[sid],'bilateral_relation','root参考系中左右腕分别相对同侧肩的Y轴关系标签是否相同？',['same','different'],'same' if a==ar else 'different',base,{'left_vector_u':d.tolist(),'right_vector_u':right.tolist()},f,{'left_y':a,'right_y':ar}))
        dl=float(np.linalg.norm(p(c,'left_wrist')-p(c,'head'))); dr=float(np.linalg.norm(p(c,'right_wrist')-p(c,'head'))); a=axis_label(dl-dr,'right','left',TOL)
        rows.append(row(sid+'_distance',splits[sid],'distance','哪侧腕部骨骼原点距头部骨骼原点更近？差值绝对值不超过0.02 U时选择approximately_aligned。',['left','right','approximately_aligned'],a,base,{'left_distance_u':dl,'right_distance_u':dr},f))
        for side,joint,a0,b0,c0 in [('right','elbow','shoulder','elbow','wrist'),('left','knee','hip','knee','ankle')]:
            angle=geometric_angle(c,*[side+'_'+n for n in (a0,b0,c0)]); answer='yes' if angle>8 else 'no'; category=side+'_'+joint+'_angle'
            rows.append(row(sid+'_'+category,splits[sid],category,f'{side}侧{joint}无符号几何折角（伸直为0°）是否大于8°？',['yes','no'],answer,base,{'unsigned_angle_deg':angle},f))
    for pair in pairs:
        a,b=(pair[k] for k in ('before_sample_id','after_sample_id')); ca,cb=compact[a],compact[b]; assert splits[a]==splits[b]
        base={'before':raw(ca),'after':raw(cb)}
        for frame in ('world','root'):
            if frame=='world': d=p(cb,'right_wrist')-p(ca,'right_wrist')
            else: d=rel(cb,'right_wrist','right_shoulder','root')-rel(ca,'right_wrist','right_shoulder','root')
            length=float(np.linalg.norm(d)); answer='yes' if length>TOL+1e-10 else 'no'; category='edit_'+frame
            question='世界空间右腕位置变化距离是否大于0.02 U？' if frame=='world' else '各自root参考系中右腕相对右肩的向量变化范数是否大于0.02 U？'
            rows.append(row(pair['pair_id']+'_'+category,splits[a],category,question,['yes','no'],answer,base,{'delta_u':d.tolist(),'norm_u':length},pair['pose_family_id']))
    return rows,splits,ngroups


SYSTEM='只输出一个选项字符串，不解释。坐标为KKAI右手系，X右、Y前、Z上；长度单位U，不是米。root是Studio角色根Guide的旋转参考系，不是骨盆解剖系；相对向量为R_root转置乘世界差向量。轴向关系大于0.02 U为正，小于-0.02 U为负，否则approximately_aligned（数值容差1e-10 U）。几何折角为连续骨段方向的夹角，伸直为0度，不是带符号解剖屈曲。骨骼名称为暂定语义映射。'


def export(out,samples,pairs,compact):
    out=Path(out); out.mkdir(parents=True,exist_ok=True); rows,splits,ngroups=build(samples,pairs,compact)
    def write(name,items):
        with (out/name).open('w',encoding='utf-8') as f:
            for x in items: f.write(json.dumps(x,ensure_ascii=False,allow_nan=False)+'\n')
    write('answer_key.jsonl',({k:r[k] for k in ('id','split','category','answer','family')} for r in rows))
    for arm in 'ABC':
        write(f'prompts_{arm}.jsonl',(dict(id=r['id'],split=r['split'],messages=[{'role':'system','content':SYSTEM},{'role':'user','content':json.dumps(dict(data=r['representations'][arm],question=r['question'],options=r['options']),ensure_ascii=False)}]) for r in rows))
    distributions={k:dict(Counter(r['answer'] for r in rows if r['category']==k)) for k in sorted({r['category'] for r in rows})}
    summary=dict(questions_per_arm=len(rows),pose_splits=dict(Counter(splits.values())),question_splits=dict(Counter(r['split'] for r in rows)),independent_local_family_components=ngroups,category_answer_counts=distributions,scope='same character; not cross-character',llm_invoked=False,semantic_arm='direct labels for elementary questions; component labels only for frame_agreement and bilateral_relation; report separately')
    (out/'split_assignment.json').write_text(json.dumps(splits,indent=2),encoding='utf-8'); (out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return summary
