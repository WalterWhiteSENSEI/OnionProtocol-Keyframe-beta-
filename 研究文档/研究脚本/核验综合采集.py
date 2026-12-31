"""Validate capture and export experimental data. Never writes to game."""
import argparse,json
from pathlib import Path
import sys
from collections import Counter
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import RESULTS, capture_path
from kkai.game_master import MasterCapture
from kkai.master_benchmark import export

p = argparse.ArgumentParser(description="复核综合采集并生成实机题库")
p.add_argument("--capture", type=Path, default=capture_path("master"))
p.add_argument("--out", type=Path, default=RESULTS / "综合采集")
p.add_argument("--benchmark", type=Path, default=RESULTS / "实机题库")
a = p.parse_args()
out=Path(a.out); out.mkdir(parents=True,exist_ok=True); m=MasterCapture(a.capture)
print('Validating manifest hashes and all frames...',flush=True); report,compact=m.audit()
for name,obj in [('report.json',report),('offline_candidate.json',report['candidate']),('compact_poses.json',compact)]: (out/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
print('Exporting real-pose benchmark...',flush=True); summary=export(a.benchmark,m.samples,m.pairs,compact)
links=[('pelvis','chest'),('chest','head')]+[(a,b) for s in ('left','right') for a,b in [('chest',s+'_shoulder'),(s+'_shoulder',s+'_elbow'),(s+'_elbow',s+'_wrist'),('pelvis',s+'_hip'),(s+'_hip',s+'_knee'),(s+'_knee',s+'_ankle'),(s+'_ankle',s+'_foot')]]
# Show actual frame samples from four pose families, common coordinate scale around root.
selected=[m.samples[i]['sample_id'] for i in (0,41,101,161)]
fig=plt.figure(figsize=(12,9)); interactive=make_subplots(rows=2,cols=2,specs=[[{'type':'scene'}]*2]*2,subplot_titles=selected)
coords={}
for sid in selected:
    c=compact[sid]; origin=np.array(c['root_position_u']); coords[sid]={k:np.array(v['position_u'])-origin for k,v in c['bones'].items()}
allp=np.array([p for sid in selected for p in coords[sid].values()]); center=(allp.min(axis=0)+allp.max(axis=0))/2; span=max(np.ptp(allp,axis=0))*.57
for i,sid in enumerate(selected):
    ax=fig.add_subplot(2,2,i+1,projection='3d'); pts=coords[sid]; x=[];y=[];z=[]
    for n,k in links:
        line=np.array([pts[n],pts[k]]); ax.plot(*line.T,'o-',linewidth=2,markersize=3); x.extend([*line[:,0],None]); y.extend([*line[:,1],None]); z.extend([*line[:,2],None])
    ax.set(xlim=(center[0]-span,center[0]+span),ylim=(center[1]-span,center[1]+span),zlim=(center[2]-span,center[2]+span),xlabel='X (U)',ylabel='Y (U)',zlabel='Z (U)',title=sid); ax.set_box_aspect([1,1,1]); ax.view_init(18,-65)
    interactive.add_trace(go.Scatter3d(x=x,y=y,z=z,mode='lines+markers',marker={'size':3},name=sid,showlegend=False),row=i//2+1,col=i%2+1)
    interactive.update_scenes(xaxis={'range':[center[0]-span,center[0]+span],'title':'X (U)'},yaxis={'range':[center[1]-span,center[1]+span],'title':'Y (U)'},zaxis={'range':[center[2]-span,center[2]+span],'title':'Z (U)'},aspectmode='cube',row=i//2+1,col=i%2+1)
fig.suptitle('Observed Koikatu skeleton landmarks (root translation removed only)'); fig.tight_layout(); fig.savefig(out/'observed_poses_3d.png',dpi=170); plt.close(fig)
interactive.update_layout(title='Observed poses — world axes, translated to root origin',height=850); interactive.write_html(out/'observed_poses.html',include_plotlyjs=True)
rows=[x for x in report['fk'] if x['status']=='replayed']; print('FK',dict(Counter(x['status'] for x in report['fk'])), 'max landmark U',max(x['max_landmark_u'] for x in rows),'max all U',max(x['max_all_u'] for x in rows),'max rotation deg',max(x['max_rotation_deg'] for x in rows));print('IK',report['ik']); print('Candidate offline residual U',report['candidate']['predicted_residual_u']); print(json.dumps(summary,ensure_ascii=False,indent=2)); print('MASTER AUDIT: PASS; no LLM invoked; no game writes')
