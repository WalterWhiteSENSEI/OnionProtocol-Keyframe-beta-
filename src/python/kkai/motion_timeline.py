"""Seconds-based sparse parameter tracks and sampled constraint-aware motion generation."""
from dataclasses import dataclass
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial.transform import Rotation, Slerp
from .motion_solver import Goal, evaluate, solve_pose


class Timeline:
    def __init__(self,rig,duration,fps=30,interpolation='pchip'):
        if not np.isfinite(duration) or duration<=0 or not np.isfinite(fps) or fps<=0 or fps>240 or duration*fps>30000: raise ValueError('invalid duration/fps or sample budget')
        if interpolation not in ('linear','pchip','smoothstep','hold'): raise ValueError('unknown interpolation')
        self.rig=rig; self.duration=float(duration); self.fps=float(fps); self.interpolation=interpolation; self.tracks={}; self.intervals=[]; self.goal_tracks=[]
    def _time(self,t):
        t=float(t)
        if not np.isfinite(t) or not 0<=t<=self.duration: raise ValueError('time outside timeline')
        return t
    def set_keyframe(self,t,values):
        t=self._time(t); prepared=[]
        for name,v in values.items():
            i=self.rig.index[name]; v=float(v)
            if not np.isfinite(v) or not self.rig.lower[i]<=v<=self.rig.upper[i]: raise ValueError('key outside channel bounds: '+name)
            prepared.append((name,v))
        for name,v in prepared: self.tracks.setdefault(name,{})[t]=v
    def remove_keyframe(self,t,channels):
        t=self._time(t)
        for n in channels:
            if n not in self.rig.index: raise ValueError('unknown channel')
        for n in channels:
            self.tracks.get(n,{}).pop(t,None)
    def add_interval(self,start,end,goal):
        start,end=self._time(start),self._time(end)
        if end<start: raise ValueError('reversed interval')
        self.intervals.append((start,end,goal))
    def add_goal_track(self,goal,keys):
        """Time-varying position/orientation/other numerical target. Orientation uses SLERP."""
        if goal.kind=='support': raise ValueError('support uses intervals, not interpolation')
        if len(keys)<2: raise ValueError('at least two goal keys required')
        from dataclasses import replace
        t=[self._time(k['time_s']) for k in keys]
        if np.any(np.diff(t)<=0): raise ValueError('goal keys must strictly increase')
        for k in keys: replace(goal,target=k['value'])
        self.goal_tracks.append((goal,[(a,np.asarray(k['value'],float).tolist()) for a,k in zip(t,keys)]))
    def goals_at(self,t):
        from dataclasses import replace
        out=[g for a,b,g in self.intervals if a-1e-10<=t<=b+1e-10]
        for g,keys in self.goal_tracks:
            x,y=zip(*keys)
            if x[0]-1e-10<=t<=x[-1]+1e-10:
                u=np.clip(t,x[0],x[-1]); vals=np.asarray(y)
                value=slerp_xyzw(x,y,u).tolist() if g.kind=='orientation' else float(np.interp(u,x,vals)) if vals.ndim==1 else [float(np.interp(u,x,col)) for col in vals.T]
                out.append(replace(g,target=value))
        return out
    def key_channels(self,t): return {n for n,keys in self.tracks.items() if any(abs(t-k)<1e-10 for k in keys)}
    def sample(self,t):
        t=self._time(t); q=self.rig.initial.copy()
        for n,keys in self.tracks.items():
            if not keys: continue
            i=self.rig.index[n]; kv={0.:float(q[i]),**keys}; x=np.array(sorted(kv)); y=np.array([kv[k] for k in x]); u=np.clip(t,x[0],x[-1])
            if len(x)==1: v=y[0]
            elif self.interpolation=='pchip': v=PchipInterpolator(x,y)(u)
            elif self.interpolation=='linear': v=np.interp(u,x,y)
            else:
                j=min(len(x)-2,max(0,np.searchsorted(x,u,side='right')-1)); a=(u-x[j])/(x[j+1]-x[j]); a=(0. if a<1 else 1.) if self.interpolation=='hold' else a*a*(3-2*a); v=y[j]+a*(y[j+1]-y[j])
            q[i]=np.clip(v,self.rig.lower[i],self.rig.upper[i])
        return q
    def times(self):
        # Exact event times + uniform requested samples, dedup within numerical precision.
        x=list(np.arange(0,self.duration,1/self.fps))+[0.,self.duration]+[t for keys in self.tracks.values() for t in keys]+[t for a,b,_ in self.intervals for t in (a,b)]
        x += [t for _,keys in self.goal_tracks for t,_ in keys]
        return merge_times(x)
    def repeat(self,count):
        if not isinstance(count,int) or count<1 or count>100: raise ValueError('invalid repetition count')
        if not np.allclose(self.sample(0),self.sample(self.duration),atol=1e-9,rtol=0): raise ValueError('loop endpoints differ; explicitly design a transition')
        out=Timeline(self.rig,self.duration*count,self.fps,self.interpolation)
        for i in range(count):
            for n,keys in self.tracks.items():
                for t in sorted(set(keys)|{0.,self.duration}): out.set_keyframe(i*self.duration+t,{n:self.sample(t)[self.rig.index[n]]})
            for a,b,g in self.intervals: out.add_interval(a+i*self.duration,b+i*self.duration,g)
            for g,keys in self.goal_tracks: out.add_goal_track(g,[dict(time_s=t+i*self.duration,value=v) for t,v in keys])
        return out
    def to_dict(self):
        from dataclasses import asdict
        return dict(schema='kkai.timeline.v1',duration_s=self.duration,fps=self.fps,interpolation=self.interpolation,tracks={n:[dict(time_s=t,value=v) for t,v in sorted(keys.items())] for n,keys in self.tracks.items()},intervals=[dict(start_s=a,end_s=b,goal=asdict(g)) for a,b,g in self.intervals],goal_tracks=[dict(goal=asdict(g),keys=[dict(time_s=t,value=v) for t,v in keys]) for g,keys in self.goal_tracks])
    @classmethod
    def from_dict(cls,rig,d):
        if d['schema']!='kkai.timeline.v1': raise ValueError('unsupported timeline')
        out=cls(rig,d['duration_s'],d['fps'],d['interpolation'])
        for n,keys in d['tracks'].items():
            for k in keys: out.set_keyframe(k['time_s'],{n:k['value']})
        for v in d['intervals']: out.add_interval(v['start_s'],v['end_s'],Goal(**v['goal']))
        for v in d.get('goal_tracks',[]): out.add_goal_track(Goal(**v['goal']),v['keys'])
        return out


