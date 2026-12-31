"""Audit the scene index with the original XML as the source of keys and curves.
Run after TestKKAIStudy. Aggregate only technical fields and pseudonymous indices.
"""
import csv
import functools
import struct
import statistics
from collections import defaultdict
import os, json, hashlib, re, math, zlib
from pathlib import Path
from collections import Counter
from xml.etree import ElementTree as ET
base=Path(__file__).resolve().parent
root=Path(os.environ.get('KKAI_STUDIO_SCENES',r'E:\H\Koikatu\UserData\studio\scene'))
index=json.loads((base/'scene-index.json').read_bytes())
files={hashlib.sha256(p.relative_to(root).as_posix().encode()).hexdigest():p for p in root.rglob('*.png')}
def raw_xml(row):
    path=files[row['PathHash']]
    assert path.stat().st_size==row['Size']
    with path.open('rb') as f:
        f.seek(row['Offset'])
        data=f.read(row['Length'])
    assert hashlib.sha256(data).hexdigest()==row['XMLHash']
    return data

game=base.parents[1]/'GameDate'/'motion_bridge_master'
def load_json(path):
    return json.loads(path.read_text('utf-8-sig'))
fkindex=load_json(game/'anatomy/fk_response_index.json')
session=game/'capture'/'sessions'/fkindex['session']
controllers=load_json(session/'controller_mapping.json')['controllers']

native = load_json(base/'native-groups.json')
assert native['studio_sha256'].lower() == '902b9a237337b17a64514bdb0d857b460ece4fb6a57c658375dd32c5fa504c45'
assert native['timeline_sha256'].lower() == '9ffed4302261c96f287396244db6d59797076c66ce605a0da14aa3b0d6666c55'
models = load_json(game/'inventory/timeline_live_models.json')
assert models['session'] == fkindex['session']
known = Counter((m['owner'],m['id']) for m in models['models'])
verified = set(fkindex['verified_paths'])
fk, ik, secondary = {}, {}, {}
for c in controllers:
    bone = re.sub(r'\[\d+\]', '', c['bone_id'])
    group = c['group']
    if c['id'].startswith('ik:'):
        path = re.sub(r'\[\d+\]$', '', c['base_object_path'].split('/')[-1]) + '(work)'
        assert path not in ik
        ik[path] = c
    elif '/p_cf_body_bone/' in bone:
        path = 'BodyTop/p_cf_body_bone/' + bone.split('/p_cf_body_bone/',1)[1]
        if c['bone_id'] in verified:
            assert path not in fk
            fk[path] = c
        elif group['name'] in ('Hair','Breast','Skirt'):
            secondary[path] = c
assert len(fk) == len(verified) == 54 and len(ik) == 13

def crc(path):
    return zlib.crc32(path.split('p_cf_body_bone/',1)[1].encode('utf8'))

