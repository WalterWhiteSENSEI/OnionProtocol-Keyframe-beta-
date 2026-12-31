"""python -B 核对工作室环境.py 原版目录 隔离版目录 [--modded 插件对照目录]

只读取所给目录，在脚本旁写环境对照.json。按名称选取图形与人体相关项，
不输出原始日志、配置路径、角色卡名或未筛选的包名。Python 3.10+，仅标准库。
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile


# DLL 文件名与 BepInEx 的插件显示名并非一一对应。
PLUGINS = {
    "KKAPI": "Modding API",
    "ExtensibleSaveFormat": "Extended Save",
    "Sideloader": "Sideloader",
    "Timeline": "Timeline",
    "KkaiSession": "KKAI isolated Studio session",
    "KK_MaterialEditor": "Material Editor",
    "KK_ShaderSwapper": "Shader Swapper",
    "ShaderManagementTool": "ShaderManagementTool",
    "MassShaderEditor.Koikatu": "Mass Shader Editor",
    "KKUTS_TessFix": "KKUTS_TessFix",
    "GraphicsSettings": "Graphics Settings",
    "PostProcessingRuntime": "PostProcessingRuntime",
    "PostProcessingEffect": "PostProcessingEffectsV3",
    "LightManager.Koikatu": "Light Manager",
    "LightSettings.Koikatu": "Light Settings",
    "LightToggler.Koikatu": "Light Toggler",
    "ItemLayerEdit.Koikatu": "Item Layer Edit",
    "KK_StudioCharaLightLinkedToCamera": "Studio Chara Light Linked To Camera",
    "KK_Fix_UnlimitedMapLights": "Unlimited Map Lights",
    "KK_BetterShadowQualitySettings": "BetterShadowQualitySettings",
    "KKABMX": "KKABMX (BonemodX)",
    "KK_AdvIKPlugin": "AdvIKPlugin",
    "KK_FKIK": "FK and IK",
    "KKPE": "KKPE",
    "NodesConstraints": "NodesConstraints",
    "KK_StudioReflectFKFix": "Studio Reflect FK Fix",
    "KK_FKHeightAdjustUI": "FK Height Adjust UI",
    "KK_AmazingNewBoneLogic": "AmazingNewBoneLogic",
    "ModBoneImplantor": "Mod Bone Implantor",
    "KK_DynamicBoneEditor": "Dynamic Bone Editor",
    "KK_DynamicBoneDistributionEditor": "DynamicBoneDistributionEditor",
    "KK_Fix_DynamicBones": "Dynamic Bones Fix",
    "DisableHipDynamicBones": "DisableHipDynamicBones",
    "KK_Colliders": "Colliders",
    "KK_ClothColliders": "Cloth colliders support",
    "KK_ShalltyUtils": "Shallty Utils",
}
CONFIG = {
    "orange.spork.advikplugin.cfg": ["Studio - Auto Resize on Reload", "Studio - Enable Resize on Folder Control"],
    "com.deathweasel.bepinex.shaderswapper.cfg": ["Auto swap to V+ shaders", "Studio-shaders on characters",
                                                 "Normal Shader Mapping", "Tess Shader Mapping"],
    "starstorm.lightsettings.cfg": ["Enable plugin", "Control Map Lights"],
    "com.deathweasel.bepinex.materialeditor.cfg": ["Renderers Panel Open", "Materials Panel Open"],
    "org.bepinex.plugins.PostProcessingEffectsV3.cfg": [],
    "KKABMX.Core.cfg": [],
    "com.joan6694.illusionplugins.nodesconstraints.cfg": [],
}
ME_PACK = "Sideloader Modpack - KK_MaterialEditor"
MAPPINGS = ("az_standard_gt5_normal+tess", "az_standard_lt5_normal+tess", "plus_normal",
            "plus_tess", "uss_normal", "uts_normal", "uts_tess")
MAP_FILES = {f"shader_swapper_{name}.xml" for name in MAPPINGS}
FAMILIES = {"Az.Shader.Standard", "Az.Shader.Unlit", "KKUTS", "KKUSS", "xukmi.Shaders.VanillaPlus",
            "nashi.IBL", "liquid.shader", "HarvexARC.ShaderPack"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def log_snapshot(root):
    for name in ("output_log.txt", "CharaStudio_Data/output_log.txt", "BepInEx/LogOutput.log"):
        path = root / name
        if not path.is_file():
            continue
        raw = path.read_bytes()
        log = raw.decode("utf-8-sig", errors="replace")
        header = re.search(r"BepInEx ([\d.]+) - CharaStudio\b", log)
        if not header:
            continue
        unity = re.search(r"Initialize engine version: ([\w.]+)", log)
        plan = re.search(r"\] (\d+) plugins to load", log)
        entries = re.findall(r"^\[Info\s*:\s*BepInEx\] Loading \[(.+?) ([\d.]+)\]", log, re.M)
        mods = re.search(r"Sideloader\] Successfully loaded (\d+) mods out of (\d+) archives", log)
        messages = [s for s in log.splitlines() if ":Material Editor]" in s]
        failures = Counter(s.split("Could not load shader:", 1)[1].strip()
                           for s in messages if "Could not load shader:" in s)
        known = ("HarvexARC/XRay", "Custom/MatCapStockingsFresnel_DoubleNormal_Safe")
        metadata = {}
        for prop in ("Cutoff", "MainTex", "Color"):
            for line in messages:
                if f"Shared default property '{prop}'" in line and "'Az.Shader.Standard' wins." in line:
                    fields = re.search(r"Changed fields: ([A-Za-z, ]+)\.", line)
                    metadata[prop] = {"胜出": "Az.Shader.Standard", "差异字段": fields[1] if fields else None}
        return log, dict(entries), {
            "文件": name, "SHA256": hashlib.sha256(raw).hexdigest(),
            "Unity": unity[1] if unity else None, "BepInEx": header[1],
            "预告插件数": int(plan[1]) if plan else None,
            "Loading记录数": len(re.findall(r"^\[Info\s*:\s*BepInEx\] Loading \[", log, re.M)),
            "Chainloader已完成": "Chainloader startup complete" in log,
            "Sideloader成功数": int(mods[1]) if mods else None,
            "Sideloader扫描包数": int(mods[2]) if mods else None,
            "ME语义元数据冲突行数": sum("conflicting semantic metadata" in s for s in messages),
            "ME部分冲突": metadata, "着色器加载失败行数": sum(failures.values()),
            "失败着色器去重数": len(failures), "已核失败项": {k: failures[k] for k in known if k in failures},
        }
    return "", {}, None


def shader_packs(mods, archives, log):
    # 只读专目录及明确带 shader/matcap 的候选包目录表与 manifest，绝不解包资源。
    me = mods / ME_PACK
    selected = [f for f in archives if f.is_relative_to(me) or re.search("shader|matcap", f.stem, re.I)
                or any(part.lower() in ("shader", "shaders") for part in f.relative_to(mods).parts)]
    # 同一条多版本告警先列选中包，再列跳过包，必须只查后半段的完整相对路径。
    skipped = set()
    for line in log.splitlines():
        if "Sideloader]" in line and ("Skipping archive" in line or "Skipped versions:" in line):
            skipped.update(re.findall(r'"([^"]+\.zipmod)"', line.split("Skipped versions:")[-1]))
    metadata = "\n".join(s for s in log.splitlines() if ":Material Editor]" in s)
    stats = Counter(dict.fromkeys(("其他游戏", "本作候选中日志明确跳过", "含Shader声明的候选包",
                                  "Shader声明", "声明的包内资源路径缺失"), 0))
    families = []
    available = set()
    for path in sorted(selected):
        with ZipFile(path) as z:
            if z.getinfo("manifest.xml").file_size > 4_000_000:
                raise ValueError("候选 manifest 超出本次调查的大小上限")
            manifest = ET.fromstring(z.read("manifest.xml"))
            files = {f.lower() for f in z.namelist()}
        games = {x.text for x in manifest.findall("game") if x.text}
        if games and "Koikatsu" not in games:
            stats["其他游戏"] += 1
            continue
        if str(path.relative_to(mods)) in skipped:
            stats["本作候选中日志明确跳过"] += 1
            continue
        shaders = manifest.findall(".//Shader")
        guid = manifest.findtext("guid")
        bundles = {"abdata/" + s.get("AssetBundle", "").lower() for s in shaders}
        names = {s.get("Name") for s in shaders if s.get("Name")}
        stats["含Shader声明的候选包"] += bool(shaders)
        stats["Shader声明"] += len(shaders)
        stats["声明的包内资源路径缺失"] += len(bundles - files)
        available.update(names)
        if guid in FAMILIES:
            families.append({"guid": guid, "版本": manifest.findtext("version"), "包SHA256": digest(path),
                             "Shader数": len(shaders), "包内对应资源数": len(bundles & files),
                             "资源示例": sorted(bundles & files)[:2],
                             "ME日志引用该标识符": f"'{guid}'" in metadata if log else None})
    return {"ME专目录包数": sum(f.is_relative_to(me) for f in archives), "候选检查包数": len(selected),
            **dict(stats), "候选Shader名称去重数": len(available), "重点包": families}, available


def presets(root, available):
    settings = {}
    for name, keys in CONFIG.items():
        path = root / "BepInEx/config" / name
        if not path.is_file():
            continue
        values = {"SHA256": digest(path)}
        for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            key, _, value = line.partition("=")
            if key.strip() not in keys:
                continue
            value = value.strip()
            if value in ("true", "false"):
                values[key.strip()] = value == "true"
            elif Path(value).name in MAP_FILES:
                values[key.strip()] = Path(value).name
        settings[name] = values
    userdata = root / "UserData"
    maps = {}
    for name in sorted(MAP_FILES):
        path = userdata / "config" / name
        if not path.is_file():
            continue
        tree = ET.parse(path)
        targets = {r.get("Name") for r in tree.findall(".//Rule") if r.get("Name")}
        skin = tree.find("./Mapping[@From='Shader Forge/main_skin']/Rule")
        maps[name] = {"SHA256": digest(path), "映射数": len(tree.findall("./Mapping")),
                      "目标去重数": len(targets), "命中候选声明数": len(targets & available),
                      "皮肤目标": skin.get("Name") if skin is not None else None,
                      "未命中目标": sorted(targets - available)}
    extras = ("UserData/custom/ColorPresets.json", "UserData/MakerCameraPresets/CameraPresets.json",
              "BepInEx/plugins/PostProcessResources.asset")
    return {"相关配置": settings, "ShaderSwapper预设": maps,
            "其他预设与资源": {k: digest(root / k) for k in extras if (root / k).is_file()},
            "ME目录PNG数": len(list((userdata / "MaterialEditor").glob("*.png")))}


def inspect(root):
    if not (root / "CharaStudio.exe").is_file():
        raise ValueError("需提供含 CharaStudio.exe 的工作室根目录")
    log, versions, summary = log_snapshot(root)
    dlls = sorted((root / "BepInEx/plugins").rglob("*.dll"))
    selected = []
    for path in dlls:
        if path.stem not in PLUGINS:
            continue
        name = PLUGINS[path.stem]
        item = {"DLL": path.name, "SHA256": digest(path), "插件": name, "Loading版本": versions.get(name),
                "Unity程序集记录": bool(re.search(r"^Non platform assembly: .*[/\\]" +
                                                 re.escape(path.name) + r"\s", log, re.M | re.I)) if log else None}
        if path.stem == "KK_MaterialEditor":
            item["Studio入口版本"] = versions.get("Material Editor Studio")
        selected.append(item)
    mods = root / "mods"
    archives = list(mods.rglob("*.zipmod"))
    packs, available = shader_packs(mods, archives, log)
    core = ("CharaStudio.exe", "CharaStudio_Data/Managed/Assembly-CSharp.dll", "BepInEx/core/BepInEx.dll")
    return {"基础文件SHA256": {f: digest(root / f) for f in core}, "插件目录DLL数": len(dlls),
            "zipmod数": len(archives), "工作室日志": summary, "重点插件": selected,
            "着色器": packs, **presets(root, available)}


def compare_mods(original, isolated, modded):
    original_plugins = {x["DLL"]: x for x in original["重点插件"]}
    baseline = {x["DLL"] for x in isolated["重点插件"]}
    added = {}
    for item in modded["重点插件"]:
        name = item["DLL"]
        if name in baseline:
            continue
        source = original_plugins.get(name)
        added[name] = {
            "与原版文件一致": item["SHA256"] == source["SHA256"] if source else None,
            "与原版Loading版本一致": item["Loading版本"] == source["Loading版本"]
            if source and source["Loading版本"] and item["Loading版本"] else None,
        }
    packages = {x["包SHA256"] for x in original["着色器"]["重点包"]}
    settings = original["相关配置"]
    return {
        "相对隔离版新增重点插件": added,
        "重点包与原版文件一致": {x["guid"]: x["包SHA256"] in packages for x in modded["着色器"]["重点包"]},
        "相关配置与原版文件一致": {name: values["SHA256"] == settings[name]["SHA256"] if name in settings else None
                                 for name, values in modded["相关配置"].items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("isolated", type=Path)
    parser.add_argument("--modded", type=Path, help="额外核对装入部分插件与 MOD 的对照副本")
    args = parser.parse_args()
    result = {
        "口径": [
            "DLL 数含依赖。Loading 表示进入加载流程，Unity 程序集记录表示引擎读取 DLL，二者均无法确定某场景启用了哪些功能。",
            "仅比较各目录现存的 CharaStudio 日志。磁盘配置和哈希取自本次扫描，历史会话的具体配置须另核。",
            "只读 ME 专目录、Shader 或 Shaders 子目录及文件名含 shader 或 matcap 的 zipmod 清单。候选统计排除其他游戏和日志明确跳过项，未声明游戏的包保留。",
            "预设仅查七种已知 ShaderSwapper 映射和指定资源。名称命中仅表示清单有声明，贴图使用与最终着色器须读取运行时材质。",
        ],
        "原版": inspect(args.original), "隔离版": inspect(args.isolated),
    }
    if args.modded:
        result["插件对照版"] = inspect(args.modded)
        result["插件对照版差异"] = compare_mods(result["原版"], result["隔离版"], result["插件对照版"])
    target = Path(__file__).with_name("环境对照.json")
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
