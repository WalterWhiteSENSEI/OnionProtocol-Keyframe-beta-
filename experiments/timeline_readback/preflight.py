"""Reconstruct one offline Guide rotation from the existing KKAI capture."""
import csv
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

import numpy as np
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BRIDGE = ROOT / 'GameDate/motion_bridge_master'
sys.path.insert(0, str(ROOT / 'src/python'))

from kkai.game_master import MasterCapture, sha
from kkai.motion_model import GameRig
from kkai.timeline_native import NativeGuideMotion, guide_rotation


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def exit_record(folder, runtime):
    """Separate publication on disk from the receipt written by Studio."""
    summary = read(folder / 'generated/offline_validation.json')
    session = summary['session']
    source = folder / 'capture/sessions' / session / 'snapshots/motion_baseline.json'
    baseline = read(source)
    check(baseline['frame_index'] == summary['frame_index'], 'baseline frame mismatch')
    check(sha(folder / summary['candidate_file']) == summary['candidate_sha256'], 'candidate changed')
    name = f'handoff-{session}.tsv'
    with (folder / 'generated' / name).open(encoding='utf-8-sig', newline='') as stream:
        header, *rows = csv.reader(stream, delimiter='\t')
    check(header[:4] == ['MOTION1', session, 'motion_baseline', sha(source)], 'TSV identity')
    controls = [row for row in rows if row[0] == 'CTRL']
    keys = [row for row in rows if row[0] == 'KEY']
    before = np.array([row[3:] for row in controls], float)
    values = np.array([row[2:] for row in keys], float).reshape(len(keys), len(controls), 3)
    changed = np.any(values != before, axis=(0, 2))
    execution = folder / 'execution'
    receipt = execution / 'candidate_seen.json'
    seen_frame = None
    if receipt.exists():
        seen = read(receipt)
        check(seen['session'] == session and seen['file'] == name, 'receipt mismatch')
        seen_frame = seen['frame_index']
    feedback = execution / 'feedback.jsonl'
    return {
        'directory': folder.relative_to(ROOT).as_posix(),
        'session': session, 'pid': read(runtime)['process_id'],
        'baseline_frame': baseline['frame_index'], 'tsv_controls': len(controls),
        'changed_controls': [row[1] for row, active in zip(controls, changed) if active],
        'tsv_times': len(keys), 'candidate_seen_frame': seen_frame,
        'preflight_snapshot_saved': (execution / 'snapshots/v02_raw_fk_before.json').exists(),
        'saved_feedback_rows': len(feedback.read_bytes().splitlines()) if feedback.exists() else 0,
        'exit_cause': None,
    }


def right_shoulder(capture, rig):
    key = rig.control_for_landmark('right_shoulder')
    ctrl = rig.frame['controls'][key]
    path = ctrl['bone_id']
    operation, = [op for op in capture.operations if op['controller_id'] == key]
    check(operation['capture_session'] == capture.session and operation['target_success'],
          'no verified FK response in this session')
    check(operation['name'] == 'cf_j_arm00_R' and operation['stable_path'] == path
          and capture.registry[key]['bone_id'] == path, 'shoulder identity mismatch')
    check(operation['baseline_raw_deg'] == ctrl['parameters']['rot'], 'baseline drift')
    group_map = read(ROOT / 'OnionProtocol-Keyframe-beta-/K帧研究/native-groups.json')
    loaded = read(BRIDGE / 'inventory/load_comparison.json')
    timeline, = [m for m in loaded['known_installations']
                 if m['installed_relative_path'].endswith('/Timeline.dll')]
    check(timeline['sha256'].lower() == group_map['timeline_sha256'].lower(), 'Timeline version')
    masks = {g['Name']: g['Constant'] for g in group_map['groups']}
    check(ctrl['group']['value'] == (masks['Body'] | masks['RightArm']), 'FK group mismatch')
    body_index = group_map['fk_parts'].index(masks['Body'])
    check(rig.frame['modes']['studio_fk_groups_raw'][body_index], 'Body FK disabled')
    models = read(BRIDGE / 'inventory/timeline_live_models.json')
    check(models['session'] == capture.session, 'model session mismatch')
    model, = [m for m in models['models'] if m['owner'] == 'Timeline' and m['id'] == 'guideObjectRot']
    check(model['compatible_with_disposable_character'], 'incompatible model')
    return ctrl


