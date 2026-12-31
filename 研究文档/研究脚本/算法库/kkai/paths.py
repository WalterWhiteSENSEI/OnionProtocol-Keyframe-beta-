"""研究脚本和回归测试共用的采集、题库与复算目录。"""
from pathlib import Path


EXPERIMENTS = Path(__file__).resolve().parents[3] / "实验数据"
ARCHIVE = EXPERIMENTS / "数据"
RESULTS = EXPERIMENTS.parents[1] / "临时（已归档）" / "复算输出"

# 旧采集包既有按阶段分目录的版本，也有直接解压到 GameDate 的版本。
_CAPTURES = {
    "raw": ("01 骨架与碰撞体", "step1", ""),
    "calibration": ("02 坐标与控制器标定", "step2/calibration", "calibration"),
    "control": ("03 控制器闭环", "step3/calibration_next", "calibration_next"),
    "master": ("04 综合采集", "step4/master_capture", "master_capture"),
    "motion": ("05 运动桥接", "motion_bridge_master"),
}


def capture_path(stage, directory=None):
    """显式目录优先。默认读取随项目归档的批次，兼容独立的旧工作目录。"""
    if directory is not None:
        return Path(directory)
    name, *legacy = _CAPTURES[stage]
    archived = EXPERIMENTS / "实机采集" / name
    if (archived / "manifest.json").is_file():
        return archived
    for relative in legacy:
        path = Path("GameDate") / relative
        if (path / "manifest.json").is_file():
            return path
    return archived


def question_file(directory, arm=None):
    """同一题库同时支持归档中文名和导出工具的原始文件名。"""
    directory = Path(directory)
    if arm is None:
        current, legacy = "标准答案.jsonl", "answer_key.jsonl"
    else:
        current, legacy = f"题目{arm}.jsonl", f"prompts_{arm}.jsonl"
    return directory / current if (directory / current).is_file() else directory / legacy
