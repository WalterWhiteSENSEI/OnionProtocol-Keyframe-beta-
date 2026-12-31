"""Audit the submitted capture and compare two interpolation models offline."""
import argparse,hashlib,json
from pathlib import Path
import sys
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import RESULTS, capture_path
from kkai.game_master import MasterCapture
from kkai.motion_model import GameRig
from kkai.motion_timeline import Timeline,Motion,merge_times
from kkai.motion_solver import evaluate
from kkai.timeline_native import NativeGuideMotion,guide_rotation

def run(root,out):
    root,out=Path(root),Path(out);out.mkdir(parents=True,exist_ok=True)
    def load(p):return json.loads((root/p).read_text(encoding='utf-8-sig'))
    manifest=load('manifest.json')
    for f in manifest['files']:
        p=root/f['path'];b=p.read_bytes()
        if len(b)!=f['bytes'] or hashlib.sha256(b).hexdigest()!=f['sha256']:raise ValueError('hash mismatch '+f['path'])
    c=MasterCapture(root/'capture'); n=c.verify_hashes();r=GameRig(c,'motion_baseline');d=load('generated/game_motion.json')
    meta=r.metadata()
    for k in ('session','snapshot','snapshot_sha256','channels','initial_vector','controls','lower','upper'):
        if d['rig'][k]!=meta[k]:raise ValueError('candidate baseline mismatch '+k)
    if d['interpolation']!='linear' or d['executable'] is not False:raise ValueError('unexpected candidate')
    t=Timeline.from_dict(r,d['timeline']);m=Motion(d['times_s'],d['parameters'],d['frame_reports']);native=NativeGuideMotion(r,m.times,m.q)
    ts=merge_times(np.r_[np.linspace(0,t.duration,101),m.times]);rows=[]
    for x in ts:
        a=m.sample(x);b=native.sample(x);p=r.pose(a);q=r.pose(b);goals=t.goals_at(x)
        ea=evaluate(r,a,goals);eb=evaluate(r,b,goals)
        diff=(guide_rotation(a.reshape(-1,3)).inv()*guide_rotation(b.reshape(-1,3))).magnitude()
        rows.append(dict(time_s=float(x),linear_wrist=p.positions['right_wrist'].tolist(),native_wrist=q.positions['right_wrist'].tolist(),linear_error=ea['goals'][0]['error'],native_error=eb['goals'][0]['error'],wrist_difference=float(np.linalg.norm(p.positions['right_wrist']-q.positions['right_wrist'])),max_rotation_difference_deg=float(np.rad2deg(diff.max())),native_feasible=eb['feasible']))
    witness=load('execution/timeline_delegate_witness.json')['results'];errors=[]; linear_checks={}
    rot_rows=[row for row in witness if row['model']=='guideObjectRot']
    # Reconstruct recorded endpoints from two or more linear-XYZ witnesses; don't assume zeros.
    from scipy.spatial.transform import Slerp
    f=np.array([row['factor'] for row in rot_rows]); xyz=np.array([row['raw_linear_xyz'] for row in rot_rows]); start,delta=np.linalg.lstsq(np.c_[np.ones(len(f)),f],xyz,rcond=None)[0]
    expected_slerp=Slerp([0,1],guide_rotation([start,start+delta]))
    for row in rot_rows:
        expected=expected_slerp(row['factor']); observed=guide_rotation(row['observed_raw_xyz']);errors.append(float(np.rad2deg((expected.inv()*observed).magnitude())))
    for model in ('guideObjectPos','guideObjectScale'):
        linear_checks[model]=max(float(np.linalg.norm(np.asarray(row['raw_linear_xyz'])-row['observed_raw_xyz'])) for row in witness if row['model']==model)
    report=dict(hashes=len(manifest['files']),capture_hashes=n,session=c.session,controls=len(r.controls),changed_tracks=len(native.changed),key_count=len(m.times),samples=len(rows),max_linear_wrist_error_u=max(x['linear_error'] for x in rows),max_native_wrist_error_u=max(x['native_error'] for x in rows),max_wrist_difference_u=max(x['wrist_difference'] for x in rows),max_rotation_difference_deg=max(x['max_rotation_difference_deg'] for x in rows),native_failed_samples=sum(not x['native_feasible'] for x in rows),detached_rotation_witness_max_error_deg=max(errors),detached_linear_witness_max_errors=linear_checks,live_feedback_frames=0,executable=False,rows=rows)
    for name,v in [('report.json',report),('native_candidate.json',native.plan())]:(out/name).write_text(json.dumps(v,indent=2),encoding='utf-8')
    plot(r,m,native,rows,out)
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2));return report

