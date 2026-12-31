"""Generate diagnostic output, not product UI. Run from repository root."""
import argparse,json
from pathlib import Path
import sys
import numpy as np
import plotly.graph_objects as go
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import RESULTS, capture_path
from kkai.game_raw import RawCapture, DBC


def capsule_mesh(cap):
    # Surface of the swept sphere along the actual world centre line.
    d=cap.b-cap.a; length=np.linalg.norm(d); r=cap.radius
    z=d/length if length>1e-12 else np.array([0.,0.,1.])
    x=np.cross(z,np.eye(3)[np.argmin(abs(z))]); x/=np.linalg.norm(x); y=np.cross(z,x)
    th=np.linspace(0,2*np.pi,25)
    ph=np.linspace(-np.pi/2,0,10); ph2=np.linspace(0,np.pi/2,10)
    axial=np.r_[r*np.sin(ph),length+r*np.sin(ph2)]
    radial=np.r_[r*np.cos(ph),r*np.cos(ph2)]
    return cap.a+axial[:,None,None]*z+radial[:,None,None]*(np.cos(th)[None,:,None]*x+np.sin(th)[None,:,None]*y)


def main():
    p = argparse.ArgumentParser(description="复核骨架、碰撞体和控制器原始采集")
    p.add_argument("--input", type=Path, default=capture_path("raw"))
    p.add_argument("--snapshot", default="initial")
    p.add_argument("--output", type=Path, default=RESULTS / "骨架与碰撞体")
    args = p.parse_args()
    r=RawCapture(args.input,args.snapshot); out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    report=r.summary(); rows=[]; caps=[]
    for k,c in r.colliders.items():
        p=r.collider_poses[k]
        row=dict(id=k,owner=c['owner_transform_path'],bone_id=c['bone_id'],type=c['component_type'],enabled=p['enabled'],active=p['active'],bound=p['bound_raw'],registrations=len(c['collision_filters']['registrations']),raw={n:p[n] for n in ('center_local_raw','direction_raw','radius_raw','height_raw','lossy_scale','world_matrix')},geometry=None,preview=False)
        if c['component_type']==DBC:
            cap=r.dynamic_capsule(k); row['geometry']=dict(a=cap.a.tolist(),b=cap.b.tolist(),radius=cap.radius,unit='Unity world unit')
            if c['bone_id'] and p['enabled'] and p['active'] and p['bound_raw']['value']==0 and cap.radius>0 and row['registrations']>0:
                row['preview']=True; caps.append((c['object_path'].split('/')[-1],cap))
        rows.append(row)
    facts=[]
    for side in ('left','right'):
        for a,b in [('elbow','shoulder'),('wrist','elbow'),('knee','hip'),('ankle','knee')]: facts.append(r.relative(f'{side}_{a}',f'{side}_{b}'))
        facts.append(r.geometric_flexion(f'{side}_shoulder',f'{side}_elbow',f'{side}_wrist'))
    report['preview_colliders']=len(caps); report['excluded_colliders']=len(rows)-len(caps)
    report['preview_filter']='bound bone, enabled, active, outside, positive radius, registered DynamicBone only; not body self collision set'
    for name,obj in [('summary',report),('collider_geometry',rows),('raw_facts',facts)]: (out/f'{name}.json').write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    fig=go.Figure(); mf=plt.figure(figsize=(12,7)); axes=[mf.add_subplot(121,projection='3d'),mf.add_subplot(122,projection='3d')]
    edges=[('pelvis','chest'),('chest','head')]
    for side in ('left','right'):
        edges += [(a if a in ('pelvis','chest') else f'{side}_{a}',f'{side}_{b}') for a,b in [('chest','shoulder'),('shoulder','elbow'),('elbow','wrist'),('pelvis','hip'),('hip','knee'),('knee','ankle'),('ankle','foot')]]
    positions=np.array([r.position(n) for n in r.landmarks]); lo=positions.min(0)-.2; hi=positions.max(0)+.2
    for i,(a,b) in enumerate(edges):
        xyz=np.array([r.position(a),r.position(b)])
        fig.add_trace(go.Scatter3d(x=xyz[:,0],y=xyz[:,1],z=xyz[:,2],mode='lines+markers',line=dict(color='#20304a',width=5),marker=dict(size=3),name='Tentative landmark skeleton',showlegend=i==0,hovertext=[a,b]))
        for ax in axes: ax.plot(*xyz[:,[0,2,1]].T,color='#20304a',marker='o',markersize=2,lw=1.8)
    for name,cap in caps:
        xyz=capsule_mesh(cap)
        lo=np.minimum(lo,xyz.reshape(-1,3).min(0)); hi=np.maximum(hi,xyz.reshape(-1,3).max(0))
        fig.add_trace(go.Surface(x=xyz[:,:,0],y=xyz[:,:,1],z=xyz[:,:,2],opacity=.28,colorscale=[[0,'#238b91'],[1,'#238b91']],showscale=False,name=name,hovertemplate=name+'<extra></extra>'))
        axes[1].plot_surface(*xyz[:,:,[0,2,1]].transpose(2,0,1),color='#238b91',alpha=.24,linewidth=0)
    for ax,title in zip(axes,['Tentative landmark skeleton','Registered DynamicBone proxy geometry']):
        # Plot raw X, Z, Y for display only; labels retain original axes.
        ax.set(xlim=(lo[0],hi[0]),ylim=(lo[2],hi[2]),zlim=(lo[1],hi[1]),xlabel='raw X / U',ylabel='raw Z / U',zlabel='raw Y / U',title=title)
        ax.set_box_aspect((hi-lo)[[0,2,1]]); ax.set_yticks(np.linspace(lo[2],hi[2],3).round(2)); ax.view_init(elev=10,azim=-75)
    mf.suptitle(f'Koikatu frame {r.frame["frame_index"]} | raw Unity units, not calibrated metres'); mf.tight_layout(); mf.savefig(out/'raw_capture_3d.png',dpi=180); plt.close(mf)
    fig.update_layout(title='Koikatu raw frame | diagnostic only | Unity units',scene=dict(aspectmode='data',xaxis_title='raw X / U',yaxis_title='raw Y / U',zaxis_title='raw Z / U',camera=dict(up=dict(x=0,y=1,z=0),eye=dict(x=1,y=.35,z=2.5))))
    fig.write_html(str(out/'raw_capture.html'),include_plotlyjs=True)
    print(f'Frame {report["frame_index"]}: {len(r.bones)} transforms, {len(r.controllers)} controllers, {len(rows)} colliders; {len(caps)} plotted.')
    print(f'Raw inspection: PASS. Outputs: {out.resolve()}')

if __name__=='__main__': main()
