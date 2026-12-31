"""Multi-target constrained pose solving, deterministic local optimization and independent acceptance.
No global-optimality, contact dynamics or live-actuation claim.
"""
from dataclasses import dataclass, field
import numpy as np
from scipy.optimize import least_squares, minimize
from scipy.spatial.transform import Rotation
from .collision import gap
from .constraints import support_margin


@dataclass
class Goal:
    kind: str
    subject: str = ''
    reference: str = 'world'
    target: object = 0.
    tolerance: float = .001
    hard: bool = True
    weight: float = 1.
    id: str = ''

    def __post_init__(self):
        if not np.isfinite(self.tolerance) or self.tolerance<=0 or not np.isfinite(self.weight) or self.weight<=0: raise ValueError('positive finite tolerance/weight required')
        if self.kind not in ('position','orientation','distance','gap','clearance','height','support','parameter','direction'): raise ValueError('unknown goal kind')
        if self.kind=='support':
            # Explicit list of supporting landmark points; no inferred support contacts.
            if not isinstance(self.target,(list,tuple)) or len(self.target)<3: raise ValueError('support needs at least 3 explicit landmarks')
        elif not np.isfinite(np.asarray(self.target,float)).all(): raise ValueError('nonfinite goal')
        if self.kind in ('position','direction') and np.shape(self.target)!=(3,): raise ValueError('expected 3-vector')
        if self.kind=='direction' and np.linalg.norm(self.target)<1e-12: raise ValueError('direction must be nonzero')
        if self.kind=='orientation' and (np.shape(self.target)!=(4,) or abs(np.linalg.norm(self.target)-1)>1e-5): raise ValueError('expected unit xyzw quaternion')
        if self.kind in ('distance','gap','clearance','height','parameter') and np.ndim(self.target)!=0: raise ValueError('expected scalar')
        if not isinstance(self.hard,bool): raise ValueError('hard must be boolean')

    def residual(self,rig,q,p):
        k,s,r=self.kind,self.subject,self.reference
        if k=='parameter': return np.atleast_1d(q[rig.index[s]]-float(self.target))
        if k=='support':
            if p.com is None: raise ValueError('mass model not calibrated')
            pts=np.array([p.positions[n][:2] for n in self.target]); margin=support_margin(pts,p.com[:2]); return np.array([min(0.,margin)])
        if k in ('gap','clearance'):
            d=gap(p.proxies[s],p.proxies[r])-float(self.target)
            return np.array([min(0.,d) if k=='clearance' else d])
        if k=='height': return np.array([p.positions[s][2]-float(self.target)])
        if k=='distance': return np.array([np.linalg.norm(p.positions[s]-p.positions[r])-float(self.target)])
        R=np.eye(3) if r=='world' else p.rotations[r]
        if k=='position': return R.T@(p.positions[s]-(0 if r=='world' else p.positions[r]))-np.asarray(self.target)
        A=R.T@p.rotations[s]
        if k=='orientation': return (Rotation.from_quat(self.target).inv()*Rotation.from_matrix(A)).as_rotvec()
        # Direction is bone-local +Z, not an anatomical palm normal.
        v=A[:,2]; w=np.asarray(self.target)/np.linalg.norm(self.target)
        return np.array([np.arctan2(np.linalg.norm(np.cross(v,w)),np.dot(v,w))])


def evaluate(rig,q,goals):
    q=np.asarray(q,float)
    if q.shape!=rig.initial.shape or not np.isfinite(q).all(): raise ValueError('invalid parameter vector')
    p=rig.pose(q); rows=[]
    for i,g in enumerate(goals):
        err=float(np.linalg.norm(g.residual(rig,q,p)))
        rows.append(dict(id=g.id or f'{g.kind}:{g.subject}:{i}',kind=g.kind,hard=g.hard,error=err,tolerance=g.tolerance,met=bool(err<=g.tolerance+1e-10),unit='rad' if g.kind in ('orientation','direction') else rig.units[rig.index[g.subject]] if g.kind=='parameter' else rig.unit))
    bounds=float(max(0.,np.max(rig.lower-q),np.max(q-rig.upper)))
    return dict(feasible=bool(bounds<=1e-10 and all(x['met'] for x in rows if x['hard'])),bounds_violation=bounds,goals=rows)