def merge_times(values):
    out=[]
    for t in sorted(map(float,values)):
        if not out or t-out[-1]>1e-10: out.append(t)
        else: out[-1]=t
    return np.array(out)


def slerp_xyzw(times,quats,query):
    """Shortest-path orientation interpolation. Not applied to raw Euler control curves."""
    return Slerp(np.asarray(times,float),Rotation.from_quat(quats))(query).as_quat()


@dataclass
class Motion:
    times: np.ndarray
    q: np.ndarray
    reports: list
    interpolation: str = 'linear'
    def __post_init__(self):
        self.times=np.asarray(self.times,float); self.q=np.asarray(self.q,float)
        if len(self.times)<2 or self.q.ndim!=2 or len(self.times)!=len(self.q) or np.any(np.diff(self.times)<=0) or not np.isfinite(self.times).all() or not np.isfinite(self.q).all() or self.interpolation not in ('linear','hold'): raise ValueError('invalid motion')
    def sample(self,t):
        if not self.times[0]-1e-10<=t<=self.times[-1]+1e-10: raise ValueError('time outside motion')
        if self.interpolation=='hold': return self.q[min(len(self.q)-1,max(0,np.searchsorted(self.times,t,side='right')-1))].copy()
        return np.array([np.interp(t,self.times,self.q[:,i]) for i in range(self.q.shape[1])])
    def to_dict(self,rig):
        return dict(schema='kkai.motion.v1',rig=rig.metadata(),interpolation=self.interpolation,times_s=self.times.tolist(),parameters=self.q.tolist(),frame_reports=self.reports,executable=False)


