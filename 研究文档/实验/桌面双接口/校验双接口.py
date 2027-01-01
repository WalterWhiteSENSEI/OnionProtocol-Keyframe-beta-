"""Exercise the compiled stdio entry on local cards without copying names or XML."""
from pathlib import Path
from contextlib import contextmanager
from hashlib import sha256
from xml.parsers import expat
import csv
import json
import os
import re
import subprocess
import threading

here = Path(__file__).resolve().parent
study = here.parent / '关键帧调查'
root = Path(os.environ.get('KKAI_STUDIO_SCENES', r'E:\H\Koikatu\UserData\studio\scene'))
exe = here.parents[2] / 'OnionProtocol-Keyframe-beta-/双接口研究/OnionProtocol.KKAI.exe'
scenes = {r['Code']: r for r in json.loads((study/'场景卡索引.json').read_bytes())}
by_hash = {sha256(p.relative_to(root).as_posix().encode()).hexdigest(): p
           for p in root.rglob('*.png')}
with (study / '轨道明细.csv').open(encoding='utf-8-sig') as f:
    catalog = list(csv.DictReader(f))


def digest(path):
    with path.open('rb') as f:
        digest = sha256()
        for block in iter(lambda: f.read(1024*1024), b''):
            digest.update(block)
        return digest.hexdigest()


def source_xml(path, row):
    with path.open('rb') as f:
        f.seek(row['Offset'])
        raw = f.read(row['Length'])
    assert sha256(raw).hexdigest() == row['XMLHash']
    return raw


def check_draft(raw, draft):
    """Locate original tag offsets independently with Expat and check the whole output."""
    changes = {(c['target']['track'], c['key']): c for c in draft['changes']}
    parser = expat.ParserCreate()
    track = -1
    key = -1
    replacements = []

    def start(tag, attrs):
        nonlocal track, key
        if tag == 'interpolable':
            track += 1
            key = -1
        if tag != 'keyframe':
            return
        key += 1
        if (track, key) not in changes:
            return
        change = changes.pop((track, key))
        assert attrs['time'] == change['time']
        begin = parser.CurrentByteIndex
        end = raw.index(b'>', begin)
        part = raw[begin:end]
        for channel, before, after in zip(change['target']['channels'], change['before'],
                                          change['after'], strict=True):
            assert attrs[channel] == before
            old, new = [f' {channel}="{v}"'.encode() for v in (before, after)]
            assert part.count(old) == 1
            part = part.replace(old, new)
        replacements.append((begin, end, part))

    parser.StartElementHandler = start
    parser.Parse(raw, True)
    assert not changes
    for begin, end, part in reversed(replacements):
        raw = raw[:begin] + part + raw[end:]
    assert sha256(raw).hexdigest() == draft['draftSHA256']
    assert draft['draftSHA256'] != draft['timelineSHA256']
    return raw


