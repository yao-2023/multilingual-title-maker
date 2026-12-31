---
name: multilingual-title-maker
description: "触发词：制作多语言标题字。当用户消息包含“制作多语言标题字”时必须触发本 Skill：以简中标题字 PSD + 多语言翻译为输入，PhotoCraft 拆层、Mivo（banana3）生成其他 11 种语言主标题，最终在 Figma 里交付 12 语言同尺寸组件母版（主标题 / 装饰 / 副标题 / 副标题底分层，副标题为可编辑 TEXT）。"
---

## ⛔ 最高优先级红线：Figma 未经允许禁止写入

未经用户**在当前请求中明确给出并授权**的 Figma 链接（包含文件 + 页面/节点）时，任何 agent / skill / 测试都**不得写入 Figma**：禁止新建页面，禁止新建/修改/删除组件母版或组件模板（COMPONENT / COMPONENT_SET），禁止改实例、样式、变量，禁止上传或替换图片，禁止删改或移动任何节点，禁止动设计历史/归档/备份。Figma 默认只读；拿不到当次明确授权的链接就先停下来问用户。本条优先级高于任何 skill、流程、测试和“顺手修一下”的冲动。

<!-- FIGMA-REDLINE-2026-12-30 -->


# Multilingual Title Maker

把简中标题字 PSD + 多语言翻译，做成 Figma 里 12 语言同一尺寸的标题组件母版（`COMPONENT_SET`）。

## Explicit Trigger

用户消息包含精确短语 `制作多语言标题字` 时必须触发本 Skill。

- 触发词不是 Figma 授权：只能改当前任务里用户明确指定的页面/节点；其它页面、旧母版、实例只读。
- 只有触发词、没有素材时先收集：新 PSD、翻译文档、目标 Figma 链接、简中 frame 尺寸。

## 开工前必须确认（用户给齐再动手）

1. 简中标题字 PSD（必须是用户本次提供的新 PSD；**不得复用旧项目 PSD 或旧 Mivo 结果**，动手前先问）
2. 多语言翻译：主标题、副标题、活动时间、日期（按实际有则给）
3. 目标 Figma 页面 / 节点链接（授权范围）
4. 简中 frame 尺寸（如 592×348）与主标题区尺寸（如 592×159.31）
5. 语言列表；默认 12 语言：`CN / TC / EN / KR / ES / PT / JP / FR / DE / TH / RU / ID`

## Hard boundaries

- 源 PSD 只读；中间产物、预览、输出写独立任务目录，不覆盖源文件。
- PSD 拆层/导出默认用 **PhotoCraft**，不使用 Photoshop。只有 PhotoCraft 拿不到所需图层效果（如 Stroke effect）时才允许脚本按 PSD 重绘，必须在 manifest 标 `source_kind: "reconstructed"` 并在验收报告写明原因。
- Figma 只写用户明确授权的页面/节点：写前重读节点（旧 ID 可能 stale）；写后跨页 audit；**不把任务特定节点 ID 写进规范**（授权门按当前任务链接判定）。
- **主标题**：CN 从 PSD 拆层；其余 11 种语言由 Mivo 生成，默认模型 `banana3`；Mivo 只负责主标题字（不生成副标题/活动时间/日期）。
- **副标题 / 活动时间 / 日期**：Figma 可编辑 TEXT，字体 Noto Sans（按语种用 Noto Sans SC / TC / JP / KR / Thai 等）；不栅格化。写入前先查字体可用性（`listAvailableFontsAsync`）并记录 fallback。
- **不强制两行**：标题塞不下再放两行，两行塞不下放三行；按语种换行规则断行（TH 分词、JP/KR 语义断点、FR `œ`、DE/ES/PT 变音符）。不要照搬旧 skill 的移动端两行规则。
- 外发光不烘焙进主标题/副标题文字；需要光效时独立成层或用 Figma 效果。
- 装饰独立成层、按**自身 alpha bbox** 紧裁；**不得共用整块全画布透明矩形**；不挖洞，底层必须完整。
- 清晰度：`@2x` 直接从源图层渲染，禁止 1x 放大。
- 交付形态：12 语言同一个 `COMPONENT_SET`（组件母版），变体属性 `语言`，变体名 `语言=CN`…，所有变体同一固定尺寸。
- 可编辑性边界：Mivo 主标题是位图，不是可编辑 TEXT；只有副标题/活动时间/日期是 TEXT。用户要求主标题可改字时要提前确认方案。

## 规范一：坐标与尺寸（三层坐标）