def generate(timeline,active=None,correct=True,lock_keys=True,continuity=.05,max_nfev=120):
    """Sample sparse keys and project violating frames onto requested tolerances.
    Previous sample regularizes local search; not a global trajectory optimizer.
    """
    rig=timeline.rig; ts=timeline.times(); qs=[]; reports=[]; allowed=list(rig.channels if active is None else active)
    if not 0<=continuity<=1: raise ValueError('continuity must be [0,1]')
    for t in ts:
        t=float(np.clip(t,0,timeline.duration)); q=timeline.sample(t); goals=timeline.goals_at(t); report=evaluate(rig,q,goals); corrected=False
        if correct and (not report['feasible'] or any(not row['met'] for row in report['goals'] if not row['hard'])):
            free=[n for n in allowed if not lock_keys or n not in timeline.key_channels(t)]; ref=q.copy() if not qs else (1-continuity)*q+continuity*qs[-1]
            # Use previous solution as warm start only on free channels; exact keys remain intact.
            start=q.copy()
            if qs:
                ids=[rig.index[n] for n in free]; start[ids]=np.clip(qs[-1][ids],rig.lower[ids],rig.upper[ids])
            sol=solve_pose(rig,goals,start,free,reference=ref,max_nfev=max_nfev,regularization=.01)
            # Do not replace a better original sample with a worse failed candidate.
            def merit(r): return sum(max(0,x['error']/x['tolerance']-1)**2 for x in r['goals'] if x['hard'])
            if (sol['feasible'] and (not report['feasible'] or sum(x['error']/x['tolerance'] for x in sol['goals'] if not x['hard'])<=sum(x['error']/x['tolerance'] for x in report['goals'] if not x['hard'])+1e-10)) or merit(sol)<merit(report): q=np.array(sol['q']); report={k:v for k,v in sol.items() if k!='q'}; corrected=True
        qs.append(q); reports.append(dict(time_s=t,corrected=corrected,**report))
    return Motion(ts,np.asarray(qs),reports,'hold' if timeline.interpolation=='hold' and not correct else 'linear')


def validate(timeline,motion,substeps=2):
    """Independent resampling including interval boundaries; no continuous swept-volume proof."""
    if not isinstance(substeps,int) or not 1<=substeps<=20: raise ValueError('substeps must be 1..20')
    times=merge_times(np.r_[motion.times,[a+(b-a)*j/substeps for a,b in zip(motion.times[:-1],motion.times[1:]) for j in range(1,substeps)], [t for a,b,_ in timeline.intervals for t in (a,b)], [t for _,keys in timeline.goal_tracks for t,_ in keys]])
    rows=[]
    for t in times:
        r=evaluate(timeline.rig,motion.sample(t),timeline.goals_at(t)); rows.append(dict(time_s=float(t),**r))
    bad=[r for r in rows if not r['feasible']]; dt=np.diff(motion.times); velocity=np.diff(motion.q,axis=0)/dt[:,None]; accel=np.diff(velocity,axis=0)/((dt[:-1]+dt[1:])[:,None]/2) if len(dt)>1 else np.zeros((1,motion.q.shape[1]))
    # Different channel units never combined into a single norm.
    metrics={}
    for unit in set(timeline.rig.units):
        ids=[i for i,u in enumerate(timeline.rig.units) if u==unit]; metrics[unit]=dict(max_abs_velocity=float(np.max(np.abs(velocity[:,ids]))),max_abs_acceleration=float(np.max(np.abs(accel[:,ids]))))
    return dict(feasible=not bad,checks=len(rows),failed_checks=len(bad),failures=bad,derivative_metrics=metrics,scope='sampled constraint validation; not continuous collision detection or force balance')


