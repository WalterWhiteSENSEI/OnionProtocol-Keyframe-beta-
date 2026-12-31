"""EXP-007: proxy collision, contact and static support. Units: m, kg."""
import json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import plotly.graph_objects as go

OUT = Path(__file__).resolve().parents[3] / '临时（已归档）/复算输出' / Path(__file__).stem
S = np.array([.22, 0., .48])
A, B = np.array([0., 0., .05]), np.array([0., 0., .45])
L = .25
RT, RU, RF, RH = .13, .045, .035, .045
TOL = 1e-9


def closest_point(p, a, b):
    u = b-a
    uu = u @ u
    return a if uu == 0 else a + np.clip((p-a) @ u / uu, 0, 1)*u


def segment_distance(a, b, c, d):
    u, v = b-a, d-c
    st = np.linalg.lstsq(np.column_stack((u, -v)), c-a, rcond=None)[0]
    pairs = [(a, closest_point(a,c,d)), (b, closest_point(b,c,d)),
             (closest_point(c,a,b),c), (closest_point(d,a,b),d)]
    if np.all((st >= 0) & (st <= 1)):
        pairs.append((a+st[0]*u, c+st[1]*v))
    return min(np.linalg.norm(x-y) for x,y in pairs)


def elbow_circle(H, angles):
    delta = H-S
    d = np.linalg.norm(delta)
    a = delta/d
    u = np.array([0.,0.,1.]); u -= (u@a)*a; u /= np.linalg.norm(u)
    v = np.cross(a,u)
    r = np.sqrt(L**2-d**2/4)
    return (S+H)/2 + r*(np.cos(angles)[:,None]*u+np.sin(angles)[:,None]*v)


def gaps(E,H):
    return np.array([segment_distance(S,E,A,B)-RU-RT,
                     segment_distance(E,H,A,B)-RF-RT,
                     np.linalg.norm(H-closest_point(H,A,B))-RH-RT,
                     np.linalg.norm(H-closest_point(H,S,E))-RH-RU])


def capsule(a,b,r):
    # Surface rings: hemisphere, cylinder, hemisphere; sphere is a zero-length capsule.
    d = np.linalg.norm(b-a)
    w = (b-a)/d if d else np.array([0.,0.,1.])
    seed = np.eye(3)[np.argmin(np.abs(w))]
    u = np.cross(w,seed); u /= np.linalg.norm(u); v = np.cross(w,u)
    t = np.linspace(-np.pi/2,0,10); h = np.linspace(0,np.pi/2,10)
    z = np.r_[r*np.sin(t), d+r*np.sin(h)]
    rad = np.r_[r*np.cos(t), r*np.cos(h)]
    theta = np.linspace(0,2*np.pi,37)
    P = a+z[:,None,None]*w+rad[:,None,None]*(np.cos(theta)[None,:,None]*u+np.sin(theta)[None,:,None]*v)
    return P[:,:,0],P[:,:,1],P[:,:,2]


def proxies(E,H):
    return [('Torso',A,B,RT,'#8c9bad'),('Upper arm',S,E,RU,'#168779'),
            ('Forearm',E,H,RF,'#d18b36'),('Hand',H,H,RH,'#396ca3')]


def pose_plot(name, E,H, extra=''):
    fig = plt.figure(figsize=(7,6)); ax = fig.add_subplot(projection='3d')
    html = go.Figure()
    for label,a,b,r,col in proxies(E,H):
        x,y,z = capsule(a,b,r)
        ax.plot_surface(x,y,z,color=col,alpha=.42,linewidth=0)
        html.add_trace(go.Surface(x=x,y=y,z=z,colorscale=[[0,col],[1,col]],showscale=False,opacity=.48,name=label,showlegend=True,hoverinfo='name'))
    p=np.array([S,E,H]); ax.plot(*p.T,'ko-',lw=1.7); ax.scatter(*H,marker='x',s=75,color='crimson')
    html.add_trace(go.Scatter3d(x=p[:,0],y=p[:,1],z=p[:,2],mode='lines+markers+text',text=['S','E','H'],textposition='top center',name='Joint centers',line=dict(color='black',width=5)))
    ax.set(xlim=(-.3,.5),ylim=(-.4,.4),zlim=(-.1,.7),xlabel='X (m)',ylabel='Y (m)',zlabel='Z (m)',title=name+'\n'+extra)
    ax.set_box_aspect((1,1,1)); ax.view_init(22,-62); fig.tight_layout(); fig.savefig(OUT/f'{name}_3d.png',dpi=180); plt.close(fig)
    html.update_layout(title=name+' | '+extra,scene=dict(xaxis=dict(range=[-.3,.5],title='X (m)'),yaxis=dict(range=[-.4,.4],title='Y (m)'),zaxis=dict(range=[-.1,.7],title='Z (m)'),aspectmode='cube'))
    html.write_html(OUT/f'{name}.html',include_plotlyjs=True)


