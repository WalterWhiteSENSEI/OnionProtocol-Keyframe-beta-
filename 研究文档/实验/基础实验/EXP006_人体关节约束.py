"""EXP-006: elbow constraints in a simplified spatial arm model."""
from pathlib import Path
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import plotly.graph_objects as go
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

OUT = Path(__file__).resolve().parents[3] / '临时（已归档）/复算输出' / Path(__file__).stem
S = np.array([0.18, 0.0, 0.45])
L = 0.25
TOL = 1e-6
Q0 = np.deg2rad([10, 10, 20])
COLORS = {'free': '#d97706', 'limited': '#007f79'}


def fk(q):
    yaw, pitch, flex = q
    shoulder = Rotation.from_euler('z', yaw) * Rotation.from_euler('x', pitch)
    elbow = S + shoulder.apply([0, L, 0])
    wrist = elbow + (shoulder * Rotation.from_euler('x', flex)).apply([0, L, 0])
    return np.array([S, elbow, wrist])


def solve(target, elbow_task, limited):
    # Identical shoulder bounds; only elbow bounds differ.
    lo = np.deg2rad([-90, -90, 0 if limited else -180])
    hi = np.deg2rad([90, 90, 140 if limited else 180])
    indices = [1, 2] if elbow_task else [2]
    def residual(q):
        return (fk(q)[indices] - target[indices]).ravel()
    result = least_squares(residual, Q0, bounds=(lo, hi),
                           ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=1000)
    points = fk(result.x)
    return {'angles_deg': np.rad2deg(result.x).tolist(),
            'points': points.tolist(), 'task_error_m': float(np.linalg.norm(result.fun)),
            'wrist_error_m': float(np.linalg.norm(points[2]-target[2])),
            'elbow_error_m': float(np.linalg.norm(points[1]-target[1])),
            'nfev': int(result.nfev), 'optimizer_success': bool(result.success),
            'link_error_m': float(np.max(np.abs(np.linalg.norm(np.diff(points,axis=0),axis=1)-L)))}


def plot_case(name, record):
    target = np.array(record['target_points'])
    elbow_task = record['elbow_task']
    initial = fk(Q0)
    points = [initial, np.array(record['free']['points']), np.array(record['limited']['points']), target[[1,2] if elbow_task else [2]]]
    cloud = np.concatenate(points)
    center = (cloud.min(axis=0)+cloud.max(axis=0))/2
    radius = max(np.ptp(cloud,axis=0).max()/2+0.06,0.28)
    bounds = [(c-radius,c+radius) for c in center]
    fig = plt.figure(figsize=(10,5), layout='constrained')
    interactive = go.Figure()
    for mode in ('free','limited'):
        r = record[mode]
        p = np.array(r['points'])
        title = f"{mode}: elbow {r['angles_deg'][2]:.2f} deg; task error {r['task_error_m']*1000:.3f} mm"
        ax = fig.add_subplot(1,2,1 if mode=='free' else 2,projection='3d')
        ax.plot(*initial.T,'--o',color='0.65',label='Initial',alpha=.65)
        ax.plot(*p.T,'-o',color=COLORS[mode],lw=2.5,label='Solved arm')
        ax.scatter(*target[2],marker='*',s=130,color='#2563eb',label='Wrist target')
        ax.plot(*np.array([p[2],target[2]]).T,':',color='#2563eb',lw=2)
        if elbow_task:
            ax.scatter(*target[1],marker='X',s=65,color='#7c3aed',label='Elbow target')
            ax.plot(*np.array([p[1],target[1]]).T,':',color='#7c3aed',lw=2)
        for label, xyz in zip(('S','E','H'),p): ax.text(*xyz,label)
        ax.set(xlim=bounds[0],ylim=bounds[1],zlim=bounds[2],xlabel='X (m)',ylabel='Y (m)',zlabel='Z (m)',title=title)
        ax.set_box_aspect((1,1,1)); ax.view_init(elev=23,azim=-55); ax.legend(loc='upper left',fontsize=7)
        interactive.add_trace(go.Scatter3d(x=p[:,0],y=p[:,1],z=p[:,2],mode='lines+markers+text',text=['S','E','H'],textposition='top center',name=title,line=dict(color=COLORS[mode],width=7),marker=dict(size=5)))
        for idx in ([1,2] if elbow_task else [2]):
            pair=np.array([p[idx],target[idx]])
            interactive.add_trace(go.Scatter3d(x=pair[:,0],y=pair[:,1],z=pair[:,2],mode='lines',line=dict(color=COLORS[mode],dash='dot',width=3),name=f'{mode} residual {idx}',showlegend=False))
    fig.suptitle(name.replace('_',' ')); fig.savefig(OUT/f'{name}_3d.png',dpi=180); plt.close(fig)
    interactive.add_trace(go.Scatter3d(x=initial[:,0],y=initial[:,1],z=initial[:,2],mode='lines+markers',name='Initial',line=dict(color='gray',dash='dash',width=4)))
    for idx,label,color in [(2,'Wrist target','#2563eb'),(1,'Elbow target','#7c3aed')]:
        if idx==1 and not elbow_task: continue
        interactive.add_trace(go.Scatter3d(x=[target[idx,0]],y=[target[idx,1]],z=[target[idx,2]],mode='markers',marker=dict(size=8,symbol='x',color=color),name=label))
    interactive.update_layout(title=name.replace('_',' '),scene=dict(xaxis=dict(title='X (m)',range=list(bounds[0])),yaxis=dict(title='Y (m)',range=list(bounds[1])),zaxis=dict(title='Z (m)',range=list(bounds[2])),aspectmode='cube'),legend=dict(orientation='h',y=-.1),margin=dict(l=0,r=0,b=80,t=60))
    interactive.write_html(OUT/f'{name}.html',include_plotlyjs=True)


