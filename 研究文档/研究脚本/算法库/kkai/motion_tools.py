"""Local, provider-neutral tool contract. No network, file access or live game writes.
External callers must handle model choice and permissions; all outputs are JSON-compatible.
"""
from dataclasses import asdict
import json
import numpy as np
from scipy.spatial.transform import Rotation
from .collision import gap
from .motion_solver import Goal, solve_pose
from .motion_timeline import Timeline, generate, validate, refine, retime, smooth_candidate


def clean(x):
    if isinstance(x,np.ndarray): return x.tolist()
    if isinstance(x,np.generic): return x.item()
    if isinstance(x,dict): return {k:clean(v) for k,v in x.items()}
    if isinstance(x,(tuple,list)): return [clean(v) for v in x]
    return x


class MotionSession:
    def __init__(self,rig):
        self.rig=rig; self.timeline=None; self.motion=None; self.audit=None; self.revision=0; self.log=[]; self.last_solution=None
    def invalidate(self): self.revision+=1; self.motion=self.audit=self.last_solution=None
    def describe(self):
        return dict(**self.rig.metadata(),landmarks=list(self.rig.landmarks),proxies=list(self.rig.proxy_specs),channel_bounds={n:[float(l),float(h)] for n,l,h in zip(self.rig.channels,self.rig.lower,self.rig.upper)},initial=self.rig.parameters(self.rig.initial),revision=self.revision,goal_kinds=['position','orientation','direction','distance','height','parameter','gap','clearance']+(['support'] if self.rig.pose(self.rig.initial).com is not None else []),orientation='xyzw, world or reference bone rotation; tolerance radians; direction uses bone +Z not anatomical normal')
    def create_timeline(self,duration_s,fps=30,interpolation='pchip'):
        self.timeline=Timeline(self.rig,duration_s,fps,interpolation); self.invalidate(); return dict(revision=self.revision,duration_s=duration_s)
    def q_at(self,time_s):
        if self.timeline is None:
            if time_s!=0: raise ValueError('create timeline first')
            return self.rig.initial.copy()
        self.timeline._time(time_s)
        return self.motion.sample(time_s) if self.motion is not None else self.timeline.sample(time_s)
    def get_pose(self,time_s=0):
        q=self.q_at(time_s); p=self.rig.pose(q)
        return dict(time_s=time_s,parameters=self.rig.parameters(q),unit=self.rig.unit,positions=p.positions,rotation_xyzw={k:Rotation.from_matrix(r).as_quat() for k,r in p.rotations.items()},revision=self.revision,source='generated' if self.motion is not None else 'key_track_or_initial',scope=self.rig.scope)
    def query_spatial_relation(self,subject,reference='world',time_s=0,threshold=.02):
        if not np.isfinite(threshold) or threshold<0: raise ValueError('invalid threshold')
        p=self.rig.pose(self.q_at(time_s)); R=np.eye(3) if reference=='world' else p.rotations[reference]; d=R.T@(p.positions[subject]-(0 if reference=='world' else p.positions[reference])); labels=[pos if x>threshold else neg if x< -threshold else 'aligned' for x,pos,neg in zip(d,['right','front','above'],['left','behind','below'])]
        return dict(value=d,unit=self.rig.unit,distance=float(np.linalg.norm(d)),axis_labels=labels,reference=reference,scope='axis labels, anatomical only for calibrated reference',threshold=threshold,rotation_xyzw=Rotation.from_matrix(R.T@p.rotations[subject]).as_quat())
    def check_gap(self,a,b,time_s=0):
        p=self.rig.pose(self.q_at(time_s)); return dict(gap=gap(p.proxies[a],p.proxies[b]),unit=self.rig.unit,scope='proxy geometry, not measured skin contact')
    def solve_pose(self,time_s,goals,active=None):
        res=solve_pose(self.rig,[Goal(**g) for g in goals],self.q_at(time_s),active); self.last_solution=dict(revision=self.revision,time_s=time_s,result=res); return res
    def set_keyframe(self,time_s,values):
        self.timeline.set_keyframe(time_s,values); self.invalidate(); return dict(revision=self.revision)
    def commit_solution(self,channels=None):
        s=self.last_solution
        if s is None or s['revision']!=self.revision or not s['result']['feasible']: raise ValueError('no feasible current solution')
        if self.timeline is None: raise ValueError('create timeline first')
        # Preserve solved values, but do not force unrelated channels into every key.
        q=s['result']['q']; names=list(self.rig.channels if channels is None else channels); base=self.timeline.sample(s['time_s']); omitted=[n for i,n in enumerate(self.rig.channels) if n not in names and abs(q[i]-base[i])>1e-8]
        if omitted: raise ValueError('commit must include all changed channels: '+', '.join(omitted))
        values={n:q[self.rig.index[n]] for n in names}; self.timeline.set_keyframe(s['time_s'],values); self.invalidate(); return dict(revision=self.revision,committed=len(values))
    def remove_keyframe(self,time_s,channels):
        self.timeline.remove_keyframe(time_s,channels); self.invalidate(); return dict(revision=self.revision)
    def add_interval(self,start_s,end_s,goal):
        g=Goal(**goal); g.residual(self.rig,self.rig.initial,self.rig.pose(self.rig.initial)); self.timeline.add_interval(start_s,end_s,g); self.invalidate(); return dict(revision=self.revision)
    def add_goal_track(self,goal,keys):
        g=Goal(**goal); g.residual(self.rig,self.rig.initial,self.rig.pose(self.rig.initial)); self.timeline.add_goal_track(g,keys); self.invalidate(); return dict(revision=self.revision)
    def generate_motion(self,active=None,correct=True,lock_keys=True,refine_passes=1):
        m=generate(self.timeline,active,correct,lock_keys); m,a=refine(self.timeline,m,active,refine_passes if correct else 0); self.motion=m; self.audit=a; return dict(samples=len(m.times),validation=a,revision=self.revision)
    def validate_motion(self,substeps=2):
        if self.motion is None: raise ValueError('generate motion first')
        self.audit=validate(self.timeline,self.motion,substeps); return self.audit
    def export_motion(self,allow_failed=False):
        if self.motion is None or self.audit is None: raise ValueError('generate and validate first')
        if not self.audit['feasible'] and not allow_failed: raise ValueError('sampled validation failed')
        return dict(**self.motion.to_dict(self.rig),timeline=self.timeline.to_dict(),validation=self.audit,revision=self.revision,actuation_status='offline_only')
    def smooth_motion(self,active=None,strength=.1):
        if self.motion is None: raise ValueError('generate motion first')
        m,report=smooth_candidate(self.timeline,self.motion,active,strength)
        if report['accepted']: self.motion=m; self.audit=report['validation']; self.revision+=1;self.last_solution=None
        return report
    def retime_motion(self,factor):
        if self.motion is None: raise ValueError('generate motion first')
        t,m,a=retime(self.timeline,self.motion,factor);self.timeline=t;self.motion=m;self.audit=a;self.revision+=1;self.last_solution=None
        return dict(revision=self.revision,duration_s=t.duration,validation=a)
    def get_timeline(self): return self.timeline.to_dict()
    def dispatch(self,name,args):
        if name not in TOOLS: return dict(ok=False,error='unknown tool')
        try:
            if not isinstance(args,dict): raise ValueError('arguments must be object')
            value=clean(getattr(self,name)(**args)); json.dumps(value,allow_nan=False); result=dict(ok=True,result=value)
        except (ValueError,TypeError,KeyError,AttributeError,RuntimeError) as e: result=dict(ok=False,error=str(e))
        self.log.append(dict(tool=name,arguments=clean(args),revision=self.revision,response=result)); return result