def plot(r,m,native,rows,out):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import plotly.graph_objects as go
    a=np.array([x['linear_wrist'] for x in rows]);b=np.array([x['native_wrist'] for x in rows]);ts=[x['time_s'] for x in rows]
    fig=plt.figure(figsize=(10,7));ax=fig.add_subplot(111,projection='3d');ax.plot(*a.T,label='Euler linear');ax.plot(*b.T,'--',label='Timeline SLERP model');
    for time in [m.times[0],m.times[len(m.times)//2],m.times[-1]]:
        p=r.pose(native.sample(time)).positions
        for x,y in r.edges:ax.plot(*np.array([p[x],p[y]]).T,color='gray',alpha=.4)
    ax.set(xlabel='X (U)',ylabel='Y (U)',zlabel='Z (U)',title='Offline interpolation comparison (not live playback)');ax.set_box_aspect(np.ptp(np.array(list(p.values())),axis=0));ax.legend();fig.tight_layout();fig.savefig(out/'native_3d.png',dpi=150);plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,4));ax.plot(ts,[x['linear_error'] for x in rows],label='Euler linear');ax.plot(ts,[x['native_error'] for x in rows],label='Timeline SLERP model');ax.axhline(.002,ls=':',color='gray',label='Tolerance');ax.set(xlabel='Time (s)',ylabel='Wrist error (U)');ax.legend();fig.tight_layout();fig.savefig(out/'native_error.png',dpi=150);plt.close(fig)
    def skeleton(t):
        p=r.pose(native.sample(t)).positions;xyz=[]
        for x,y in r.edges:xyz.extend([p[x],p[y],[None]*3])
        return go.Scatter3d(x=[x[0] for x in xyz],y=[x[1] for x in xyz],z=[x[2] for x in xyz],mode='lines+markers',name='SLERP skeleton')
    fig=go.Figure(data=[skeleton(ts[0]),go.Scatter3d(x=a[:,0],y=a[:,1],z=a[:,2],mode='lines',name='Euler path'),go.Scatter3d(x=b[:,0],y=b[:,1],z=b[:,2],mode='lines',name='SLERP path')],frames=[go.Frame(data=[skeleton(t)],traces=[0],name=str(i)) for i,t in enumerate(ts)])
    fig.update_layout(title='Offline native interpolation model',scene=dict(aspectmode='data'),updatemenus=[dict(type='buttons',buttons=[dict(label='Play',method='animate',args=[None,dict(frame=dict(duration=35,redraw=True),fromcurrent=True)]),dict(label='Pause',method='animate',args=[[None],dict(mode='immediate',frame=dict(duration=0,redraw=False))])])],sliders=[dict(steps=[dict(label=f'{t:.3f}',method='animate',args=[[str(i)],dict(mode='immediate',frame=dict(duration=0,redraw=True))]) for i,t in enumerate(ts)])]);fig.write_html(out/'native.html',include_plotlyjs=True)

if __name__=='__main__':
    p = argparse.ArgumentParser(description="复核运动桥接批次和原生时间轴插值")
    p.add_argument("--root", type=Path, default=capture_path("motion"))
    p.add_argument("--out", type=Path, default=RESULTS / "原生时间轴")
    a = p.parse_args()
    run(a.root, a.out)