def balance_plot(cases):
    # Fixed soles, toy point-mass distribution, no force/torque solver.
    fig=plt.figure(figsize=(7,6)); ax=fig.add_subplot(projection='3d'); html=go.Figure()
    for x in [-.12,.12]:
        p=np.array([[x-.06,-.10,0],[x+.06,-.10,0],[x+.06,.18,0],[x-.06,.18,0],[x-.06,-.10,0]])
        ax.plot(*p.T,color='black'); html.add_trace(go.Scatter3d(x=p[:,0],y=p[:,1],z=p[:,2],mode='lines',name='Foot contact'))
    p=np.array([[-.18,-.10,0],[.18,-.10,0],[.18,.18,0],[-.18,.18,0],[-.18,-.10,0]])
    ax.plot(*p.T,'k--'); html.add_trace(go.Scatter3d(x=p[:,0],y=p[:,1],z=p[:,2],mode='lines',name='Support hull',line=dict(dash='dash')))
    for name,points,com,margin in cases:
        color='#168779' if margin>=0 else '#c74440'; proj=com.copy(); proj[2]=0
        ax.scatter(*points.T,color=color,alpha=.45); ax.scatter(*com,color=color,s=70,label=name); ax.plot(*np.array([com,proj]).T,color=color,linestyle='--'); ax.scatter(*proj,color=color,marker='x',s=65)
        html.add_trace(go.Scatter3d(x=points[:,0],y=points[:,1],z=points[:,2],mode='markers',name=name+' mass points',marker=dict(color=color,size=5)))
        p2=np.array([com,proj]); html.add_trace(go.Scatter3d(x=p2[:,0],y=p2[:,1],z=p2[:,2],mode='lines+markers',name=name+' CoM projection',line=dict(color=color,width=5,dash='dash')))
    ax.set(xlim=(-.5,.5),ylim=(-.5,.5),zlim=(0,1.5),xlabel='X (m)',ylabel='Y (m)',zlabel='Z (m)',title='Toy static support test'); ax.set_box_aspect((1,1,1.5)); ax.legend(); fig.tight_layout(); fig.savefig(OUT/'D_support_3d.png',dpi=180); plt.close(fig)
    html.update_layout(title='Toy static support test',scene=dict(aspectmode='data',xaxis_title='X (m)',yaxis_title='Y (m)',zaxis_title='Z (m)')); html.write_html(OUT/'D_support.html',include_plotlyjs=True)


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    angles=np.deg2rad(np.arange(0,360,.5)); H=np.array([-.10,.20,.45]); elbows=elbow_circle(H,angles)
    G=np.array([gaps(E,H) for E in elbows]); i=452; j=np.argmax(G.min(axis=1))
    result={}
    for name,k in [('A_collision',i),('B_filtered',j)]:
        E=elbows[k]; g=G[k]; length_error=max(abs(np.linalg.norm(E-S)-L),abs(np.linalg.norm(H-E)-L))
        print(f'{name}: swivel={np.rad2deg(angles[k]):.1f} deg, elbow={E.round(6)}, gaps={g.round(6)}, length error={length_error:.2e} m')
        assert length_error<TOL
        result[name]={'S':S.tolist(),'E':E.tolist(),'H':H.tolist(),'swivel_deg':float(np.rad2deg(angles[k])),'gaps_m':g.tolist(),'length_error_m':float(length_error)}
        pose_plot(name,E,H,f'min gap = {g.min():+.4f} m')
    assert G[i].min()<0 and G[j].min()>0
    # Hand/torso pair only: local geometric test, not a full arm pose.
    contact=[]
    fig=plt.figure(figsize=(7,6)); ax=fig.add_subplot(projection='3d'); html=go.Figure()
    for label,a,b,r,col in [('Torso',A,B,RT,'#8c9bad')]+[(label,np.array([0.,y,.30]),np.array([0.,y,.30]),RH,col) for label,y,col in [('Separated',.205,'#168779'),('Tangent',.175,'#396ca3'),('Overlap',.155,'#c74440')]]:
        x,y,z=capsule(a,b,r); ax.plot_surface(x,y,z,color=col,alpha=.42,linewidth=0); html.add_trace(go.Surface(x=x,y=y,z=z,colorscale=[[0,col],[1,col]],showscale=False,opacity=.45,name=label,showlegend=True,hoverinfo='name'))
        if label!='Torso':
            g=np.linalg.norm(a-closest_point(a,A,B))-RT-RH; contact.append(float(g)); print(f'C_{label}: gap={g:+.6f} m'); ax.text(*(a+np.array([.055,0,0])),label,fontsize=9)
    assert np.allclose(contact,[.03,0,-.02],atol=TOL,rtol=0)
    ax.set(xlim=(-.3,.3),ylim=(-.2,.4),zlim=(-.05,.55),xlabel='X (m)',ylabel='Y (m)',zlabel='Z (m)',title='C: three alternative hand positions (overlay)'); ax.set_box_aspect((1,1,1)); ax.view_init(22,-25); fig.tight_layout(); fig.savefig(OUT/'C_contact_3d.png',dpi=180); plt.close(fig)
    html.update_layout(title='C: alternative hand positions (overlay)',scene=dict(aspectmode='data')); html.write_html(OUT/'C_contact.html',include_plotlyjs=True)
    result['C_contact_gaps_m']=contact
    mass=np.array([20.,30.,10.]); cases=[]
    for name,shift in [('Centered',0.),('Forward',.36)]:
        points=np.array([[0.,0.,.45],[0.,shift,.95],[0.,shift,1.35]])
        com=np.average(points,axis=0,weights=mass); x,y=com[:2]; margin=min(x+.18,.18-x,y+.10,.18-y)
        print(f'D_{name}: CoM={com.round(6)}, support margin={margin:+.6f} m')
        cases.append((name,points,com,margin)); result['D_'+name]={'mass_kg':mass.tolist(),'points_m':points.tolist(),'com_m':com.tolist(),'support_margin_m':float(margin)}
    assert np.allclose([c[3] for c in cases],[.10,-.06],atol=TOL,rtol=0)
    balance_plot(cases)
    (OUT/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('EXP-007: PASS'); print('Figures:',OUT)

if __name__=='__main__':
    main()