def write_json(filename, value):
    with (base/filename).open('w',encoding='utf8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write('\n')

def write_csv(filename, rows):
    with (base/filename).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

@functools.lru_cache(maxsize=65536)
def single(text):
    try:
        return struct.unpack('f',struct.pack('f',float(text)))[0]
    except (ValueError,TypeError,OverflowError):
        return math.nan

def curve_nodes(key):
    return tuple(tuple(single(node.get(k)) for k in ('time','value','inTangent','outTangent'))
                 for node in key.findall('curveKeyframe'))

@functools.lru_cache(maxsize=32768)
def curve_kind(nodes):
    if not nodes:
        return 'default_linear'
    if any(not (math.isfinite(t) and math.isfinite(y)) or math.isnan(a) or math.isnan(b) for t,y,a,b in nodes):
        return 'invalid'
    if any(b[0] <= a[0] for a,b in zip(nodes,nodes[1:])):
        return 'unordered_or_duplicate'
    if any(math.isinf(a) or math.isinf(b) for t,y,a,b in nodes):
        return 'infinite_tangent'
    if len(nodes)==2 and nodes[0][:2]==(0,0) and nodes[1][:2]==(1,1):
        slopes=nodes[0][3],nodes[1][2]
        if slopes==(1,1):
            return 'linear'
        if slopes==(0,0):
            return 'smoothstep'
        return 'two_node_custom'
    if len(nodes)>2:
        return 'multi_node'
    return 'other'

def evaluate(nodes,x):
    """Finite, ordered, unweighted Hermite curve for offline comparison only."""
    if not nodes:
        return x
    if curve_kind(nodes) in ('invalid','unordered_or_duplicate','infinite_tangent'):
        raise ValueError('nonstandard curve')
    if x<=nodes[0][0]:
        return nodes[0][1]
    for (t0,y0,_,m0),(t1,y1,m1,_) in zip(nodes,nodes[1:]):
        if x<=t1:
            span=t1-t0
            u=(x-t0)/span
            return ((2*u-3)*u*u+1)*y0 + ((u-2)*u+1)*u*span*m0 + (3-2*u)*u*u*y1 + (u-1)*u*u*span*m1
    return nodes[-1][1]

def describe_target(track,binding):
    if track.get('objectIndex') is None:
        return 'global',None,None
    if binding['Index'] is None:
        return 'unresolved',None,None
    if binding['Kind']!=0:
        return 'other_object',None,None
    if track.get('owner')=='KKPE' and track.get('id') in pose_models:
        path=track.get('parameter')
        if path in fk:
            return 'kkpe_verified_path',path.split('/')[-1],None
        return 'kkpe_other_path',None,None
    if track.get('owner')!='Timeline' or track.get('id') not in guide_models:
        return 'character_other',None,None
    path=track.get('guideObjectPath')
    if path=='':
        return 'root_path',None,None
    if path in fk or path in secondary:
        c = fk.get(path) or secondary[path]
        mask=c['group']['value']
        gate=binding['FK'] and any(flag and part&mask for flag,part in zip(binding['ActiveFK'],native['fk_parts']))
        return ('fk_verified' if path in fk else 'secondary_'+c['group']['name']),path.split('/')[-1],gate
    if path in ik:
        c=ik[path]
        mask=c['group']['value']
        gate=binding['IK'] and any(flag and (1<<i)&mask for i,flag in enumerate(binding['ActiveIK']))
        return 'ik_work',path,gate
    if path in {p+'/Look At Target' for p in fk if p.endswith('/cf_j_head')}:
        return 'look_at_path','Look At Target',None
    return 'unmatched_guide',None,None

guide_models={'guideObjectRot': 'XYZW','guideObjectPos':'XYZ','guideObjectScale':'XYZ'}

pose_models={'bonePos':'XYZ','boneRot':'XYZW','boneScale':'XYZ'}
components={**guide_models,**pose_models}

def read_value(key,model):
    return tuple(single(key.get('value'+name)) for name in components[model])

def angular_distance(a,b):
    dot=sum(x*y for x,y in zip(a,b))/(math.hypot(*a)*math.hypot(*b))
    return 2*math.degrees(math.acos(min(1,abs(dot))))

def inspect_track(row,number,track,binding,duration_raw,counts,curves,intervals):
    duration=single(duration_raw)
    owner,model=track.get('owner'),track.get('id')
    scope,joint,gate=describe_target(track,binding)
    enabled=track.get('enabled') in ('1','true')
    counts['missing_enabled'] += int('enabled' not in track.attrib)
    counts['unrecognized_enabled'] += int(track.get('enabled') not in ('true','false','1','0'))
    assert binding['Disabled']==(track.get('enabled') in ('false','0'))
    keys=track.findall('keyframe')
    n=len(keys)
    assert binding['Keys']==n
    counts['extra_track_children']+=len(track)-n
    counts['tracks']+=1
    counts['keys']+=n
    counts['enabled_tracks']+=enabled
    counts['empty_tracks']+=n==0
    counts['one_key_tracks']+=n==1
    counts['over_preview_limit']+=n>256
    counts['keys_beyond_256']+=max(0,n-256)
    counts['unlisted_owner_id']+=(owner,model) not in known
    counts['object_refs']+='objectIndex' in track.attrib
    counts['unresolved_refs']+=scope=='unresolved'
    times=[single(k.get('time')) for k in keys]
    finite=[x for x in times if math.isfinite(x)]
    unique=sorted(set(finite))
    duplicates=len(finite)-len(unique)
    counts['nonfinite_or_missing_time']+=n-len(finite)
    counts['duplicate_float32_times']+=duplicates
    counts['unsorted_tracks']+=any(a>b for a,b in zip(times,times[1:]))
    counts['negative_time']+=sum(t<0 for t in times)
    outside=sum(t>duration for t in times)
    counts['past_duration_f32']+=outside
    counts['past_duration_tracks']+=outside>0
    raw_times = [float(k.get('time')) for k in keys if math.isfinite(single(k.get('time')))]
    preview = [x for x in raw_times if x>=0][:256]
    assert len(preview)==binding['Preview']
    counts['omitted_before_plot']+=n-len(preview)
    counts['omitted_by_duration_filter']+=sum(x>duration_raw for x in preview) if duration_raw>0 else 0
    counts['min_dt_lt_1e_5_tracks']+=any(b-a<1e-5 for a,b in zip(unique,unique[1:]))
    deltas=[b-a for a,b in zip(unique,unique[1:])]
    intervals.extend(deltas)
    kinds=Counter()
    nodes_total=0
    for key in keys:
        nodes=curve_nodes(key)
        nodes_total+=len(nodes)
        kinds[curve_kind(nodes)]+=1
        counts['node_outside_unit_value']+=any(y<0 or y>1 for _,y,_,_ in nodes)
        counts['node_outside_unit_time']+=any(t<0 or t>1 for t,_,_,_ in nodes)
    curves.update(kinds)
    counts['curve_nodes']+=nodes_total
    change=None
    max_delta=None
    sign_changes=0
    valid_time=n==len(unique)
    if (owner=='Timeline' and model in guide_models) or (owner=='KKPE' and model in pose_models):
        prefix='kkpe_' if owner=='KKPE' else ''
        values=[read_value(key,model) for key in keys]
        valid=all(math.isfinite(v) for vals in values for v in vals)
        counts[prefix+'invalid_value_tracks']+=not valid
        if model in ('guideObjectRot','boneRot'):
            counts[prefix+'quaternion_keys']+=n
            invalid=sum(not math.isclose(sum(v*v for v in q),1,rel_tol=0,abs_tol=1e-4) for q in values)
            counts[prefix+'nonunit_quaternions']+=invalid
            valid=valid and not invalid
        if valid and valid_time and n>1:
            ordered=[v for _,v in sorted(zip(times,values))]
            pairs=list(zip(ordered,ordered[1:]))
            if model in ('guideObjectRot','boneRot'):
                max_delta=max(angular_distance(a,b) for a,b in pairs)
                sign_changes=sum(sum(x*y for x,y in zip(a,b))<0 for a,b in pairs)
                counts[prefix+'adjacent_negative_dot']+=sign_changes
                change=max_delta>0.01
            else:
                max_delta=max(math.dist(a,b) for a,b in pairs)
                change=max_delta>1e-5
    return dict(scene=row['Code'],track=number,owner=owner,model=model,enabled=enabled,
                model_matches=known[owner,model],object_index=track.get('objectIndex'),tree_index=binding['Index'],
                dict_key=binding['DictKey'] if binding['Index'] is not None else None,kind=binding['Kind'],
                scope=scope,joint=joint,gate=gate,fk=binding['FK'] if binding['Kind']==0 else None,
                ik=binding['IK'] if binding['Kind']==0 else None,keys=n,preview=binding['Preview'],
                first_s=unique[0] if unique else None,last_s=unique[-1] if unique else None,
                past_duration=outside,duplicate_time=duplicates,curve_nodes=nodes_total,
                linear=kinds['linear']+kinds['default_linear'],smooth=kinds['smoothstep'],
                custom=kinds['two_node_custom']+kinds['multi_node'],infinite=kinds['infinite_tangent'],
                max_step=max_delta,changing=change,negative_dot=sign_changes)

def main():
    scenes,rows,intervals=[],[],[]
    totals,curves=Counter(),Counter()
    model_counts=defaultdict(Counter)
    seen={}
    for row in index:
        stats=Counter()
        root_attrs={}
        repeated=None
        if row['Status'] in ('tracks','empty_timeline'):
            xml=ET.fromstring(raw_xml(row))
            root_attrs=xml.attrib
            tracks=list(xml.iter('interpolable'))
            assert len(tracks)==row['Tracks']
            if tracks:
                repeated=seen.get(row['XMLHash'])
                seen.setdefault(row['XMLHash'],row['Code'])
            for i,track in enumerate(tracks):
                record=inspect_track(row,i,track,row['Bindings'][i],float(xml.get('duration')),stats,curves,intervals)
                rows.append(record)
                model_counts[record['owner'],record['model']].update(
                    tracks=1,keys=record['keys'],enabled=int(record['enabled']),character=int(record['kind']==0))
                if record['scope']=='fk_verified' and record['model']=='guideObjectRot' and record['changing'] and record['enabled']:
                    stats['moving_fk']+=1
                    stats['gated_moving_fk']+=int(record['gate'])
                if record['scope']=='ik_work' and record['changing'] and record['enabled']:
                    stats['moving_ik']+=1
                    stats['gated_moving_ik']+=int(record['gate'])
            assert stats['keys']==row['Keys']
            totals.update(stats)
        scenes.append(dict(scene=row['Code'],bytes=row['Size'],above_limit=row['AboveDesktopLimit'],
                           status=row['Status'],version=row['Version'],same_xml_as=repeated,
                           duration=root_attrs.get('duration'),blockLength=root_attrs.get('blockLength'),
                           divisions=root_attrs.get('divisions'),timeScale=root_attrs.get('timeScale'),
                           objects=row['Objects'] if row['Status']=='tracks' and not row['TreeError'] else None,
                           characters=row['Characters'] if row['Status']=='tracks' and not row['TreeError'] else None,
                           tracks=row['Tracks'],keys=row['Keys'],curves=stats['curve_nodes'],
                           past_end=stats['past_duration_f32'],long_tracks=stats['over_preview_limit'],
                           omitted_before_plot=stats['omitted_before_plot'],
                           omitted_by_duration_filter=stats['omitted_by_duration_filter'],
                           silent_omissions=stats['omitted_by_duration_filter'] if not stats['omitted_before_plot'] else 0,
                           moving_fk=stats['moving_fk'],gated_moving_fk=stats['gated_moving_fk'],
                           moving_ik=stats['moving_ik'],gated_moving_ik=stats['gated_moving_ik'],
                           full_identical=row['FullEqual'] if row['Tracks'] else None,
                           selected_track=row['ExportTrack'] if row['Tracks'] else None,
                           selected_identical=row['TrackEqual'] if row['Tracks'] else None))
    intervals.sort()
    def analyze_scope(scope):
        result=defaultdict(Counter)
        for r in rows:
            if scope!=r['scope']:
                continue
            result[r['model']].update(tracks=1,enabled=int(r['enabled']),keys=r['keys'],
                moving=int(r['enabled'] and r['changing']==True),
                gated_moving=int(r['enabled'] and r['changing']==True and r['gate']==True))
        if scope.startswith(('kkpe','root','look_at','unmatched')):
            for model in result.values():
                del model['gated_moving']
        return dict(result)
    scopes=Counter(r['scope'] for r in rows)
    summary=dict(status=Counter(r['status'] for r in scenes),unique_nonempty_xml=len(seen),
                 totals=totals,curves=curves,targets=scopes,
                 controllers={s:analyze_scope(s) for s in scopes if s.startswith(('fk','ik','secondary','root','look_at','unmatched','kkpe'))},
                 intervals_s=dict(count=len(intervals),minimum=intervals[0],median=statistics.median(intervals),
                    p95=intervals[int(len(intervals)*.95)],maximum=intervals[-1]),
                 scenes_with={f:sum(r[f]>0 for r in scenes) for f in ['long_tracks','past_end','silent_omissions','moving_fk','gated_moving_fk','moving_ik','gated_moving_ik']})
    assert sum(curves.values())==totals['keys']
    write_csv('scenes.csv',scenes)
    write_csv('tracks.csv',rows)
    write_csv('models.csv',[dict(owner=k[0],model=k[1],registered_count=known[k],**v)
        for k,v in sorted(model_counts.items(),key=lambda it:-it[1]['tracks'])])
    candidates=[r for r in rows if r['gate'] and r['enabled'] and r['changing']]
    controls=[]
    for kind,table in (('FK',fk),('IK',ik)):
        for path,c in table.items():
            joint=path.split('/')[-1]
            matching=[r for r in rows if r['joint']==joint and r['scope'] in ('fk_verified','ik_work')]
            pose=[r for r in rows if r['joint']==joint and r['scope']=='kkpe_verified_path']
            moving=[r for r in candidates if r['joint']==joint]
            controls.append(dict(type=kind,joint=joint,mask=c['group']['value'],tracks=len(matching),
                    keys=sum(r['keys'] for r in matching),changing_pos=sum(r['model']=='guideObjectPos' for r in moving),
                    changing_rot=sum(r['model']=='guideObjectRot' for r in moving),
                    cards=len({r['scene'] for r in moving}),kkpe_tracks=len(pose),
                    kkpe_enabled_changing=sum(1 for r in pose if r['changing'] and r['enabled']),relative_path=path))
    write_csv('control-coverage.csv',controls)
    arm_models={('cf_t_shoulder_R(work)','guideObjectPos'):'shoulder_pos',
                ('cf_t_elbo_R(work)','guideObjectPos'):'elbow_pos',
                ('cf_t_hand_R(work)','guideObjectPos'):'hand_pos',
                ('cf_t_hand_R(work)','guideObjectRot'):'hand_rot'}
    arm=defaultdict(lambda:defaultdict(list))
    for r in candidates:
        channel=arm_models.get((r['joint'],r['model']))
        if channel and r['scope']=='ik_work':
            arm[r['scene'],r['object_index']][channel].append(r)
    complete=[]
    for (code,obj),component in arm.items():
        if set(component)!=set(arm_models.values()):
            continue
        channels=[r for rs in component.values() for r in rs]
        pe=[r for r in rows if r['scene']==code and r['object_index']==obj
            and r['scope']=='kkpe_verified_path' and r['enabled'] and r['changing']]
        complete.append(dict(scene=code,object_index=obj,dict_key=channels[0]['dict_key'],
            **{label:'|'.join(str(r['track']) for r in component[label]) for label in arm_models.values()},
            common_start=max(r['first_s'] for r in channels),common_end=min(r['last_s'] for r in channels),
            past_duration=sum(r['past_duration'] for r in channels),
            infinite_tangent_keys=sum(r['infinite'] for r in channels),
            kkpe_body_tracks='|'.join(str(r['track']) for r in pe)))
    if complete:
        write_csv('right-arm-cases.csv',complete)
    write_json('summary.json',summary)
    write_json('control-paths.json',dict(
        fk=[dict(path=p,mask=c['group']['value'],crc32=crc(p)) for p,c in fk.items()],
        ik=[dict(path=p,mask=c['group']['value'],rotation_enabled=c['parameters']['rotation_control_enabled'],
                 base_name=c['base_object_path'].split('/')[-1]) for p,c in ik.items()]))
    print(json.dumps(summary,indent=2))

if __name__=='__main__':
    main()
