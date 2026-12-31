"""EXP-005: bilateral 3D position IK, seven revolute DOFs."""
from pathlib import Path
import json
import numpy as np
from scipy.spatial.transform import Rotation
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import plotly.graph_objects as go

OUT = Path(__file__).resolve().parents[3] / '临时（已归档）/复算输出' / Path(__file__).stem
TOL = 1e-6
MAX_ITER = 500
DAMPING = 0.05
STEP = 0.25
X, Y, Z = np.eye(3)
NAMES = ['pelvis','chest','R shoulder','R elbow','R wrist','L shoulder','L elbow','L wrist']
EDGES = [(0,1),(1,2),(2,3),(3,4),(1,5),(5,6),(6,7)]
METHODS = ('transpose','pinv','dls')

def rot(axis, angle):
    return Rotation.from_rotvec(axis * angle).as_matrix()


def fk(q):
    p = np.zeros((8,3)); p[1] = [0,0,.45]
    origins = np.zeros((7,3)); axes = np.zeros((7,3))
    origins[0] = p[1]; axes[0] = Z
    chest = rot(Z,q[0])
    for side, j, s in [(1,1,2),(-1,4,5)]:
        p[s] = p[1] + chest @ (side*.18*X)
        origins[j:j+2] = p[s]
        axes[j] = chest @ Z
        yaw = chest @ rot(Z,q[j])
        axes[j+1] = yaw @ X
        shoulder = yaw @ rot(X,q[j+1])
        p[s+1] = p[s] + shoulder @ (.25*Y)
        origins[j+2] = p[s+1]; axes[j+2] = shoulder @ X
        elbow = shoulder @ rot(X,q[j+2])
        p[s+2] = p[s+1] + elbow @ (.25*Y)
    return p, origins, axes


def task(q):
    return fk(q)[0][[4,7]].ravel()


def jacobian(q):
    p, origins, axes = fk(q)
    J = np.zeros((6,7))
    for row, wrist, indices in [(0,4,[0,1,2,3]),(3,7,[0,4,5,6])]:
        for j in indices:
            J[row:row+3,j] = np.cross(axes[j],p[wrist]-origins[j])
    return J


def finite_difference(q,h=1e-6):
    return np.column_stack([(task(q+h*b)-task(q-h*b))/(2*h) for b in np.eye(7)])


def solve(q0,target,method):
    q = q0.copy(); history = []
    status = 'iteration_limit'
    for k in range(MAX_ITER+1):
        p = fk(q)[0]; e = target - p[[4,7]].ravel(); J = jacobian(q)
        error = np.linalg.norm(e)
        history.append(dict(q=q.copy(), p=p, error=float(error), sigma=float(np.linalg.svd(J,compute_uv=False)[-1])))
        if error < TOL:
            status = 'converged'; break
        if k == MAX_ITER: break
        if method == 'transpose':
            g = J.T @ e; v = J @ g
            delta = g * (e@v)/(v@v) if np.linalg.norm(v) > 1e-14 else np.zeros(7)
        elif method == 'pinv':
            delta = np.linalg.pinv(J,rcond=1e-10) @ e
        else:
            delta = J.T @ np.linalg.solve(J@J.T + DAMPING**2*np.eye(6), e)
        size = np.linalg.norm(delta)
        if size < 1e-12:
            status = 'stationary'; break
        q += delta * min(1., STEP/size)
    return status, history


def segments(p):
    return np.array([v for a,b in EDGES for v in (p[a],p[b],[np.nan]*3)])


def draw_skeleton(ax,p, label, **kw):
    s = segments(p); ax.plot(*s.T, label=label, marker='o', markersize=3, **kw)


