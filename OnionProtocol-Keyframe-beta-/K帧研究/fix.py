from pathlib import Path
import difflib

folder = Path(__file__).resolve().parent
src = folder.parents[1] / "OnionProtocol-Keyframe-beta-(src)"
path = 'internal/desktop/scene_timeline.go'
original = (src / path).read_text(encoding="utf-8")
before = "if len(opened) > 0 && depth == opened[len(opened)-1].depth+1 {"
after = 'if token.Name.Local == "keyframe" && len(opened) > 0 && depth == opened[len(opened)-1].depth+1 {'
old = 'if len(row.Times) < scenePreviewKeyframes && token.Name.Local == "keyframe" {'
assert original.count(before) == 1 and original.count(old) == 1
fixed = original.replace(before, after).replace(old, 'if len(row.Times) < scenePreviewKeyframes {')
with (folder / 'scene_timeline_keyframes.go').open('w',encoding='utf-8',newline='\n') as out:
    out.write(fixed)
diff = difflib.unified_diff(original.splitlines(True), fixed.splitlines(True), 'a/'+path, 'b/'+path)
with (folder / 'keyframe-count.patch').open('w',encoding='utf-8',newline='\n') as out:
    out.writelines(diff)

path='frontend/scene.js'
original=(src/path).read_text(encoding='utf-8')
old='canExport && (data.interpolable_count > rows.length || rows.some('
assert original.count(old)==1
fixed=original.replace(old,'canExport && (last > scale || data.interpolable_count > rows.length || rows.some(')
with (folder / 'scene-preview.js').open('w',encoding='utf-8',newline='\n') as out:
    out.write(fixed)
diff=difflib.unified_diff(original.splitlines(True),fixed.splitlines(True),'a/'+path,'b/'+path)
with (folder / 'preview-notice.patch').open('w',encoding='utf-8',newline='\n') as out:
    out.writelines(diff)
