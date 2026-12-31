"""Controlled capture diagnostics, not a product UI."""
import argparse,json
from pathlib import Path
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import RESULTS, capture_path
from kkai.game_calibration import Calibration


def main():
    p = argparse.ArgumentParser(description="复核坐标标定和控制响应")
    p.add_argument("--input", type=Path, default=capture_path("calibration"))
    p.add_argument("--output", type=Path, default=RESULTS / "坐标标定")
    a = p.parse_args()
    c=Calibration(a.input);r=c.validate();out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    (out/'calibration_validation.json').write_text(json.dumps(r,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    names=['fk_right_elbow_xy','ik_right_wrist_x','ik_right_wrist_y','ik_right_wrist_z']; labels=['FK elbow X15 Y25','IK raw +X','IK raw +Y','IK raw +Z']; joints=list(c.verified)
    f=make_subplots(rows=2,cols=2,specs=[[{'type':'scene'}]*2]*2,subplot_titles=labels)
    m=plt.figure(figsize=(12,9)); all_points=[]; cases=[]
    for n in names:
        op=c.operations[n]; base=op['baseline_snapshot']; data=[('Mode baseline',np.array([c.position(base,k) for k in joints]),'gray'),('Measured',np.array([c.position(n,k) for k in joints]),'teal')]
        if n.startswith('fk'):
            w=c.replay_fk(base,op['affected_bone_id'],op['after_input']);data.append(('Predicted',np.array([c.vector(w[c.verified[k]][:3,3]) for k in joints]),'orange'))
        else:
            feedback=c.ik_feedback(n);data.append(('IK target',np.array([feedback['target']]),'orange'))
        all_points.extend(x for _,x,_ in data);cases.append(data)
    xyz=np.concatenate(all_points);lo=xyz.min(0);hi=xyz.max(0);center=(hi+lo)/2;radius=max(hi-lo)/2+.03
    for i,data in enumerate(cases):
        ax=m.add_subplot(2,2,i+1,projection='3d')
        for label,xyz,color in data:
            target=len(xyz)==1; marker='x' if target else 'o'; line='--' if label in ('Mode baseline','Predicted') else '-'
            ax.plot(*xyz.T,marker=marker,linestyle='None' if target else line,color=color,label=label,alpha=.85)
            f.add_trace(go.Scatter3d(x=xyz[:,0],y=xyz[:,1],z=xyz[:,2],mode='markers' if target else 'lines+markers',name=label,legendgroup=label,showlegend=(i==0 or i==1 and target),line=dict(color=color,dash='dash' if line=='--' else 'solid'),marker=dict(color=color,size=5,symbol='x' if target else 'circle')),row=i//2+1,col=i%2+1)
        bounds=[(x-radius,x+radius) for x in center];ax.set(xlim=bounds[0],ylim=bounds[1],zlim=bounds[2],xlabel='X right / U',ylabel='Y front / U',zlabel='Z up / U',title=labels[i]);ax.set_box_aspect((1,1,1));ax.view_init(20,-65);ax.legend(fontsize=8)
        f.update_scenes(xaxis=dict(title='X right / U',range=list(bounds[0])),yaxis=dict(title='Y front / U',range=list(bounds[1])),zaxis=dict(title='Z up / U',range=list(bounds[2])),aspectmode='cube',row=i//2+1,col=i%2+1)
    m.suptitle('Koikatu controlled capture | verified controller landmarks | Unity units');m.tight_layout();m.savefig(out/'calibration_3d.png',dpi=160);plt.close(m)
    f.update_layout(title='Measured vs offline prediction / target (Unity units)',height=900);f.write_html(out/'calibration.html',include_plotlyjs=True)
    print(f"Frames validated: {r['frames']}; FK cases: {len(r['fk'])}")
    print(f"Max FK local rotation error: {max(x['local_rotation_error_deg'] for x in r['fk']):.6g} deg")
    print(f"Max FK verified landmark error: {max(max(x['landmark_position_errors'].values()) for x in r['fk']):.6g} U")
    print(f"Max FK all-node error: {max(x['maximum_node_position_error'] for x in r['fk']):.6g} U")
    for x in r['ik']:print(f"{x['snapshot']}: final error {x['error_norm']:.9f} U")
    print('Output:',out.resolve())

if __name__=='__main__':main()
