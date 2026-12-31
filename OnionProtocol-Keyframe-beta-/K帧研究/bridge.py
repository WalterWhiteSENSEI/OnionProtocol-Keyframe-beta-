"""Export a real seven-track control trace plus two FK tracks in Onion's stream format."""
from math import acos, sin, hypot, dist
from xml.etree import ElementTree as ET

from survey import (angular_distance, crc, curve_nodes, curve_kind, describe_target,
                    evaluate, index, raw_xml, read_value, single, write_json)

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def unit(q):
    length=hypot(*q)
    if abs(length**2-1)>1e-4:
        raise ValueError('non-unit rotation')
    return [v/length for v in q]

def slerp(a,b,u):
    if dot(a,b)<0:
        b=[-v for v in b]
    theta=acos(min(1,dot(a,b)))
    if theta<1e-7:
        return unit([(1-u)*x+u*y for x,y in zip(a,b)])
    left=sin((1-u)*theta)/sin(theta)
    right=sin(u*theta)/sin(theta)
    return [left*x+right*y for x,y in zip(a,b)]

def sample_pair(a,b,t,linear=False):
    x=(t-a['t'])/(b['t']-a['t'])
    u=x if linear else evaluate(a['curve'],x)
    if len(a['value'])==4:
        return slerp(unit(a['value']),unit(b['value']),u)
    return [p+(q-p)*u for p,q in zip(a['value'],b['value'])]

def export_trace():
    row=next(r for r in index if r['Code']=='S34')
    xml=ET.fromstring(raw_xml(row))
    tracks=list(xml.iter('interpolable'))
    expected={
        48:('kkpe_verified_path','cf_j_shoulder_R','boneRot'),
        52:('ik_work','cf_t_hand_R(work)','guideObjectPos'),
        53:('ik_work','cf_t_hand_R(work)','guideObjectRot'),
        54:('ik_work','cf_t_elbo_R(work)','guideObjectPos'),
        55:('ik_work','cf_t_shoulder_R(work)','guideObjectPos'),
        57:('fk_verified','cf_j_neck','guideObjectRot'),
        58:('fk_verified','cf_j_head','guideObjectRot')}
    controls=[]
    for n,target in expected.items():
        tr=tracks[n]
        binding=row['Bindings'][n]
        model=tr.get('id')
        scope,bone,gate=describe_target(tr,binding)
        assert (scope,bone,model)==target and gate is not False
        assert tr.get('objectIndex')=='0' and binding['Index']==8 and binding['DictKey']==0
        assert tr.get('enabled')=='true'
        path=tr.get('guideObjectPath',tr.get('parameter'))
        keys=[]
        for key in tr.findall('keyframe'):
            curve=curve_nodes(key)
            assert curve_kind(curve) in ('linear','two_node_custom','smoothstep')
            time=single(key.get('time'))
            assert not keys or time>keys[-1]['t']
            value=read_value(key,model)
            if len(value)==4:
                unit(value)
            keys.append(dict(t=time,value=value,curve=curve))
        controls.append(dict(track=n,owner=tr.get('owner'),model=model,path=path,
                             scope=scope,joint=bone,gate=gate,keys=keys))
    trace=dict(scene=row['Code'],xml_sha256=row['XMLHash'],object_index=0,tree_index=8,dict_key=0,
               duration=single(xml.get('duration')),active_fk=binding['ActiveFK'],active_ik=binding['ActiveIK'],
               units='Timeline seconds, raw Guide/KKPE components, quaternions xyzw',
               curve_columns=['time','value','inTangent','outTangent'],tracks=controls)
    write_json('S34-controls.json',trace)
    return trace

def coefficients(samples,span):
    # Cubic through samples at relative times 0, 1/3, 2/3, 1.
    a,b,c,d=samples
    third=d-3*c+3*b-a
    second=c-2*b+a
    rate=3/span
    return [third/6*rate**3,(second-third)/2*rate**2,
            ((b-a)-second/2+third/3)*rate,a]

def fit_segment(sample,t0,t1,channels,depth=0):
    span=t1-t0
    points=[sample(t0+span*i/3) for i in range(4)]
    curves=[coefficients(samples,span) for samples in zip(*points)]
    def error(u):
        x=span*u
        estimate=[((a*x+b)*x+c)*x+d for a,b,c,d in curves]
        return dist(estimate,sample(t0+x))
    if max(error(u) for u in (0.125,0.25,0.5,0.75,0.875))>2e-6:
        mid=single((t0+t1)/2)
        if depth>=16 or not t0<mid<t1:
            raise ValueError('insufficient time resolution')
        fit_segment(sample,t0,mid,channels,depth+1)
        fit_segment(sample,mid,t1,channels,depth+1)
        return
    for channel,curve in zip(channels,curves):
        channel.append([t0,*curve])

def fk_channels(track):
    keys=[]
    for key in track['keys']:
        q=unit(key['value'])
        if keys and dot(keys[-1]['value'],q)<0:
            q=[-v for v in q]
        keys.append({**key,'value':q})
    assert keys[0]['t']==0
    channels=[[] for _ in range(4)]
    for a,b in zip(keys,keys[1:]):
        fit_segment(lambda t:sample_pair(a,b,t),a['t'],b['t'],channels)
    for channel,v in zip(channels,unit(keys[-1]['value'])):
        channel.append([keys[-1]['t'],0,0,0,v])
    return channels

def main():
    trace=export_trace()
    fk_tracks=[r for r in trace['tracks'] if r['scope']=='fk_verified' and r['gate']]
    clip=dict(bindings=[[crc(tr['path']),2] for tr in fk_tracks],
              duration=trace['duration'],start=0,speed=1,
              stream=[ch for tr in fk_tracks for ch in fk_channels(tr)],
              dense=dict(count=0,frames=0,begin=0,rate=1,values=[]),constant=[])
    write_json('S34-head-neck.onion.json',clip)
    records=[]
    for tr in trace['tracks']:
        keys=tr['keys']
        rotation=len(keys[0]['value'])==4
        errors=[]
        for a,b in zip(keys,keys[1:]):
            for i in range(1,100):
                t=a['t']+(b['t']-a['t'])*i/100
                curved=sample_pair(a,b,t)
                straight=sample_pair(a,b,t,True)
                delta=angular_distance(curved,straight) if rotation else dist(curved,straight)
                errors.append((delta,t,a['t'],b['t']))
        delta,t,ta,tb=max(errors)
        records.append(dict(track=tr['track'],joint=tr['joint'],model=tr['model'],keys=len(keys),
                            samples=len(errors),unit='deg' if rotation else 'raw_position',
                            max_error_if_curve_ignored=delta,at_second=t,key_interval=[ta,tb]))
    write_json('curve-comparison.json',records)
    print('S34 raw controls',sum(r['keys'] for r in records),'keys')
    print('Onion FK polynomial rows per channel',[len(ch) for ch in clip['stream']])
    for r in records:
        print(r['track'],r['joint'],r['model'],round(r['max_error_if_curve_ignored'],6),r['unit'])

if __name__=='__main__':
    main()
