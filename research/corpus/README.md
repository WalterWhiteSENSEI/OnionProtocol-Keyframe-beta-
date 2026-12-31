# 语料库

- `raw/`：`scripts/extract_corpus.py` 从 `research/references/` 中的 PDF 按页生成的 JSONL。一行一页；字段为 `source`（相对项目根目录的 PDF 路径）、`page`（从 1 开始的 PDF 物理页码）、`text`（提取文本）。
- `structured/`：将来用于经过校订的概念条目、空间语义和可验证问答样本，目前尚未建立正式协议。

原始语料报告：Buss 19 页，PoseScript 25 页，PoseFix 15 页，Modern Robotics 644 页，总计 703 页。双栏、公式、图表的提取结果可能不完整；页码不必等于教材印刷页码。引用公式时核对原始 PDF。原始文本保留本地，不纳入 Git。

更新原始语料：在项目根目录的 KKAI 环境下执行 `python scripts/extract_corpus.py`。
