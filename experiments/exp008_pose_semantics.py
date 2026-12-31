"""EXP-008: deterministic spatial facts and pose differences (no LLM calls)."""
import json
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from exp003_forward_kinematics import NAMES, PARENTS, forward_kinematics
from exp007_spatial_constraints import elbow_circle, gaps

OUT = Path(__file__).resolve().parent / 'figures' / 'exp008'
EPS = 1e-10
POSITION_TOL = .02  # m, experimental semantic deadband
CONTACT_TOL = .005  # m, experimental approximate contact


def classify_axis(value, positive, negative, tol=POSITION_TOL):
    return positive if value > tol + EPS else negative if value < -tol - EPS else 'approximately_aligned'


def classify_gap(g):
    if g < -EPS:
        return 'overlap'
    if g <= EPS:
        return 'tangent'
    if g <= CONTACT_TOL + EPS:
        return 'near_contact'
    return 'separated'


def facts(world, frame='pelvis'):
    i = NAMES.index(frame) if frame != 'world' else None
    T = world[i] if i is not None else np.eye(4)
    R, t = T[:3, :3], T[:3, 3]
    p = (world[:, :3, 3] - t) @ R
    normal = R.T @ world[4, :3, 2]
    finger = R.T @ world[4, :3, 1]
    S, E, H = p[2:5]
    delta = H-S
    a, b = E-S, H-E
    flexion = np.rad2deg(np.arctan2(np.linalg.norm(np.cross(a,b)), a@b))
    angle = np.rad2deg(np.arctan2(np.linalg.norm(np.cross(normal,[0,0,1])), normal[2]))
    return {'frame':frame,'wrist_relative_to_shoulder_m':delta.tolist(),
            'distance_m':float(np.linalg.norm(delta)),
            'relations':[classify_axis(delta[0],'positive_x','negative_x'),
                         classify_axis(delta[1],'positive_y','negative_y'),
                         classify_axis(delta[2],'above','below')],
            'elbow_flexion_deg':float(flexion),'palm_normal':normal.tolist(),
            'finger_direction':finger.tolist(),'palm_angle_to_positive_z_deg':float(angle),
            'palm_z_label':'toward_positive_z' if angle<=30+EPS else 'toward_negative_z' if angle>=150-EPS else 'approximately_horizontal' if abs(angle-90)<=15+EPS else 'oblique'}


def difference(a,b,frame='pelvis'):
    A,B=facts(a,frame),facts(b,frame)
    def rotation(T):
        return (T[0,:3,:3].T if frame=='pelvis' else np.eye(3)) @ T[4,:3,:3]
    delta=np.array(B['wrist_relative_to_shoulder_m'])-A['wrist_relative_to_shoulder_m']
    return {'frame':frame,'delta_wrist_relative_to_shoulder_m':delta.tolist(),
            'delta_elbow_flexion_deg':B['elbow_flexion_deg']-A['elbow_flexion_deg'],
            'hand_rotation_change_deg':float(np.rad2deg(Rotation.from_matrix(rotation(b)@rotation(a).T).magnitude()))}