def two_keys(rig, ctrl):
    # MotionBridge.cs TimelineWitness uses this local delta. Times are a test choice.
    start = rig.initial.copy()
    x = rig.index[ctrl['id'] + '.x']
    axes = slice(x, x + 3)
    end = start.copy()
    end[axes] += [8, -7, 12]
    duration = 0.5
    motion = NativeGuideMotion(rig, [0.0, duration], [start, end])
    candidate = motion.plan()
    track, = candidate['tracks']
    check(not candidate['executable'] and track['controller_id'] == ctrl['id']
          and track['expected_before_xyz_deg'] == ctrl['parameters']['rot'], 'single-track identity')
    samples = []
    for t in np.linspace(0, duration, 5):
        q = motion.sample(t)
        samples.append({
            'time_s': float(t),
            'local_xyzw': guide_rotation(q[axes]).as_quat().tolist(),
            'right_wrist_kkai_u': rig.pose(q).positions['right_wrist'].tolist(),
        })
    witness = read(BRIDGE / 'execution/timeline_delegate_witness.json')
    check(witness['session'] == rig.capture.session and witness['status'] == 'observed', 'witness')
    errors = []
    for row in witness['results']:
        if row['model'] != track['model_hint']:
            continue
        check(row['parameter_guide_key'] == ctrl['studio_guide_key']
              and row['before_accepted'] and row['after_accepted'], 'Guide mismatch')
        factor = row['factor']
        reference = start[axes] + factor * (end[axes] - start[axes])
        np.testing.assert_allclose(row['raw_linear_xyz'], reference, rtol=0, atol=1e-6)
        predicted = guide_rotation(motion.sample(factor * duration)[axes])
        actual = guide_rotation(row['observed_raw_xyz'])
        local = Rotation.from_quat(row['observed_target']['local_rotation_xyzw'])
        errors.append({
            'factor': factor, 'frame': row['frame_index'],
            'guide_error_deg': float(np.degrees((predicted.inv() * actual).magnitude())),
            'local_error_deg': float(np.degrees((predicted.inv() * local).magnitude())),
        })
    check([r['factor'] for r in errors] == [0.2, 0.4, 0.6, 0.8], 'incomplete rotation witnesses')
    return {
        'scope': 'offline_only', 'executable': False,
        'session': rig.capture.session, 'baseline_frame': rig.frame['frame_index'],
        'group_mask': ctrl['group']['value'], 'guide_key': ctrl['studio_guide_key'],
        'snapshot_sha256': candidate['rig']['snapshot_sha256'],
        'track': track, 'predicted': samples, 'detached_rotation_comparison': errors,
        'max_guide_error_deg': max(r['guide_error_deg'] for r in errors),
        'max_local_error_deg': max(r['local_error_deg'] for r in errors),
    }


def main():
    manifest = read(BRIDGE / 'manifest.json')
    for item in manifest['files']:
        source = BRIDGE / item['path']
        check(source.stat().st_size == item['bytes'] and sha(source) == item['sha256'], str(source))
    capture = MasterCapture(BRIDGE / 'capture')
    hashes = capture.verify_hashes()
    check(capture.session == manifest['session'], 'baseline session')
    rig = GameRig(capture, 'motion_baseline')
    earlier = BRIDGE / 'evidence/attempt-02'
    result = {
        'verified_files': {'package': len(manifest['files']), 'baseline': hashes},
        'exits': [exit_record(earlier, earlier / 'runtime.json'),
                  exit_record(BRIDGE, BRIDGE / 'inventory/runtime.json')],
        'two_key_test': two_keys(rig, right_shoulder(capture, rig)),
        'historical_playback': read(BRIDGE / 'execution/validation.json')['motions'],
        'registered_track': None, 'native_clock_s': None, 'restored_after_playback': None,
    }
    data = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
    with NamedTemporaryFile(mode='w', encoding='utf-8', dir=HERE, delete=False) as stream:
        stream.write(data)
    Path(stream.name).replace(HERE / 'preflight.json')
    print('Offline Guide rotation, max angular error (deg):', result['two_key_test']['max_guide_error_deg'])


if __name__ == '__main__':
    main()
