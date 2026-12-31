import argparse
from pathlib import Path
import sys
import json
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "算法库"))
from kkai.paths import RESULTS
from kkai.skeleton import upper_body_model
from kkai.fk import forward
from kkai.snapshot import from_fk, Snapshot, Collider
from kkai.query import Query
import plotly.graph_objects as go

p = argparse.ArgumentParser(description="导出骨架合成快照和空间查询结果")
p.add_argument("--output", type=Path, default=RESULTS / "骨架快照")
out = p.parse_args().output
out.mkdir(parents=True, exist_ok=True)
m=upper_body_model(); q=np.deg2rad([15,-30,15,60,30,-15,75]); s=from_fk(m,forward(m,q),id='demo',anatomical={'right_wrist':np.eye(3)},colliders={'forearm':Collider('forearm','right_elbow','capsule',[0,0,0],[0,.25,0],.035),'hand':Collider('hand','left_wrist','sphere',[0,0,0],[0,0,0],.045)},collision_pairs=(('forearm','hand'),)); s.save(out/'snapshot.json'); s=Snapshot.load(out/'snapshot.json'); Q=Query(s)
facts=[Q.relative('right_wrist','right_shoulder'),Q.flexion('right_shoulder','right_elbow','right_wrist'),Q.orientation('right_wrist',[0,0,1]),*Q.collisions()]
(out/'facts.json').write_text(json.dumps(facts,indent=2),encoding='utf-8')
fig=go.Figure()
for k,p in s.parents.items():
    if p is not None:
        xyz=np.array([s.world[p][:3,3],s.world[k][:3,3]])
        fig.add_trace(go.Scatter3d(x=xyz[:,0],y=xyz[:,1],z=xyz[:,2],mode='lines+markers',name=k))
fig.update_layout(title='Synthetic snapshot (not Koikatu)',scene=dict(aspectmode='data',xaxis_title='X / m',yaxis_title='Y / m',zaxis_title='Z / m'))
fig.write_html(str(out/'skeleton.html'),include_plotlyjs=True)
print(out)
