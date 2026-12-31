param([string]$GameRoot = 'E:\H\Koikatu')
$ErrorActionPreference = 'Stop'
$managed = Join-Path $GameRoot 'CharaStudio_Data\Managed'
$extensions = Join-Path $GameRoot 'BepInEx'
$null = [Reflection.Assembly]::LoadFrom((Join-Path $extensions 'core\Mono.Cecil.dll'))
$game = Join-Path $managed 'Assembly-CSharp.dll'
$unity = Join-Path $managed 'UnityEngine.dll'
$kkpe = Join-Path $extensions 'plugins\KKPE.dll'
$cloth = Join-Path $extensions 'plugins\KK_ClothColliders.dll'
$colliders = Join-Path $extensions 'plugins\KK_Plugins\KK_Colliders.dll'
$repl = Join-Path $extensions 'plugins\RuntimeUnityEditor\RuntimeUnityEditor.Core.dll'
foreach ($file in $game,$unity,$kkpe,$cloth,$colliders,$repl) {
    $fingerprint = Get-FileHash -Algorithm SHA256 -LiteralPath $file
    '{0} SHA256 {1}' -f (Split-Path -Leaf $file),$fingerprint.Hash
}
function Read-Type($assembly, [string]$typeName, [string]$members, [string]$il) {
    $type = $assembly.MainModule.GetType($typeName)
    if (!$type) { throw "Missing $typeName" }
    ''
    "$($assembly.Name.FullName) | $typeName | base $($type.BaseType)"
    $type.Fields | Where-Object Name -Match $members | ForEach-Object {
        $_.FullName
        if ($_.HasConstant) { "  Constant: $($_.Constant)" }
    }
    $type.Properties | Where-Object Name -Match $members | ForEach-Object FullName
    $type.Methods | Where-Object { $_.Name -match $members -and $_.Name -notmatch '^(get_|set_)' } | ForEach-Object {
        $_.FullName
        if ($il -and $_.Name -match $il -and $_.HasBody) {
            $_.Body.Instructions | ForEach-Object { "  $_" }
        }
    }
}
$g = [Mono.Cecil.AssemblyDefinition]::ReadAssembly($game)
Read-Type $g 'DynamicBoneCollider' 'm_Center|m_Direction|m_Bound|m_Radius|m_Height|Collide|Sphere|Capsule' '^Collide$'
Read-Type $g 'DynamicBoneCollider/Direction' '^[XYZ]$'
Read-Type $g 'DynamicBoneCollider/Bound' '^(Inside|Outside)$'
foreach ($type in 'DynamicBone','DynamicBone_Ver01','DynamicBone_Ver02') {
    Read-Type $g $type 'Colliders|m_Root|UpdateParticles2' 'UpdateParticles2'
}
Read-Type $g 'Studio.Studio' '^GetSelectObjectCtrl$|^dicObjectCtrl$'
Read-Type $g 'Studio.OCIChar' '^(charInfo|listBones|listIKTarget|oiCharInfo|fkCtrl|ikCtrl|finalIK)$'
Read-Type $g 'Studio.OCIChar/BoneInfo' '^(guideObject|boneInfo|boneID|active|boneGroup)$'
Read-Type $g 'Studio.OCIChar/IKInfo' '^(guideObject|targetInfo|baseObject|targetObject|boneObject|active|boneGroup|layer)$'
Read-Type $g 'Studio.OICharInfo' '^(enableFK|enableIK|activeFK|activeIK|ikTarget)$'
Read-Type $g 'Studio.FKCtrl' '^(listBones|LateUpdate)$' 'LateUpdate'
Read-Type $g 'Studio.FKCtrl/TargetInfo' '^(transform|changeAmount|enable|Update)$' 'Update'
Read-Type $g 'Studio.GuideObject' '^(dicKey|transformTarget|changeAmount|parent|nonconnect|CalcPosition|CalcRotation)$' '^Calc'
Read-Type $g 'Studio.ChangeAmount' '^(pos|rot|scale)$'
Read-Type $g 'ChaInfo' '^(objTop|objBodyBone|objHeadBone|animBody|hitBodyCtrlCmp)$'
Read-Type $g 'ChaHitControlComponent' '^(smrHitBust|objList)$'
$u = [Mono.Cecil.AssemblyDefinition]::ReadAssembly($unity)
Read-Type $u 'UnityEngine.SkinnedMeshRenderer' '^(bones|rootBone|sharedMesh)$'
Read-Type $u 'UnityEngine.Mesh' '^bindposes$'
Read-Type $u 'UnityEngine.Matrix4x4' '^MultiplyPoint3x4$' '^MultiplyPoint3x4$'
Read-Type $u 'UnityEngine.Transform' '^(TransformPoint|localToWorldMatrix|localPosition|position|rotation|localRotation|localScale|lossyScale)$'
Read-Type $u 'UnityEngine.Animator' '^(GetBoneTransform|isHuman)$'
Read-Type $u 'UnityEngine.Cloth' '^(capsuleColliders|sphereColliders)$'
Read-Type $u 'UnityEngine.Physics' '^GetIgnoreLayerCollision$'
Read-Type ([Mono.Cecil.AssemblyDefinition]::ReadAssembly($kkpe)) 'HSPE.AMModules.CollidersEditor' '^(SetCollider(Center|Direction|Bound|Radius|Height)|DrawFields|RefreshColliderList)$' '^(SetCollider(Center|Direction|Bound|Radius|Height)|DrawFields|RefreshColliderList)$'
Read-Type ([Mono.Cecil.AssemblyDefinition]::ReadAssembly($cloth)) 'ClothColliders.ClothColliderController' '^Add.*Collider$'
Read-Type ([Mono.Cecil.AssemblyDefinition]::ReadAssembly($colliders)) 'KK_Plugins.Colliders' '^Config(Breast|Floor|Skirt)Colliders$'
Read-Type ([Mono.Cecil.AssemblyDefinition]::ReadAssembly($repl)) 'RuntimeUnityEditor.Core.REPL.REPL' '^runCoroutine$'
''
'Historical CharaStudio session, allowlisted lines only'
$log = Join-Path $GameRoot 'output_log.txt'
if (Test-Path -LiteralPath $log -PathType Leaf) {
    Select-String -LiteralPath $log -Pattern '^Initialize engine version: [\w .()]+$',
      '^\[Message:   BepInEx\] BepInEx [\d.]+ - CharaStudio \([\d/ :AMP]+\)$',
      '^\[Info   :   BepInEx\] Loading \[(Runtime Unity Editor|Modding API|Colliders|Cloth colliders support|KKPE) [\d.]+\]$',
      '^\[Info   :Runtime Unity Editor\] Successfully initialized \d+/\d+ features: [\w, ]+$' |
      ForEach-Object { '{0}: {1}' -f $_.LineNumber,$_.Line }
}

