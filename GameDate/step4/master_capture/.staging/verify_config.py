import hashlib, itertools, re
from pathlib import Path
p = Path(r"E:\H\Koikatu\BepInEx\config\RuntimeUnityEditor.cfg")
b = p.read_bytes()
targets = {'dd873d932889c13de4a4be72689640d7a3fc633f1a4b3656c3d20864e6dacbaa', '89369717599860f514e89b4210ff33a3529a246382e4b1e7fd11d7c573bf6083'}
candidate_changes = [(m.group(), m.group().split(b'=')[0] + b'= { "x":0, "y":0, "width":0, "height":0 }')
                     for m in re.finditer(rb'^[^\r\n#]+ window size = (?!\{ "x":0, "y":0, "width":0, "height":0 \})[^\r\n]+', b, flags=re.M)]
candidate_changes += [(b'REPL console enabled = true', b'REPL console enabled = false')]
for combination in itertools.product([False, True], repeat=len(candidate_changes)):
    v = b
    for use, (observed, replacement) in zip(combination, candidate_changes):
        if use:
            v = v.replace(observed, replacement)
    digest = hashlib.sha256(v).hexdigest()
    if digest in targets:
        print(digest, [after.decode() for use, (_, after) in zip(combination, candidate_changes) if use])
