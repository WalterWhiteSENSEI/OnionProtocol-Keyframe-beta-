import argparse
from pathlib import Path
import sys
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import RESULTS, capture_path
from kkai.game_control import GameControl,B

p = argparse.ArgumentParser(description="复核控制器闭环和腕部离线逆解")
p.add_argument("--input", type=Path, default=capture_path("control"))
p.add_argument("--output", type=Path, default=RESULTS / "控制器闭环")
args = p.parse_args()
c = GameControl(args.input)
report = c.audit()
out = args.output
out.mkdir(parents=True, exist_ok=True)
base='fk_nonzero_reference'; actual='fk_chain_shoulder_elbow'; target=B@c.frame(actual).position('right_wrist'); candidate=c.solve_wrist_fk(base,'right',target); report['inverse_candidate']=candidate
(out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
(out/'offline_candidate.json').write_text(json.dumps(candidate['plan'],indent=2),encoding='utf-8')
print('Frames:',report['frames'],'Verified mappings:',report['verified'])
for r in report['fk']:print(r['snapshot'], 'rotation max deg',max(r['rotation_errors_deg'].values()),'landmark max U',max(r['landmark_errors'].values()),'all-node max U',r['max_node_error'])
for r in report['ik']:print(r['snapshot'],'before / after effector errors U',r['pre_error'],r['effector_error'],'target conversion error U',r['target_prediction_error'])
print('Offline candidate residual U:',candidate['predicted_position_error'])
fig=plt.figure(figsize=(12,6));pf=make_subplots(rows=1,cols=2,specs=[[{'type':'scene'},{'type':'scene'}]],subplot_titles=['FK chain replay','Offline inverse candidate'])
chain=['right_shoulder','right_elbow','right_wrist']; edges=[['pelvis','chest','head'],['left_shoulder','chest','right_shoulder'],['left_shoulder','left_elbow','left_wrist'],chain,['left_hip','pelvis','right_hip'],['left_hip','left_knee','left_ankle','left_foot'],['right_hip','right_knee','right_ankle','right_foot']]
r=c.frame(actual); r0=c.frame(base); pred=c.fk_replay(base,{'right_shoulder':[19,-13,18],'right_elbow':[-6,8,41]}); w=c.fk_replay(base,{x['semantic']:x['value'] for x in candidate['plan']['commands']})
for j,(title,world) in enumerate([('FK chain replay',pred),('Offline inverse candidate',w)],1):
    ax=fig.add_subplot(1,2,j,projection='3d');
    for i,edge in enumerate(edges):
        points=np.array([B@r.position(c.landmarks[k]) for k in edge]);ax.plot(*points.T,color='0.7',lw=1.4,label='Captured result skeleton' if i==0 else None);pf.add_trace(go.Scatter3d(x=points[:,0],y=points[:,1],z=points[:,2],mode='lines',line=dict(color='gray'),name='Captured result skeleton',showlegend=j==1 and i==0),row=1,col=j)
    for label,pts,color,ls in [('Initial right arm',np.array([B@r0.position(c.landmarks[k]) for k in chain]),'#777777','--'),('Measured right arm',np.array([B@r.position(c.landmarks[k]) for k in chain]),'#0072B2','-'),('Predicted right arm',np.array([B@world[c.landmarks[k]][:3,3] for k in chain]),'#D55E00','--')]:
        ax.plot(*pts.T,marker='o',linestyle=ls,color=color,label=label);pf.add_trace(go.Scatter3d(x=pts[:,0],y=pts[:,1],z=pts[:,2],mode='lines+markers',name=label,line=dict(color=color,dash='dash' if ls=='--' else 'solid'),showlegend=j==1),row=1,col=j)
    ax.scatter(*target,marker='x',s=85,c='black',label='Wrist target');pf.add_trace(go.Scatter3d(x=[target[0]],y=[target[1]],z=[target[2]],mode='markers',marker=dict(symbol='x',size=7,color='black'),name='Wrist target',showlegend=j==1),row=1,col=j)
    ax.set(title=title,xlabel='X (U)',ylabel='Y (U)',zlabel='Z (U)'); ax.set_box_aspect((1,1,1));ax.set_xlim(-.85,.85);ax.set_ylim(-.85,.85);ax.set_zlim(1.1,2.8);ax.view_init(15,-65)
    ax.legend(fontsize=7,loc='upper left')
fig.tight_layout();fig.savefig(out/'control_3d.png',dpi=180);plt.close(fig)
for scene in ['scene','scene2']:pf.update_layout(**{scene:dict(aspectmode='cube',xaxis=dict(title='X (U)',range=[-.85,.85]),yaxis=dict(title='Y (U)',range=[-.85,.85]),zaxis=dict(title='Z (U)',range=[1.1,2.8]),camera=dict(eye=dict(x=1.1,y=-2,z=.7)))})
pf.update_layout(title='Measured game FK vs offline predictions',height=650);pf.write_html(out/'control.html',include_plotlyjs=True)
print('Output:',out)