def plot_radius():
    theta = np.linspace(0,180,361)
    distance = 2*L*np.cos(np.deg2rad(theta)/2)
    fig,ax=plt.subplots(figsize=(7,4),layout='constrained')
    ax.plot(theta,distance,label='Shoulder-wrist distance')
    ax.axvspan(140,180,alpha=.15,color='#d97706',label='Excluded by elbow limit')
    ax.axhline(.1,ls='--',color='#2563eb',label='Case B target')
    ax.axhline(2*L*np.cos(np.deg2rad(70)),ls=':',color='#007f79',label='Minimum allowed distance')
    ax.set(xlabel='Elbow flexion (deg)',ylabel='Distance (m)',xlim=(0,180),ylim=(0,.52)); ax.legend(fontsize=8); ax.grid(alpha=.2)
    fig.savefig(OUT/'radial_reach.png',dpi=180); plt.close(fig)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    bflex=2*np.arccos(.1/(2*L))
    cases=[('A_normal',np.deg2rad([25,15,75]),False),
           ('B_excess_flexion',np.array([np.deg2rad(20),-bflex/2,bflex]),False),
           ('C_wrist_only',np.deg2rad([20,30,-80]),False),
           ('D_wrist_and_elbow',np.deg2rad([20,30,-80]),True)]
    records={}
    dmin=2*L*np.cos(np.deg2rad(70))
    print(f'Constrained minimum radial distance: {dmin:.9f} m')
    for name,q_target,elbow_task in cases:
        target=fk(q_target)
        record={'target_points':target.tolist(),'elbow_task':elbow_task,'free':solve(target,elbow_task,False),'limited':solve(target,elbow_task,True)}
        records[name]=record
        print(f'\n{name}: wrist={np.round(target[2],6)}, radial distance={np.linalg.norm(target[2]-S):.6f} m')
        for mode in ('free','limited'):
            r=record[mode]
            print(f"  {mode:7s} q={np.round(r['angles_deg'],6)} deg; task={r['task_error_m']:.6e} m; wrist={r['wrist_error_m']:.6e} m; elbow={r['elbow_error_m']:.6e} m; nfev={r['nfev']}; optimizer_success={r['optimizer_success']}")
            assert r['link_error_m'] < 1e-12
            assert r['optimizer_success']
        assert -1e-8 <= record['limited']['angles_deg'][2] <= 140+1e-8
        plot_case(name,record)
    assert all(r['free']['task_error_m'] < TOL for r in records.values())
    assert records['A_normal']['limited']['task_error_m'] < TOL
    assert records['C_wrist_only']['limited']['task_error_m'] < TOL
    assert abs(records['B_excess_flexion']['limited']['wrist_error_m']-(dmin-.1)) < TOL
    assert records['D_wrist_and_elbow']['limited']['task_error_m'] > TOL
    assert records['D_wrist_and_elbow']['free']['angles_deg'][2] < 0
    plot_radius()
    (OUT/'results.json').write_text(json.dumps(records,indent=2),encoding='utf-8')
    print('\nEXP-006: PASS')
    print(f'Figures: {OUT}')


if __name__=='__main__':
    main()
