"""Research diagnostic: generate real 3D sequences, never writes to the game or calls a model."""
import argparse,json,time
from pathlib import Path
import sys
import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import RESULTS, capture_path
from kkai.motion_model import ResearchRig,GameRig
from kkai.motion_solver import Goal,solve_pose
from kkai.motion_timeline import Timeline,generate,validate,refine
from kkai.motion_tools import MotionSession,tool_manifest,clean
from kkai.game_master import MasterCapture
from kkai.collision import gap


def write(path,obj): path.write_text(json.dumps(clean(obj),ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')


def pose_case():
    rig=ResearchRig(); goal_q=rig.initial.copy(); active=[]
    for side,angles in [('right',[15,45,10,75,15,0,10]),('left',[-20,30,-10,55,-10,10,0])]:
        names=[side+'_'+n for n in ('shoulder.z','shoulder.x','shoulder.y','elbow.x','wrist.z','wrist.x','wrist.y')]; active+=names
        goal_q[[rig.index[n] for n in names]]=np.deg2rad(angles)
    target=rig.pose(goal_q); goals=[]
    for s in ('right','left'):
        n=s+'_wrist';goals.extend([Goal('position',n,target=target.positions[n].tolist(),tolerance=.001),Goal('orientation',n,target=Rotation.from_matrix(target.rotations[n]).as_quat().tolist(),tolerance=.005)])
    sol=solve_pose(rig,goals,active=active); return rig,sol,goals


def collision_case():
    r=ResearchRig(); names=['right_shoulder.z','right_shoulder.x','right_shoulder.y','right_elbow.x']; t=Timeline(r,1,12,'linear')
    t.set_keyframe(0,dict(zip(names,np.deg2rad([-76.3403,-53.5534,-30.0111,9.866])))); t.set_keyframe(1,dict(zip(names,np.deg2rad([-74.8083,-40.6338,47.6448,85.1338]))))
    t.add_interval(0,1,Goal('clearance','right_hand','torso',.015,.001,id='hand_torso_clearance'))
    before=generate(t,names,correct=False); after=generate(t,names); after,audit=refine(t,after,names,5,substeps=3)
    def gaps(m):
        vals=[]
        for x in np.linspace(0,1,301):
            p=r.pose(m.sample(x)); vals.append(gap(p.proxies['right_hand'],p.proxies['torso']))
        return vals
    gb,ga=gaps(before),gaps(after)
    return r,t,before,after,dict(before=validate(t,before,3),after=audit,minimum_gap_before_m=min(gb),minimum_gap_after_m=min(ga),dense_checks=301,endpoint_gaps_m=[gb[0],gb[-1]],dense_pass=bool(min(ga)>=.014-1e-10)),(np.linspace(0,1,301),gb,ga)


def feet_case():
    r=ResearchRig(); q=r.initial.copy()
    for s in ('left','right'):
        for n,v in [('hip.x',.2),('knee.x',-.4),('ankle.x',.2)]: q[r.index[s+'_'+n]]=v
    q[2]-=r.pose(q).positions['left_foot'][2]; r.initial=q; p=r.pose(q); t=Timeline(r,1,10,'smoothstep')
    for time,value in [(0,0),(.5,.04),(1,0)]: t.set_keyframe(time,{'root.tx':value})
    names=[n for n in r.channels if any(n.startswith(s+'_'+k) for s in ('left','right') for k in ('hip','knee','ankle'))]; feet=[s+'_'+k for s in ('left','right') for k in ('foot','heel')]
    for n in feet: t.add_interval(0,1,Goal('position',n,target=p.positions[n].tolist(),tolerance=.001,id=n+'_lock'))
    t.add_interval(0,1,Goal('support',target=feet,tolerance=.001,id='static_support'))
    before=generate(t,names,correct=False); after=generate(t,names); after,audit=refine(t,after,names,2)
    ts=np.linspace(0,1,101)
    def errors(m):
        out=[]
        for x in ts:
            P=r.pose(m.sample(x));out.append(max(np.linalg.norm(P.positions[n]-p.positions[n]) for n in feet))
        return out
    eb,ea=errors(before),errors(after)
    return r,t,before,after,dict(before=validate(t,before),after=audit,max_foot_error_before_m=max(eb),max_foot_error_after_m=max(ea),dense_checks=len(ts)),(ts,eb,ea)


def game_case(root,frame):
    g=GameRig(MasterCapture(root),frame); s=MotionSession(g)
    def call(name,**args):
        result=s.dispatch(name,args)
        if not result['ok']: raise RuntimeError(result)
        return result['result']
    shoulder,elbow,wrist=[g.control_for_landmark(n) for n in ('right_shoulder','right_elbow','right_wrist')]; active=[n for n in g.channels if n.rsplit('.',1)[0] in (shoulder,elbow)]; q=g.initial.copy(); q[g.index[shoulder+'.z']]+=20; q[g.index[elbow+'.z']]+=15
    p0=g.pose(g.initial); p1=g.pose(q); call('describe'); call('create_timeline',duration_s=1.,fps=10)
    goal=dict(kind='position',subject='right_wrist',target=p0.positions['right_wrist'].tolist(),tolerance=.002,id='wrist_path')
    call('add_goal_track',goal=goal,keys=[dict(time_s=t,value=p.positions['right_wrist'].tolist()) for t,p in [(0,p0),(.5,p1),(1,p0)]])
    # Scripted tool caller, not LLM inference. Explicit key and space goal coexist.
    call('set_keyframe',time_s=0.,values={wrist+'.z':float(g.initial[g.index[wrist+'.z']])})
    call('set_keyframe',time_s=.5,values={wrist+'.z':float(g.initial[g.index[wrist+'.z']]+15)})
    call('set_keyframe',time_s=1.,values={wrist+'.z':float(g.initial[g.index[wrist+'.z']])})
    call('generate_motion',active=active,refine_passes=2); a=call('validate_motion',substeps=3); call('query_spatial_relation',subject='right_wrist',reference='chest',time_s=.5); out=call('export_motion',allow_failed=True)
    ts=np.linspace(0,1,101); err=[]
    for t in ts:
        p=g.pose(s.motion.sample(t)); target=s.timeline.goals_at(t)[0].target;err.append(float(np.linalg.norm(p.positions['right_wrist']-target)))
    return g,s.timeline,s.motion,dict(validation=a,max_wrist_path_error_u=max(err),dense_checks=len(ts),verified_fk_controls=len(g.controls),proxy_count=len(g.proxy_specs),live_execution=False,llm_called=False),out,s.log,(ts,err)


def skeleton_xyz(r,p):
    xyz=[]
    for a,b in r.edges: xyz.extend([p.positions[a],p.positions[b],[np.nan]*3])
    return np.asarray(xyz).T


def capsule_mesh(c):
    """Display capsule surface including rounded ends; no geometric approximation used for tests."""
    a,b=np.asarray(c.a),np.asarray(c.b); d=b-a; L=np.linalg.norm(d); w=d/L if L>1e-12 else np.array([0,0,1.]); ref=np.eye(3)[np.argmin(np.abs(w))]; u=np.cross(w,ref);u/=np.linalg.norm(u);v=np.cross(w,u)
    theta=np.linspace(0,2*np.pi,22); phi=np.linspace(-np.pi/2,0,9); psi=np.linspace(0,np.pi/2,9); z=np.r_[c.radius*np.sin(phi),L+c.radius*np.sin(psi)]; rad=c.radius*np.r_[np.cos(phi),np.cos(psi)]
    xyz=a[None,None,:]+z[:,None,None]*w+rad[:,None,None]*(np.cos(theta)[None,:,None]*u+np.sin(theta)[None,:,None]*v)
    return xyz.transpose(2,0,1)


def plot_motion(out,name,r,m,before=None,proxy_names=()):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import plotly.graph_objects as go
    ts=np.linspace(m.times[0],m.times[-1],41); states=[r.pose(m.sample(t)) for t in ts]; other=[r.pose(before.sample(t)) for t in ts] if before is not None else None
    allp=np.vstack([np.array(list(p.positions.values())) for p in states+(other or [])]); lo=allp.min(axis=0);hi=allp.max(axis=0);mid=(lo+hi)/2; half=max(hi-lo)*.56+.02
    def traces(p,old=None):
        x,y,z=skeleton_xyz(r,p);tr=[go.Scatter3d(x=x,y=y,z=z,mode='lines',line=dict(width=5,color='#167d88'),name='corrected / generated')]
        if old is not None:
            x,y,z=skeleton_xyz(r,old);tr.append(go.Scatter3d(x=x,y=y,z=z,mode='lines',line=dict(width=3,color='#999999'),name='uncorrected'))
        for k in proxy_names:
            x,y,z=capsule_mesh(p.proxies[k]);tr.append(go.Surface(x=x,y=y,z=z,opacity=.35,showscale=False,colorscale=[[0,'#d97706'],[1,'#d97706']],name=k))
        return tr
    frames=[go.Frame(data=traces(p,None if other is None else other[i]),name=str(i)) for i,p in enumerate(states)]
    f=go.Figure(data=frames[0].data,frames=frames)
    f.update_layout(title=name+' | offline 3D motion',scene=dict(aspectmode='cube',xaxis=dict(title='X ('+r.unit+')',range=[mid[0]-half,mid[0]+half]),yaxis=dict(title='Y ('+r.unit+')',range=[mid[1]-half,mid[1]+half]),zaxis=dict(title='Z ('+r.unit+')',range=[mid[2]-half,mid[2]+half])),updatemenus=[dict(type='buttons',buttons=[dict(label='Play',method='animate',args=[None,dict(frame=dict(duration=25,redraw=True),fromcurrent=True,transition=dict(duration=0))]),dict(label='Pause',method='animate',args=[[None],dict(mode='immediate',frame=dict(duration=0,redraw=False),transition=dict(duration=0))])])],sliders=[dict(currentvalue=dict(prefix='t (s): '),steps=[dict(label=f'{t:.3f}',method='animate',args=[[str(i)],dict(mode='immediate',frame=dict(duration=0,redraw=True),transition=dict(duration=0))]) for i,t in enumerate(ts)])])
    f.write_html(out/(name+'.html'),include_plotlyjs=True,auto_play=False)
    fig=plt.figure(figsize=(13,7)); indices=[0,10,20,30,40]
    for j,i in enumerate(indices):
        ax=fig.add_subplot(1,5,j+1,projection='3d'); p=states[i]
        if other is not None: ax.plot(*skeleton_xyz(r,other[i]),color='#9ca3af',lw=1.4,alpha=.7)
        ax.plot(*skeleton_xyz(r,p),color='#167d88',lw=2.1)
        for k in proxy_names: ax.plot_surface(*capsule_mesh(p.proxies[k]),color='#d97706',alpha=.20,linewidth=0)
        ax.set(xlim=(mid[0]-half,mid[0]+half),ylim=(mid[1]-half,mid[1]+half),zlim=(mid[2]-half,mid[2]+half),title=f'{ts[i]:.2f} s');ax.set_box_aspect((1,1,1));ax.view_init(18,-65);ax.set_xlabel('X');ax.set_ylabel('Y');ax.set_zlabel('Z')
    fig.suptitle(name+' | teal generated, gray baseline | '+r.unit);fig.tight_layout();fig.savefig(out/(name+'_3d.png'),dpi=160);plt.close(fig)


def metric_plot(out,c,f,g=None):
    import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
    fig,ax=plt.subplots(1,3 if g else 2,figsize=(13 if g else 9,4))
    for a,vals,title,y in [(ax[0],c,'Hand - torso clearance','gap (m)'),(ax[1],f,'Foot lock','max error (m)')]:
        a.plot(vals[0],vals[1],label='uncorrected');a.plot(vals[0],vals[2],label='corrected');a.set(xlabel='time (s)',ylabel=y,title=title);a.grid(alpha=.2);a.legend()
    ax[0].axhline(.014,ls='--',color='gray',label='acceptance floor');ax[0].axhline(0,color='black',lw=.8);ax[1].axhline(.001,ls='--',color='gray');
    if g: ax[2].plot(*g);ax[2].axhline(.002,ls='--',color='gray');ax[2].set(xlabel='time (s)',ylabel='error (U)',title='Game wrist path (offline)');ax[2].grid(alpha=.2)
    fig.tight_layout();fig.savefig(out/'motion_metrics.png',dpi=170);plt.close(fig)


def main():
    p = argparse.ArgumentParser(description="演示姿态约束和离线运动求解")
    p.add_argument("--capture", type=Path, default=capture_path("master"))
    p.add_argument("--output", type=Path, default=RESULTS / "运动求解")
    p.add_argument("--game-frame", default="p0_fk_positive_chain_before")
    p.add_argument("--no-game", action="store_true")
    p.add_argument("--no-plots", action="store_true")
    args = p.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    st = time.perf_counter()
    rig,sol,goals=pose_case(); print('MULTI_TARGET',sol['feasible'],[(x['kind'],x['error']) for x in sol['goals']],flush=True);write(out/'multi_target.json',dict(rig=rig.metadata(),solution=sol));
    r,t,b,a,c,cv=collision_case(); print('COLLISION',c['before']['failed_checks'],'->',c['after']['failed_checks'],'gap',c['minimum_gap_before_m'],c['minimum_gap_after_m'],flush=True);write(out/'collision_motion.json',dict(motion=a.to_dict(r),timeline=t.to_dict(),validation=c));
    if not args.no_plots: plot_motion(out,'collision',r,a,b,('torso','right_hand'))
    r,t,b,a,f,fv=feet_case(); print('FOOT_LOCK',f['before']['failed_checks'],'->',f['after']['failed_checks'],'error',f['max_foot_error_before_m'],f['max_foot_error_after_m'],flush=True);write(out/'foot_lock_motion.json',dict(motion=a.to_dict(r),timeline=t.to_dict(),validation=f));
    if not args.no_plots: plot_motion(out,'foot_lock',r,a,b)
    report=dict(multi_target=sol,collision=c,foot_lock=f,game=None,llm_called=False,live_execution=False);gv=None
    if not args.no_game:
        g,t,a,stats,export,log,gv=game_case(args.capture,args.game_frame);report['game']=stats; print('GAME_OFFLINE',stats['validation']['failed_checks'],'max wrist error',stats['max_wrist_path_error_u'],flush=True);write(out/'game_motion.json',export);write(out/'tool_trace.json',log)
        if not args.no_plots: plot_motion(out,'game_motion',g,a)
    if not args.no_plots: metric_plot(out,cv,fv,gv)
    write(out/'tool_manifest.json',tool_manifest());report['wall_seconds']=time.perf_counter()-st; passed=sol['feasible'] and c['after']['feasible'] and c['dense_pass'] and not c['before']['feasible'] and f['after']['feasible'] and f['max_foot_error_after_m']<=.001 and (args.no_game or report['game']['validation']['feasible'] and report['game']['max_wrist_path_error_u']<=.002)
    report['passed']=bool(passed);write(out/'report.json',report);print('MOTION V0.2:', 'PASS' if passed else 'FAIL',flush=True);print('Output:',out.resolve());return 0 if passed else 1

if __name__=='__main__': raise SystemExit(main())
