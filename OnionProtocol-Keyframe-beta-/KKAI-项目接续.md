# OnionProtocol 构建和场景研究

项目进度与新对话入口见 [开发协作指南](../agentreadme.md)。[分工与提示词](../docs/并行任务与对话提示词.md) · [Python 全量回归命令](../docs/README.md) · [框架复用评估](KKAI-框架复用评估.md)

## 怎么选版本

构建生成的 `双接口研究/OnionProtocol.KKAI.exe` 供场景卡、MCP 和内置 API 调试。用法、参数和限制见 [双接口与整场景开发](双接口研究/双接口与整场景开发.md)。构建使用 [build.ps1](双接口研究/build.ps1)，程序及实验构建输出放在本目录下。

[上游源码](../OnionProtocol-Keyframe-beta-%28src%29/) 在采集机为独立 Git 仓库，发布树附带完整快照，现有验证版基于 `44621fb4b47f70847d973460b43a5bb2c4a0eaeb`。构建脚本优先使用 `.build-44621fb` 里的便携 Go，其他机器使用 PATH 中的 Go。构建时注意保留 [骨骼字典顺序修正](验证/scene-key-first.patch)、[轨道计数修正](K帧研究/keyframe-count.patch) 和 [预览提示修正](K帧研究/preview-notice.patch)。[旧验证版构建映射](K帧研究/build.json) · [许可和署名](notices/)

## 怎么找轨道

工作室根目录为 `E:\H\Koikatu`，源卡在 `UserData\studio\scene`。用 [逐卡表](K帧研究/scenes.csv) 对照 XML 哈希，再用 [逐轨表](K帧研究/tracks.csv) 查 owner、模型、对象和原始轨号。详细结果见 [K 帧调查](K帧研究/K帧调查与复用报告.md)。

- [右臂候选](K帧研究/right-arm-cases.csv) 中 S30 对象 0 有四条右臂 IK 输入，S34 对象 0 另有 KKPE 修正。逐键计算保留左键曲线，读取完整 XML。界面预览每轨只列 256 个时间。
- S33 有 7 条灯光和 9 条人物轨发生类型冲突，复核入口为 [typeConflicts](双接口研究/verified.json)。重绑要核对实际对象、组开关和完整参数。
- [场景调查](K帧研究/survey.py) · [曲线转换](K帧研究/bridge.py) · [采样核对](K帧研究/check-bridge.mjs) · [头颈回放对照](K帧研究/playback-audit.json)