def pose_plot(cases):
    fig=plt.figure(figsize=(12,10))
    html=make_subplots(rows=2,cols=2,specs=[[{'type':'scene'}]*2 for _ in range(2)],subplot_titles=list(cases))
    for k,(name,T) in enumerate(cases.items()):
        p=T[:,:3,3]; n=T[4,:3,2]; finger=T[4,:3,1]; r=k//2+1; c=k%2+1
        ax=fig.add_subplot(2,2,k+1,projection='3d')
        for i,parent in enumerate(PARENTS):
            if parent==-1: continue
            pts=p[[parent,i]]; col='#168779' if 2<=i<=4 else '#8593a2'
            ax.plot(*pts.T,'o-',color=col,lw=2.7)
            html.add_trace(go.Scatter3d(x=pts[:,0],y=pts[:,1],z=pts[:,2],mode='lines+markers',name=NAMES[i],line=dict(color=col,width=6),marker=dict(size=3),showlegend=False),r,c)
        for label,v,col in [('Palm normal',n,'#d07c26'),('Finger direction',finger,'#416fb4')]:
            end=p[4]+.12*v
            ax.quiver(*p[4],*(.12*v),color=col,arrow_length_ratio=.22,label=label)
            html.add_trace(go.Scatter3d(x=[p[4,0],end[0]],y=[p[4,1],end[1]],z=[p[4,2],end[2]],mode='lines+markers',name=label,line=dict(color=col,width=6),marker=dict(size=[2,5]),showlegend=k==0),r,c)
        for j,axis in enumerate('XYZ'):
            v=T[0,:3,j]*.13; origin=p[0]; end=origin+v; col=['#c54b4b','#42985d','#416fb4'][j]
            ax.quiver(*origin,*v,color=col,arrow_length_ratio=.2); ax.text(*end,'B'+axis,color=col)
            html.add_trace(go.Scatter3d(x=[origin[0],end[0]],y=[origin[1],end[1]],z=[origin[2],end[2]],mode='lines+text',text=['','B'+axis],name='Body '+axis,line=dict(color=col,width=4),showlegend=False),r,c)
        f=facts(T); ax.set(title=f"{name} | flexion {f['elbow_flexion_deg']:.0f} deg",xlabel='World X (m)',ylabel='World Y (m)',zlabel='World Z (m)',xlim=(-.65,1.1),ylim=(-.85,.9),zlim=(-.65,1.1)); ax.set_box_aspect((1,1,1)); ax.view_init(20,-65)
        if k==0: ax.legend(loc='upper left',fontsize=8)
    fig.tight_layout(); fig.savefig(OUT/'pose_semantics_3d.png',dpi=180); plt.close(fig)
    scene=dict(aspectmode='cube',xaxis=dict(title='World X (m)',range=[-.65,1.1]),yaxis=dict(title='World Y (m)',range=[-.85,.9]),zaxis=dict(title='World Z (m)',range=[-.65,1.1]))
    html.update_layout(title='EXP-008: pose geometry and local anatomical directions',height=900,**{('scene'+(str(i) if i>1 else '')):scene for i in range(1,5)})
    html.write_html(OUT/'pose_semantics.html',include_plotlyjs=True)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    angles={'right_shoulder':('z',-30),'right_elbow':('x',60)}
    _,A=forward_kinematics(angles)
    _,B=forward_kinematics({**angles,'right_wrist':('y',180)})
    root=np.eye(4); root[:3,:3]=Rotation.from_euler('x',-90,degrees=True).as_matrix(); root[:3,3]=[.4,.1,.35]
    C=root@A
    _,D=forward_kinematics({**angles,'right_elbow':('x',100)})
    cases={'A_base':A,'B_palm_flip':B,'C_root_transform':C,'D_elbow_edit':D}
    result={'units':{'position':'m','angle':'deg'},'axes':'right-handed; pelvis X right, Y forward, Z up','thresholds':{'position_deadband_m':POSITION_TOL,'contact_m':CONTACT_TOL,'numerical_epsilon':EPS},'poses':{},'differences':{},'proxy_queries':[]}
    for name,T in cases.items():
        body,world=facts(T),facts(T,'world')
        result['poses'][name]={'joint_names':list(NAMES),'world_transforms':T.tolist(),'pelvis':body,'world':world}
        print(f"{name}: body delta={np.round(body['wrist_relative_to_shoulder_m'],6)}, body Z={body['relations'][2]}, world Z={world['relations'][2]}, flexion={body['elbow_flexion_deg']:.3f} deg, palm={np.round(body['palm_normal'],6)}")
    fA,fB,fC,fD=[facts(T) for T in cases.values()]
    assert np.allclose(A[:,:3,3],B[:,:3,3],atol=EPS,rtol=0)
    assert np.allclose(fA['palm_normal'],-np.array(fB['palm_normal']),atol=EPS,rtol=0)
    for key in ['wrist_relative_to_shoulder_m','distance_m','elbow_flexion_deg','palm_normal','finger_direction','palm_angle_to_positive_z_deg']:
        assert np.allclose(fA[key],fC[key],atol=EPS,rtol=0)
    assert fA['relations']==fC['relations'] and fA['palm_z_label']==fC['palm_z_label']
    assert facts(A,'world')['relations'][2]=='above' and facts(C,'world')['relations'][2]=='below'
    assert abs(fD['elbow_flexion_deg']-100)<EPS
    for name,T in list(cases.items())[1:]:
        d=difference(A,T); result['differences'][name]=d
        print(f"A -> {name}: wrist delta={np.round(d['delta_wrist_relative_to_shoulder_m'],6)}, flexion delta={d['delta_elbow_flexion_deg']:.3f} deg, hand rotation={d['hand_rotation_change_deg']:.3f} deg")
    assert abs(result['differences']['B_palm_flip']['hand_rotation_change_deg']-180)<EPS
    assert abs(result['differences']['D_elbow_edit']['delta_elbow_flexion_deg']-40)<EPS
    assert abs(result['differences']['C_root_transform']['hand_rotation_change_deg'])<EPS
    assert classify_axis(.02,'pos','neg')=='approximately_aligned' and classify_axis(-.02,'pos','neg')=='approximately_aligned'
    assert classify_axis(.021,'pos','neg')=='pos' and classify_axis(-.021,'pos','neg')=='neg'
    assert [classify_gap(v) for v in [-.02,0,.003,.03]]==['overlap','tangent','near_contact','separated']
    H=np.array([-.1,.2,.45]); elbows=elbow_circle(H,np.deg2rad([226,82.5])); pairs=['torso_upper_arm','torso_forearm','torso_hand','upper_arm_hand']
    for name,E in zip(['collision','filtered'],elbows):
        g=gaps(E,H); labels=[classify_gap(v) for v in g]; result['proxy_queries'].append({'case':name,'pairs':dict(zip(pairs,[{'gap_m':float(v),'label':l} for v,l in zip(g,labels)]))})
        print(f"Proxy {name}: min gap={min(g):+.6f} m, labels={labels}")
        assert (min(g)<0)==(name=='collision')
    (OUT/'spatial_facts.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    pose_plot(cases)
    print('EXP-008: PASS'); print('Figures:',OUT)

if __name__=='__main__': main()