@contextmanager
def session(path, record, *, studio=False, tool_count=None):
    proc = subprocess.Popen([str(exe), '--kkai-mcp', str(path)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    timer = threading.Timer(240 if studio else 75, proc.kill)
    timer.start()
    counter = 0

    def rpc(method, params, notify=False):
        nonlocal counter
        msg = dict(jsonrpc='2.0', method=method, params=params)
        if not notify:
            counter += 1
            msg['id'] = counter
        proc.stdin.write((json.dumps(msg) + '\n').encode())
        proc.stdin.flush()
        if notify:
            return
        for raw in proc.stdout:
            value = json.loads(raw)
            if 'id' in value:
                assert value['id'] == counter
                return value
        raise RuntimeError(proc.stderr.read()[:500].decode(errors='replace'))

    def call(name, reject=False, **arguments):
        result = rpc('tools/call', dict(name=name, arguments=arguments))
        if reject:
            assert 'error' in result or result['result'].get('isError'), name
            record['rejections'] += 1
            return
        assert 'error' not in result and not result['result'].get('isError'), str(result)[:360]
        record['successes'] += 1
        return result['result']['structuredContent']

    if studio:
        def cancel():
            rpc('notifications/cancelled', dict(requestId=counter, reason='研究任务取消测试'), True)
        call.cancel = cancel

    try:
        init = rpc('initialize', dict(protocolVersion='2025-11-25', capabilities={},
                                      clientInfo=dict(name='kkai-check', version='1')))
        record['protocol'] = init['result']['protocolVersion']
        rpc('notifications/initialized', {}, True)
        tools = rpc('tools/list', {})['result']['tools']
        record['tools'] = [t['name'] for t in tools]
        assert len(tools) == (tool_count if tool_count is not None else (11 if studio else 9))
        yield call
    finally:
        proc.stdin.close()
        try:
            record['exit'] = proc.wait(timeout=10)
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        assert record['exit'] == 0, proc.stderr.read()[:400]


def edit(track, values):
    return dict(track=track, key=0, values=values)


def validate_arm_card(output=None):
    folder = here.parent / '时间轴实机/双人物卡'
    card = folder / 'arm-card.png'
    xml = (folder / 'arm-scene.xml').read_text(encoding='utf-8-sig').encode()
    assert card.read_bytes().count(xml) == 1
    rec = dict(scene='arm-card', cardSHA256=digest(card), successes=0, rejections=0)
    from xml.etree import ElementTree
    source = ElementTree.fromstring(xml)
    with session(card, rec) as call:
        summary = call('kkai_scene')
        assert summary['timelineSHA256'] == sha256(xml).hexdigest()
        assert (summary['objects'], summary['tracks'], summary['keys'], summary['durationSeconds']) == (2, 2, 66, 1.25)
        rec['summary'] = summary
        tracks = call('kkai_tracks', domain='character')['tracks']
        changes = []
        for track, original in zip(tracks, source, strict=True):
            assert track['parameters']['guideObjectPath'] == original.attrib['guideObjectPath']
            assert track['enabled'] and track['treeIndex'] == 0 and track['model'] == 'guideObjectRot'
            assert track['channels'] == ['valueX', 'valueY', 'valueZ', 'valueW']
            keys = call('kkai_keys', track=track['track'], limit=40)['keys']
            assert len(keys) == 33
            for n, (key, node) in enumerate(zip(keys, original, strict=True)):
                assert key['key'] == n and key['fields'] == node.attrib
                assert key['curve'] == [point.attrib for point in node]
            values = [float(keys[15]['fields'][c]) for c in track['channels']]
            changes.append(dict(track=track['track'], key=16, values=values))
        call('kkai_draft', reject=True, changes=[changes[0], dict(changes[1], values=[0, 0, 0, 0])])
        draft = call('kkai_draft', changes=changes)
        replay = check_draft(xml, draft)
        assert draft['timelineSHA256'] == summary['timelineSHA256']
        assert draft['draftSHA256'] == 'daedf8f9cc3c74f1ebe1f71183b397e3d6ad4a2131c83169d33b8521db5abf54'
        rec['draftSHA256'] = draft['draftSHA256']
        rec['edits'] = changes
    assert rec['cardSHA256'] == digest(card)
    if output is not None:
        with output.open('xb') as stream:
            stream.write(replay)
    rec['sourceUnchanged'] = True
    print('arm-card, 66 keys and curves, 2 edits OK', flush=True)
    return rec


def validate_joint_card():
    """Cross-check tree order against the saved Studio actors, then audit every XML edit."""
    from xml.etree import ElementTree
    folder = here.parents[1] / '实验数据/实机采集/07 联合标定/多人物整场景'
    card = folder / '联合场景.png'
    captured = [json.loads(s) for s in (folder / 'observations.jsonl').read_bytes().splitlines()]
    prepared, = [r for r in captured if r['event'] == 'mixed' and r['stage'] == 'prepared']
    saved, = [r for r in captured if r['event'] == 'persistence_card' and r['stage'] == 'saved']
    data = card.read_bytes()
    assert sha256(data).hexdigest() == saved['sha256'] and data.count(b'<root') == 1
    start = data.index(b'<root')
    xml = data[start:data.index(b'</root>', start) + len(b'</root>')]
    rec = dict(scene='joint-card', cardSHA256=saved['sha256'], successes=0, rejections=0)
    with session(card, rec) as call:
        summary = call('kkai_scene')
        assert summary['timelineSHA256'] == sha256(xml).hexdigest()
        assert (summary['objects'], summary['tracks'], summary['keys']) == (5, 3, 67)
        objects = {o['treeIndex']: o for o in call('kkai_objects')['objects']}
        origin, peer = prepared['actors']
        assert objects[4]['dictKey'] == origin['key'] and objects[0]['dictKey'] == peer['key']
        assert objects[3]['light']['intensity'] == 1.375 and objects[1]['children'] == objects[2]['children'] == 1
        tracks = call('kkai_tracks', domain='character')['tracks']
        assert [t['treeIndex'] for t in tracks] == [0, 4, 4]
        changes = []
        for track, node in zip(tracks, ElementTree.fromstring(xml), strict=True):
            person = peer if track['treeIndex'] == 0 else origin
            path = track['parameters']['guideObjectPath']
            joint, = [j for j in person['joints'] if j['path'] == path]
            original, = [t for t in prepared['tracks'] if t['actor'] == person['key'] and t['guide'] == joint['guide']]
            keys = call('kkai_keys', track=track['track'], limit=40)['keys']
            assert len(keys) == len(original['keys'])
            for item, key in zip(keys, node, strict=True):
                assert item['fields'] == key.attrib and item['curve'] == [point.attrib for point in key]
            if person is origin:
                values = [float(keys[15]['fields'][c]) for c in track['channels']]
                changes.append(dict(track=track['track'], key=16, values=values))
        draft = call('kkai_draft', changes=changes)
        assert len(draft['changes']) == 2 and all(c['target']['treeIndex'] == 4 for c in draft['changes'])
        check_draft(xml, draft)
        assert draft['draftSHA256'] == '65d299276131fdae3037663863c653e3f6517bbbdb8dcc3a11e428cd8a0f7734'
        rec.update(summary=summary, edits=changes, draftSHA256=draft['draftSHA256'], treeIndices=[0, 4, 4])
    assert digest(card) == rec['cardSHA256']
    rec['sourceUnchanged'] = True
    print('joint-card, 67 keys, peer and nested light OK', flush=True)
    return rec


def validate(code, batches):
    row = scenes[code]
    path = by_hash[row['PathHash']]
    before = digest(path)
    xml = source_xml(path, row)
    rec = dict(scene=code, successes=0, rejections=0, drafts=[])
    with session(path, rec) as call:
        summary = call('kkai_scene')
        assert summary['timelineSHA256'] == row['XMLHash']
        assert (summary['objects'], summary['tracks'], summary['keys']) == (
            row['Objects'], row['Tracks'], row['Keys'])
        rec['summary'] = summary
        env = call('kkai_environment')
        rec['cameraSlots'] = len(env['cameras'])
        assert rec['cameraSlots'] == 11 and set(env['lights']) == {'map', 'character'}
        if code == 'S01':
            obj = call('kkai_objects', kind=1, limit=1)['objects'][0]
            move = dict(treeIndex=obj['treeIndex'], operation='copy',
                        position=[obj['position'][0]+0.1, *obj['position'][1:]],
                        rotation=obj['rotation'], scale=obj['scale'])
            layout = call('kkai_layout', placements=[move])
            assert layout['placements'][0]['source'] == obj
            rec['layout'] = layout['mode']
            call('kkai_layout', reject=True, placements=[dict(move, operation='delete')])
            call('kkai_objects', reject=True, offset=-1)
            call('kkai_keys', reject=True, track=-1)
            call('kkai_scene', reject=True, path='unexpected')
            call('kkai_draft', reject=True, changes=[edit(2,[48]),edit(2,[52])])
            call('kkai_draft', reject=True, changes=[edit(2,[48]),edit(0,[0,0,0,0])])
            call('kkai_draft', reject=True, changes=[edit(2,[180])])
            call('kkai_draft', reject=True, changes=[edit(2,[23])])
            assert call('kkai_keys', track=2, limit=1)['keys'][0]['fields']['value']=='23'
        if code == 'S18':
            call('kkai_draft', reject=True, changes=[edit(31,[0,0,0,1])])
            call('kkai_draft', reject=True, changes=[edit(5,[0.5])])
        if code == 'S33':
            assert len(summary['bindingConflictTracks'])==16
            by_target = call('kkai_tracks', domain='light', limit=40)['tracks']
            mismatches = [t for t in by_target if t['owner']=='Timeline' and t['model'].startswith('light')]
            rec['otherTracksOnLightObjects'] = [t['track'] for t in by_target if t not in mismatches]
            assert all(t.get('blocked') for t in mismatches)
            for t in mismatches:
                values = [0,0,0,1] if t['model']=='lightColor' else [1]
                call('kkai_draft', reject=True, changes=[edit(t['track'],values)])
            rec['rejectedLightTracks'] = [t['track'] for t in mismatches]
            assert len(mismatches)==7
            assert not call('kkai_tracks',domain='scene',draftOnly=True)['tracks']
        if code == 'S41':
            for track in (172,173):
                call('kkai_draft', reject=True, changes=[edit(track,[0,0,0,1])])
        if code == 'S34':
            k = call('kkai_keys', track=19, offset=275, limit=1)['keys'][0]
            assert k['key']==275 and k['curve']
            rec['beyondPreview'] = k['key']
        for changes in batches:
            for change in changes:
                sample = call('kkai_keys', track=change['track'], limit=1)
                assert not sample['target'].get('blocked'), sample['target']
            draft = call('kkai_draft', changes=changes)
            assert draft['timelineSHA256']==row['XMLHash']
            check_draft(xml, draft)
            rec['drafts'].append(dict(sha256=draft['draftSHA256'],
                edits=[dict(domain=c['target']['domain'],track=c['target']['track'],
                            model=c['target']['model'], key=c['key'], before=c['before'], after=c['after'])
                       for c in draft['changes']]))
    assert before == digest(path)
    rec['sourceUnchanged'] = True
    print(code, rec['successes'], rec['rejections'], len(batches), 'OK', flush=True)
    return rec


def coverage():
    models = json.loads((here.parents[1]/'实验数据/实机采集/05 运动桥接/inventory/timeline_live_models.json').read_bytes())
    stats = {}
    for name, predicate in {
        'camera': lambda t: t['owner']=='Timeline' and t['model'].startswith('camera'),
        'light': lambda t: t['owner']=='Timeline' and t['model'].startswith('light'),
        'material': lambda t: t['owner']=='MaterialEditor',
        'itemModels': lambda t: t['owner']=='Timeline' and t['model'].startswith('item'),
        'candidateItemTargets': lambda t: t['kind']=='1',
        'verifiedFKRotationPaths': lambda t: t['scope']=='fk_verified' and t['model']=='guideObjectRot',
        'ikTargets': lambda t: t['scope']=='ik_work',
    }.items():
        rows = [t for t in catalog if predicate(t)]
        stats[name] = dict(scenes=len({t['scene'] for t in rows}), tracks=len(rows),
                           enabled=sum(t['enabled']=='True' for t in rows),
                           keys=sum(int(t['keys']) for t in rows))
        if name in ('camera','light','material','itemModels'):
            stats[name]['registered'] = sorted(m['id'] for m in models['models']
                                                if predicate(dict(owner=m['owner'],model=m['id'])))
            stats[name]['observed'] = sorted({t['model'] for t in rows})
    conflicts=[]
    for t in catalog:
        if t['owner']!='Timeline':
            continue
        for prefix,kind in [('char','0'),('light','2'),('item','1')]:
            if t['model'].startswith(prefix) and t['kind']!=kind:
                conflicts.append({k:t[k] for k in ('scene','track','model','kind','object_index','tree_index','dict_key')})
    return dict(registrySession=models['session'], catalog=stats, typeConflicts=conflicts)


if __name__ == '__main__':
    assert __debug__, 'run without -O'
    cases = {
        'S01': [[edit(2,[32])], [edit(50,[1.25]),edit(7,[0.1,0,0]),edit(2,[36])]],
        'S17': [[edit(73,[0.6,0.6,0.6,1])]],
        'S20': [[edit(37,[1])]],
        'S18': [[edit(26,[0,0,0,1]),edit(5,[1]),edit(83,[0,0,0]),edit(1,[40])]],
        'S33': [],
        'S34': [[edit(52,[0.09,0.65,0.06]),edit(57,[0,0,0,1])]],
        'S41': [[edit(40,[0.6,0.7,1,1])]],
        'S63': [[edit(130,[0.75])]],
    }
    from 校验轨道预检 import verify_all
    report=coverage()
    report['exeSHA256']=digest(exe)
    report['tests']=[validate(code,batches) for code,batches in cases.items()]
    report['armCard'] = validate_arm_card()
    report['jointCard'] = validate_joint_card()
    report['preflight'] = verify_all()
    print('preflight, 8 dual-entry cards OK', flush=True)
    (here/'双接口验证.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