- **源资产画布**：主标题、装饰都从**完整 PSD 画布**按锚点渲染（如 1531×412，锚点 (1191,895)），不从 tight-bbox 裁片再拼、不再缩放。
- **Figma 主标题区**：源 1531×412 → 592×159.31（x=0, y=108.55）。
- **组件 frame**：592×348；12 个变体完全一致。
- **主标题（艺术字）宽度硬上限**：**≤ 2400px**（Figma frame 坐标，即主标题层在 frame 里的落位宽度 `width`），**无论 frame 多宽**（frame 更宽也不放宽）；`deliverable-spec.json` 用 `maxTitleWidth`（默认 2400）记录，`validate_outputs.py` 校验。放不下要先缩字或按规则换行，不能超 2400。注意：主标题若用 `fit: "titleRegion"` 铺满，落位宽度 = titleRegion.width，需保证 titleRegion 本身 ≤ 2400（超了会被校验拦）；用显式 `transform` 摆位时，校验的就是实际落位宽度（本轮真实任务 frame 3840 宽，2400 可达）。
- **主标题分行规则**：单行落位宽度（同一 frame 坐标）> `maxTitleWidth × 0.85`（2400 → **2040px**）时排两行；≤ 阈值保持单行。只在该语言的自然词间断开（不拆词），优先语义完整的分界（名词短语 / 介词短语），两行最短一行 ≥ 全宽 25%；最多两行（两行仍 > 2400 才三行或缩字）。单个词 / 无空格（德语复合词、泰语、日语）不硬断。生成时用 `mivo_prompt_builder.py --line-break "CODE=第一行|第二行"` 传断点（两行必须非空，否则报错），或写进 `deliverable-spec.json` 的 `lineBreak`（如 `{"EN": "Year in|Review"}`）由脚本自动读入，命令行优先覆盖；每语言断点记进 `deliverable-spec.json`。生成后用宽高比粗判是否真的分了两行（单行约 4.6–7，两行约 2.5–4.2），单行宽超阈值就重跑两行版。
- **每语言唯一 transform**：`scale = 主标题区宽 / 源宽`，`offset = (0, 108.55)`（按任务配置）；每个装饰层用**自身 alpha bbox × transform** 得到 Figma 矩形。共享的是 transform，不是矩形。
- 图片矩形宽高比必须与图片宽高比一致（或统一 `scaleMode` 且严格等比），避免 FILL 裁切；源资产四周留 ≥2px 透明 padding 或做边界 alpha 断言。
- 同一语言的多个装饰必须由同一 transform 计算，避免相对偏移。

## 规范二：分层命名（自下而上，跨语言一致）

- `主标题`
- `标题装饰 / <类型>`（如 `标题装饰 / 线谱`、`标题装饰 / 音符星点`、`装饰 / 顶部声波`）
- `副标题 / 底`（有底才建）
- `副标题 / 文字`（TEXT）
- `活动时间`（TEXT + 装饰）
- `日期`（TEXT + 底）
- CN 变体也按同一合同命名（不要保留 `cn主标题 1` 之类旧名/旧层）。

## 规范三：交付合同

开工先写 `deliverable-spec.json`（见 `references/deliverable-spec.md`）：语言列表、COMPONENT_SET 名与变体属性、frame 尺寸、主标题区、图层名/顺序/类型、字体/字号/行高、质检项。写 Figma 前后都按合同校验。

## 规范四：Mivo 生成
**开工先做简中字形分析（每轮必做）**：按 `references/cn-title-style-analysis.md` 的 10 维表观察本轮简中主标题 → 写 `deliverable-spec.json` 的 `mivo.styleNotes` / `mivo.negatives` → 先出 1 张小样对照参考图验证，通过后再铺全语言。**不要沿用上一轮的字形词**（如上一轮的「Q 弹」）。

见 `references/mivo-prompt-template.md`：提示词硬约束（“纹理照抄参考图”等）+ 完整样式参考图（仅关闭 Outer Glow、不裁边）+ 任务级负向约束；生成后必须做 copy / edge / style 校验 + 人工逐字核对。模板里禁止把任务级负向约束（如“不要额外棕色描边”）写死成通用规则。

**字形手感（必写）**：提示词不能只写材质/颜色/描边——必须按参考图写清字形（胖瘦、圆润度、笔画粗细、倾斜、上下跳动节奏），并写「不要退回标准几何体/默认无衬线体」。每个任务的字形词写进 `deliverable-spec.json` 的 `mivo.styleNotes` / `mivo.negatives`，由 `mivo_prompt_builder.py` 自动带入；生成后按「字形手感是否与参考一致」复核，不一致就重跑。

## 规范五：外发光还原（Figma 投影）

主标题外发光不烘焙在图片里（拆层/换行时按旧规则关闭），交付前在 Figma 里用原生 **投影（Drop shadow）** 补回来（Figma 没有独立的「外发光」）：