def refine(timeline,motion,active=None,passes=2,substeps=2,max_nfev=100):
    """Insert corrective samples at failed interior checks, without moving existing samples.
    Existing failed samples remain explicit failures; bounded refinement, not CCD.
    """
    if not isinstance(passes,int) or not 0<=passes<=5: raise ValueError('passes must be 0..5')
    for _ in range(passes):
        audit=validate(timeline,motion,substeps); new=[]
        if audit['feasible']: break
        for failure in audit['failures']:
            t=failure['time_s']
            if np.min(np.abs(motion.times-t))<1e-10: continue
            q=motion.sample(t); goals=timeline.goals_at(t); free=[n for n in (timeline.rig.channels if active is None else active) if n not in timeline.key_channels(t)]
            sol=solve_pose(timeline.rig,goals,q,free,max_nfev=max_nfev,regularization=.01)
            if sol['feasible']: new.append((t,np.array(sol['q']),dict(time_s=t,corrected=True,**{k:v for k,v in sol.items() if k!='q'})))
        if not new: break
        items=sorted(list(zip(motion.times,motion.q,motion.reports))+new,key=lambda x:x[0]); motion=Motion([x[0] for x in items],[x[1] for x in items],[x[2] for x in items],motion.interpolation)
    return motion,validate(timeline,motion,substeps)


def retime(timeline,motion,factor):
    """Uniform time scaling: geometry unchanged; sampled velocity/acceleration scale as 1/f and 1/f²."""
    if not np.isfinite(factor) or factor<=0: raise ValueError('positive finite time scale required')
    d=timeline.to_dict();d['duration_s']*=factor
    for keys in d['tracks'].values():
        for k in keys:k['time_s']*=factor
    for v in d['intervals']:v['start_s']*=factor;v['end_s']*=factor
    for track in d['goal_tracks']:
        for k in track['keys']:k['time_s']*=factor
    t=Timeline.from_dict(timeline.rig,d); m=Motion(motion.times*factor,motion.q.copy(),[dict(r,time_s=r['time_s']*factor) for r in motion.reports],motion.interpolation)
    return t,m,validate(t,m)


def smooth_candidate(timeline,motion,active=None,strength=.1,substeps=3):
    """Quadratic sample regularization preserving endpoints and authored keys.
    Accept only if independent sampled constraints still pass AND acceleration objective improves.
    This is not a coupled nonlinear trajectory optimum.
    """
    from scipy.sparse import diags,eye
    from scipy.sparse.linalg import spsolve
    if not np.isfinite(strength) or strength<=0 or strength>100: raise ValueError('strength must be in (0,100]')
    base=validate(timeline,motion,substeps); n=len(motion.times)
    if n<3 or motion.interpolation!='linear' or not base['feasible']: return motion,dict(accepted=False,reason='requires feasible linear motion with >=3 samples',validation=base)
    ts=motion.times;dt=np.diff(ts);d0,d1=dt[:-1],dt[1:];h=np.median(dt);c=2*h*h/(d0+d1);D=diags([c/d0,-c*(1/d0+1/d1),c/d1],[0,1,2],shape=(n-2,n),format='csr');A=(eye(n,format='csr')+strength*(D.T@D)).tocsr()
    q=motion.q.copy(); rig=timeline.rig; ids=[rig.index[x] for x in (rig.channels if active is None else active)]
    if len(set(ids))!=len(ids): raise ValueError('duplicate active channel')
    for i in ids:
        locked=np.array([j for j,t in enumerate(ts) if j in (0,n-1) or rig.channels[i] in timeline.key_channels(t)],int); free=np.setdiff1d(np.arange(n),locked)
        if len(free): q[free,i]=np.clip(spsolve(A[free][:,free],motion.q[free,i]-A[free][:,locked]@q[locked,i]),rig.lower[i],rig.upper[i])
    def energy(v):
        span=rig.upper-rig.lower
        return float(np.sum((D@v/span)**2))
    old,new=energy(motion.q),energy(q); reports=[dict(time_s=float(t),corrected=True,**evaluate(rig,v,timeline.goals_at(t))) for t,v in zip(ts,q)];m=Motion(ts.copy(),q,reports);a=validate(timeline,m,substeps)
    if a['feasible'] and new<old-1e-12: return m,dict(accepted=True,energy_before=old,energy_after=new,validation=a)
    return motion,dict(accepted=False,reason='constraint or smoothness check did not improve',energy_before=old,energy_candidate=new,validation=base)