def plot_case(name,target,results):
    targets=target.reshape(2,3); first=results['dls'][1][0]['p']
    allp=np.concatenate([targets, *[r['p'] for _,hist in results.values() for r in hist]])
    lo=allp.min(axis=0); hi=allp.max(axis=0); center=(lo+hi)/2; span=max(.8,float(max(hi-lo)))*.63
    ranges=[(x-span,x+span) for x in center]
    fig=plt.figure(figsize=(8,6)); ax=fig.add_subplot(projection='3d')
    draw_skeleton(ax,first,'Initial',linestyle='--',alpha=.5)
    for method,(status,hist) in results.items():
        draw_skeleton(ax,hist[-1]['p'],f'{method}: {status}',alpha=.85)
    ax.scatter(*targets.T,marker='x',s=70,label='Targets')
    for wrist in [4,7]:
        trace=np.array([r['p'][wrist] for r in results['dls'][1]])
        ax.plot(*trace.T,linestyle=':',label='DLS wrist path' if wrist==4 else None)
    ax.set(xlabel='X right (m)',ylabel='Y forward (m)',zlabel='Z up (m)',xlim=ranges[0],ylim=ranges[1],zlim=ranges[2],title=name+' - final skeletons')
    ax.set_box_aspect((1,1,1)); ax.view_init(elev=23,azim=-55); ax.legend(fontsize=8,loc='upper left'); fig.tight_layout()
    fig.savefig(OUT/f'{name}_3d.png',dpi=200); plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4))
    for method,(_,hist) in results.items():
        ax.semilogy([max(r['error'],1e-16) for r in hist],label=method)
    ax.axhline(TOL,linestyle='--',label='tolerance'); ax.set(xlabel='Iteration',ylabel='Combined wrist error (m)',title=name+' - convergence'); ax.grid(alpha=.25); ax.legend(); fig.tight_layout(); fig.savefig(OUT/f'{name}_convergence.png',dpi=200); plt.close(fig)
    def trace(p,label,**kwargs):
        s=segments(p)
        return go.Scatter3d(x=s[:,0],y=s[:,1],z=s[:,2],mode='lines+markers',name=label,**kwargs)
    dls=results['dls'][1]
    vis=go.Figure()
    vis.add_trace(trace(dls[0]['p'],'DLS current',line=dict(width=7)))
    vis.add_trace(trace(first,'Initial',opacity=.3,line=dict(dash='dash')))
    for method,(status,hist) in results.items():
        vis.add_trace(trace(hist[-1]['p'],f'{method} final ({status})',opacity=.5,visible='legendonly'))
    vis.add_trace(go.Scatter3d(x=targets[:,0],y=targets[:,1],z=targets[:,2],mode='markers',marker=dict(symbol='x',size=7),name='Targets'))
    for wrist,label in [(4,'Right'),(7,'Left')]:
        tr=np.array([r['p'][wrist] for r in dls]); vis.add_trace(go.Scatter3d(x=tr[:,0],y=tr[:,1],z=tr[:,2],mode='lines',line=dict(dash='dot'),name=label+' DLS path'))
    indices=sorted(set(np.linspace(0,len(dls)-1,min(len(dls),101),dtype=int)))
    vis.frames=[go.Frame(name=str(i),data=[trace(dls[i]['p'],'DLS current',line=dict(width=7))],traces=[0]) for i in indices]
    vis.update_layout(title=name+' | drag to orbit, slider = DLS iteration',scene=dict(xaxis=dict(title='X right (m)',range=ranges[0]),yaxis=dict(title='Y forward (m)',range=ranges[1]),zaxis=dict(title='Z up (m)',range=ranges[2]),aspectmode='cube'),sliders=[dict(currentvalue=dict(prefix='Iteration: '),steps=[dict(label=str(i),method='animate',args=[[str(i)],dict(mode='immediate',frame=dict(duration=0,redraw=True),transition=dict(duration=0))]) for i in indices])],updatemenus=[dict(type='buttons',buttons=[dict(label='Play DLS',method='animate',args=[None,dict(frame=dict(duration=70,redraw=True),transition=dict(duration=0),fromcurrent=True)]),dict(label='Pause',method='animate',args=[[None],dict(mode='immediate',frame=dict(duration=0,redraw=False),transition=dict(duration=0))])])])
    vis.write_html(OUT/f'{name}.html',include_plotlyjs=True,full_html=True)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    q0=np.deg2rad([0,-20,15,35,20,-10,30]); zero=np.zeros(7)
    qgoal=np.deg2rad([18,-35,10,65,25,20,50]); near=np.deg2rad([5,-6,3,4,8,-4,5])
    a=task(qgoal); b=task(near); c=a.copy(); c[:3]=[.95,.10,.45]
    d=task(zero); d[[1,4]]-=.10
    cases=[('A_reachable',q0,a),('B_near_extension',q0,b),('C_outside',q0,c),('D_singular',zero,d)]
    diff=max(np.max(np.abs(jacobian(q)-finite_difference(q))) for q in [q0,qgoal,near,zero]); print(f'Jacobian max component difference: {diff:.3e} m/rad')
    J=jacobian(qgoal); N=np.eye(7)-np.linalg.pinv(J)@J; null=np.linalg.norm(J@N); print(f'Nullspace ||J N||_F: {null:.3e} m/rad; rank={np.linalg.matrix_rank(J)}')
    report={}; passed=diff<1e-8 and null<1e-10
    for name,start,target in cases:
        print('\n'+name, 'targets=',np.round(target.reshape(2,3),6))
        results={m:solve(start,target,m) for m in METHODS}; report[name]={}
        for m,(status,hist) in results.items():
            last=hist[-1]; wrist_errors=np.linalg.norm(last['p'][[4,7]]-target.reshape(2,3),axis=1)
            print(f'{m:9s} {status:16s} iter={len(hist)-1:3d} error={last["error"]:.6e} m  right={wrist_errors[0]:.6e} left={wrist_errors[1]:.6e} sigma_min={last["sigma"]:.3e}')
            report[name][m]=dict(status=status,target=target.tolist(),history=[dict(q=r['q'].tolist(),p=r['p'].tolist(),error=r['error'],sigma=r['sigma']) for r in hist])
            if name.startswith('C'): passed &= status!='converged' and wrist_errors[0]>=np.linalg.norm(target[:3]-np.array([0,0,.45]))-.68-1e-10
            if name.startswith('D'): passed &= status=='stationary' and last['error']>TOL
        if name.startswith(('A','B')): passed &= results['dls'][0]=='converged' and results['pinv'][0]=='converged'
        plot_case(name,target,results)
    (OUT/'history.json').write_text(json.dumps(report),encoding='utf-8')
    print('\nEXP-005:', 'PASS' if passed else 'FAIL'); print('Figures:',OUT)
    if not passed: raise SystemExit(1)

if __name__=='__main__': main()