TOOLS={
'describe':('Describe rig, units, verified channels and limits',{}),
'create_timeline':('Create new motion timeline',{'duration_s':'number','fps':'number','interpolation':'string'}),
'get_pose':('Query pose at time',{'time_s':'number'}),
'query_spatial_relation':('Query relative position and rotation',{'subject':'string','reference':'string','time_s':'number','threshold':'number'}),
'check_gap':('Query proxy geometry gap',{'a':'string','b':'string','time_s':'number'}),
'solve_pose':('Solve space/parameter goals offline, does not commit',{'time_s':'number','goals':'array','active':'array'}),
'set_keyframe':('Set sparse parameter values at time',{'time_s':'number','values':'object'}),
'commit_solution':('Commit latest feasible solve as sparse key',{'channels':'array'}),
'remove_keyframe':('Remove parameter key',{'time_s':'number','channels':'array'}),
'add_interval':('Add sustained constraint over time',{'start_s':'number','end_s':'number','goal':'object'}),
'add_goal_track':('Add time-varying target',{'goal':'object','keys':'array'}),
'get_timeline':('Read sparse timeline',{}),
'generate_motion':('Sample and correct motion; no live action',{'active':'array','correct':'boolean','lock_keys':'boolean','refine_passes':'integer'}),
'smooth_motion':('Try acceleration regularization; accept only if constraints still pass',{'active':'array','strength':'number'}),
'retime_motion':('Uniformly scale motion and all event times',{'factor':'number'}),
'validate_motion':('Independently recheck sampled motion',{'substeps':'integer'}),
'export_motion':('Return offline parameters and validation report',{'allow_failed':'boolean'})}


def tool_manifest():
    import inspect
    out=[]
    for name,(description,fields) in TOOLS.items():
        required=[n for n,p in inspect.signature(getattr(MotionSession,name)).parameters.items() if n!='self' and p.default is inspect.Parameter.empty]
        props={n:dict(type=t,**({'items':{'type':'string'}} if t=='array' else {})) for n,t in fields.items()}
        numeric={'type':'number'}; vec={'type':'array','items':numeric}; target={'anyOf':[numeric,vec,{'type':'array','items':{'type':'string'}}]}
        goal={'type':'object','properties':{'kind':{'type':'string','enum':['position','orientation','distance','gap','clearance','height','support','parameter','direction']},'subject':{'type':'string'},'reference':{'type':'string'},'target':target,'tolerance':{'type':'number','exclusiveMinimum':0},'hard':{'type':'boolean'},'weight':{'type':'number','exclusiveMinimum':0},'id':{'type':'string'}},'required':['kind','target'],'additionalProperties':False,'description':'Units from describe: position/height/gap in rig length unit; orientation xyzw, error rad; parameter uses its channel unit; support target is explicit contact landmark list.'}
        if 'goal' in props: props['goal']=goal
        if 'goals' in props: props['goals']={'type':'array','items':goal}
        if 'keys' in props: props['keys']={'type':'array','items':{'type':'object','properties':{'time_s':numeric,'value':target},'required':['time_s','value'],'additionalProperties':False}}
        if 'values' in props: props['values']={'type':'object','additionalProperties':numeric}
        if 'interpolation' in props: props['interpolation']={'type':'string','enum':['pchip','linear','smoothstep','hold']}
        out.append(dict(name=name,description=description,parameters=dict(type='object',properties=props,required=required,additionalProperties=False)))
    return out