def solve_pose(rig,goals,initial=None,active=None,reference=None,max_nfev=160,regularization=1e-3):
    """Hard means acceptance constraint; bounded LS warm start then constrained SLSQP refinement.
    Active names specify free coordinates; other channels remain fixed. Soft goals cannot waive hard checks.
    """
    q0=np.array(rig.initial if initial is None else initial,float); ref=np.array(q0 if reference is None else reference,float)
    if q0.shape!=rig.initial.shape or ref.shape!=q0.shape or not np.isfinite(np.r_[q0,ref]).all() or np.any(q0<rig.lower) or np.any(q0>rig.upper): raise ValueError('initial outside bounds or invalid shape')
    ids=np.arange(len(q0)) if active is None else np.array([rig.index[n] for n in active],int)
    if len(set(ids))!=len(ids): raise ValueError('duplicate active channel')
    span=rig.upper[ids]-rig.lower[ids]
    def full(x):
        q=q0.copy(); q[ids]=x; return q
    def raw(x):
        q=full(x); p=rig.pose(q); return [g.residual(rig,q,p)/g.tolerance for g in goals]
    def residual(x):
        v=raw(x); return np.r_[np.concatenate([a*np.sqrt(g.weight) for a,g in zip(v,goals)]) if goals else [], np.sqrt(regularization)*(x-ref[ids])/span]
    if not len(ids): return dict(q=q0.tolist(),**evaluate(rig,q0,goals),optimizer_success=None,nfev=0,method='fixed',reason='no free channels')
    if not goals: return dict(q=q0.tolist(),**evaluate(rig,q0,goals),optimizer_success=None,nfev=0,method='unchanged',reason='no goals')
    ls=least_squares(residual,q0[ids],bounds=(rig.lower[ids],rig.upper[ids]),max_nfev=max_nfev,ftol=1e-9,xtol=1e-9,gtol=1e-9)
    q=full(ls.x); report=evaluate(rig,q,goals); method='bounded_least_squares'; nfev=ls.nfev; success=bool(ls.success)
    # Explicit constrained refinement if LS trade-offs fail hard tolerance. No guarantee of feasibility.
    if not report['feasible'] and any(g.hard for g in goals):
        # Reserve a small interior margin for numerical boundary error.
        def hard(x): return np.array([(1.-1e-5)**2-np.dot(v,v) for v,g in zip(raw(x),goals) if g.hard])
        def cost(x):
            vals=raw(x); return sum(g.weight*np.dot(v,v) for v,g in zip(vals,goals) if not g.hard)+regularization*np.sum(((x-ref[ids])/span)**2)
        opt=minimize(cost,ls.x,method='SLSQP',bounds=list(zip(rig.lower[ids],rig.upper[ids])),constraints=[{'type':'ineq','fun':hard}],options={'maxiter':min(max_nfev,80),'ftol':1e-10})
        nfev+=opt.nfev
        if np.isfinite(opt.x).all():
            candidate=full(np.clip(opt.x,rig.lower[ids],rig.upper[ids])); r=evaluate(rig,candidate,goals)
            def violation(r): return sum(max(0.,x['error']/x['tolerance']-1)**2 for x in r['goals'] if x['hard'])
            if r['feasible'] or violation(r)<violation(report): q,report,method,success=candidate,r,'SLSQP_refinement',bool(opt.success)
    # If the soft-objective refinement misses the strict acceptance test, try
    # a hard-only projection. Preserve any feasible initial state as fallback.
    if not report['feasible'] and any(g.hard for g in goals):
        initial_report=evaluate(rig,q0,goals)
        if initial_report['feasible']:
            q,report,method,success=q0,initial_report,'feasible_initial_fallback',None
        else:
            def hard_residual(x):
                return np.concatenate([v for v,g in zip(raw(x),goals) if g.hard])
            projection=least_squares(hard_residual,q[ids],bounds=(rig.lower[ids],rig.upper[ids]),max_nfev=max_nfev,ftol=1e-9,xtol=1e-9,gtol=1e-9)
            nfev+=projection.nfev
            candidate=full(projection.x); r=evaluate(rig,candidate,goals)
            if r['feasible'] or violation(r)<violation(report):
                q,report,method,success=candidate,r,'hard_only_projection',bool(projection.success)
    return dict(q=q.tolist(),**report,optimizer_success=success,nfev=int(nfev),method=method,reason='accepted' if report['feasible'] else 'hard tolerance unmet; local search, not proof of impossibility')
