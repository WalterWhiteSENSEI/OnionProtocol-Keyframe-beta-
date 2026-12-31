"""Synthetic pilot benchmark. No network or LLM invocation."""
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from .skeleton import upper_body_model
from .fk import forward
from .transforms import transform
from .snapshot import from_fk, Collider
from .query import Query


def generate(n=24,seed=20261129):
    rng=np.random.default_rng(seed); model=upper_body_model(); rows=[]
    for i in range(n):
        q=np.deg2rad(rng.uniform([-45,-60,-45,15,-60,-45,15],[45,60,45,125,60,45,125]))
        R=Rotation.from_euler('xyz',rng.uniform(-180,180,3),degrees=True).as_matrix()
        root=transform(R,rng.uniform(-1,1,3))
        s=from_fk(model,forward(model,q,root),id=f'p{i:03}',anatomical={'right_wrist':np.eye(3)},colliders={
            'right_forearm':Collider('right_forearm','right_elbow','capsule',[0,0,0],[0,.25,0],.035),
            'left_forearm':Collider('left_forearm','left_elbow','capsule',[0,0,0],[0,.25,0],.035)},collision_pairs=(('right_forearm','left_forearm'),))
        query=Query(s)
        raw={'convention':s.to_dict()['convention'],'bones':{k:{'parent':s.parents[k],'position_m':T[:3,3].tolist(),'rotation_xyzw':Rotation.from_matrix(T[:3,:3]).as_quat().tolist()} for k,T in s.world.items()},'palm_axis_in_right_wrist':[0,0,1],'threshold_m':.02,'contact_threshold_m':.005,'colliders':s.to_dict()['colliders'],'collision_pairs':s.to_dict()['collision_pairs']}
        body=query.relative('right_wrist','right_shoulder','pelvis'); world=query.relative('right_wrist','right_shoulder','world'); flex=query.flexion('right_shoulder','right_elbow','right_wrist'); palm=query.orientation('right_wrist',[0,0,1],'pelvis'); col=query.collision('right_forearm','left_forearm')
        facts=[body,world,flex,palm,col]
        numeric=[{k:v for k,v in f.items() if k not in ('label','labels')} for f in facts]
        # Exactly the same question and answer options in every arm.
        questions=[('body_z','骨盆参考系中，右腕相对右肩的高度关系？',['above','below','approximately_aligned'],body['labels'][2]),('world_z','世界参考系中，右腕相对右肩的高度关系？',['above','below','approximately_aligned'],world['labels'][2]),('frame_agreement','以上两个参考系的高度关系标签是否相同？',['same','different'],'same' if body['labels'][2]==world['labels'][2] else 'different'),('flexion','右肘无符号几何屈曲角是否大于90度？',['yes','no'],'yes' if flex['value']>np.pi/2 else 'no'),('palm','骨盆参考系中掌面法线Z分量是否为正？',['yes','no'],'yes' if palm['value'][2]>0 else 'no'),('gap','两个前臂代理的间隙状态？重叠 g<-1e-10；相切 |g|<=1e-10；近接触 1e-10<g<=0.005+1e-10；其他分离。',['overlap','tangent','near_contact','separated'],col['label'])]
        for key,text,options,answer in questions:
            rows.append(dict(id=f'{s.id}_{key}',pose_id=s.id,category=key,question=text,options=options,answer=answer,representations={'A':raw,'B':{'raw':raw,'geometry':numeric},'C':{'raw':raw,'geometry':numeric,'semantics':facts}}))
    return rows


def export(out,n=24,seed=20261129):
    out=Path(out); out.mkdir(parents=True,exist_ok=True); rows=generate(n,seed)
    def write(name,items):
        with (out/name).open('w',encoding='utf-8') as f:
            for item in items: f.write(json.dumps(item,ensure_ascii=False,allow_nan=False)+'\n')
    write('answer_key.jsonl',({k:r[k] for k in ('id','pose_id','category','answer')} for r in rows))
    for arm in 'ABC':
        write(f'prompts_{arm}.jsonl',(dict(id=r['id'],messages=[{'role':'system','content':'按给定数据与定义回答。只输出一个选项字符串，不解释。位置标签阈值0.02m，数值边界容差1e-10；坐标轴语义相对于指定参考系。'},{'role':'user','content':json.dumps(dict(data=r['representations'][arm],question=r['question'],options=r['options']),ensure_ascii=False)}]) for r in rows))
    return len(rows)


def score(key,answers):
    expected={r['id']:r for r in key}; observed={}
    for r in answers:
        if r['id'] not in expected or r['id'] in observed: raise ValueError('unknown or duplicate answer ID')
        observed[r['id']]=r['answer']
    stats={}
    for name in ['all']+sorted({r['category'] for r in key}):
        subset=[r for r in key if name=='all' or r['category']==name]
        hits=sum(observed.get(r['id'])==r['answer'] for r in subset)
        missing=sum(r['id'] not in observed for r in subset)
        stats[name]=dict(total=len(subset),correct=hits,missing=missing,accuracy=hits/len(subset))
    return stats