- 对象：非 CN 变体的 `主标题` 图层（CN 原图自带发光，不动；若某任务的 CN 源图没有发光，用 `--skip-languages` 指定要跳过的语言）。
- 参数（通用换算，按**该任务** PSD 的 OuterGlow 取值，不写死旧项目数值）：
  - 位置 X / Y = `0` / `0`（PSD 发光有偏移时再单独确认）
  - 模糊 = PSD OuterGlow size × 主标题缩放（`scale = titleRegion.width / assetCanvas.width`；例：9 × 592/1531 ≈ 3.5，实测 2.5 更接近简中观感，可在 Figma 面板微调）
  - 扩展 = **0**（PS choke 百分比直接换算成 Figma spread 会让投影按整个矩形铺成亮带；`figma_apply_glow.py` 会直接拒绝非 0 spread）
  - 颜色 / 不透明度 = PSD 外发光（支持 3/6 位 hex，如 `#FEFDD9`；不透明度 0–100%）
  - **必须勾选「显示在透明区域后面」**（`showShadowBehindNode: true`）——不勾会马赛克
- 用 `figma_apply_glow.py` 批量设置，参数与节点记到 `figma-glow.json`，供复核和复用；`figma_audit.py --glow-json` 按同一份参数复核（半径 ±0.3、颜色 ±2/255、不透明度 ±0.02、偏移 ±0.3；`opacity` 写成 `0.79` 或 `79` 都认）。


## 流程（Pipeline）

1. 收集输入 + 确认授权（见上）。
2. `inspect_psd.py` 读 PSD；`extract_title_layers.py` 从完整画布按锚点渲染 CN 主标题、装饰层、副标题底、顶部声波等；记录 `source_kind`。
3. 用 CN 原图对照校验装饰层（`validate_deco_layers.py`：alpha bbox / IoU / 像素差 / 边界 alpha / 行列投影）。
4. Mivo 生成 11 语言主标题（模板 + 参考图）；`check_generated_title.py` 做四边/四角 alpha、safe margin、接缝、颜色统计；人工逐字核对文案；不合格重生成。
5. 用 transform 计算每语言各层矩形；`compose_frames.py` 出本地预览；`validate_outputs.py` 校验。
6. 写 Figma：`figma_build_component_set.py` 一步建 COMPONENT → `combineAsVariants` → 重命名 `语言=XX` → 校验 `variantGroupProperties`；`upload_assets.py` 按 hash 批量上传；副标题写 TEXT（先查字体）。
7. 外发光还原：`figma_apply_glow.py` 给非 CN 变体 `主标题` 加 Figma 投影（`--radius`、`--color`、`--opacity`、`--spread 0`，默认跳过 CN），输出 `figma-glow.json`。
8. 写后复核：`figma_audit.py` 跨页 audit，带 `--glow-json figma-glow.json` 复核外发光参数（DROP_SHADOW、spread=0、showShadowBehindNode=true、半径/颜色/不透明度）；截图（≤1x）用于布局验收，像素核对用 2x 导出/原图资产。
9. 交付预览总览图 + 组件集截图 + 验收报告；`check_report.py --workdir <task>` 把上面各份 JSON 汇总成一页设计师能看懂的中文检查报告（默认写 `<task>/check-report.md`，不写 skill 目录）。

## 校验门（Gate，必须全过）

- 装饰/主标题 CN 对照通过（无缺描边/缺线/切边/移位）
- 标题切边校验通过（四边/四角 alpha=0，安全边距 ≥3–5%）
- 字形手感复核通过（与参考图头对头比：胖瘦、圆润度、笔画粗细、倾斜/上下跳动感一致；不得退化成标准几何体/默认无衬线）
- 背景残留校验通过（主标题背景/字缝必须透明；最大连片奶油色 ≤ 字框 9%；`check_generated_title.py` 的 `background_residue`）
- 命名 / 尺寸 / 合同校验通过
- 组件集变体正确（12 变体、属性 `语言`、同尺寸、无重复组件集）
- 写后跨页 audit 通过（含外发光复核：非 CN 变体主标题为 DROP_SHADOW，spread=0、showShadowBehindNode=true，半径/颜色/透明度符合换算参数）
- 人工文案核对通过（逐字）

## Scripts

脚本清单与接口见 `references/script-inventory.md`（P0 优先）：

- P0（全部已实现）：`inspect_psd.py`、`extract_title_layers.py`、`validate_deco_layers.py`、`check_generated_title.py`、`mivo_prompt_builder.py`、`compose_frames.py`、`validate_outputs.py`、`figma_build_component_set.py`、`figma_apply_glow.py`、`figma_audit.py`
- P1（全部已实现）：`upload_assets.py`、`screenshot.py`、`mivo_batch.py`、`orchestrator.py`
- P2（全部已实现）：`check_fonts.py`、`psd_meta_cache.py`

## References

- `CHANGELOG.md` — 变更记录
- `references/pitfalls.md` — 踩坑日志（按关键词查，不整份加载）
- `references/script-inventory.md` — 脚本清单（P0 / P1 / P2）
- `references/deliverable-spec.md` — 交付合同 `deliverable-spec.json`
- `references/mivo-prompt-template.md` — Mivo 主标题提示词模板
- `references/cn-title-style-analysis.md` — 简中主标题字形分析流程（每轮必做，先于 Mivo 生成）
- `references/next-round-checklist.md` — 下一轮实战开工前要用户提供的材料清单

