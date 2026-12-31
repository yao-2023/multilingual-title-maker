# 下一轮实战准备清单（开工前要用户提供的材料）

新一轮「制作多语言标题字」开工前，请用户把下面这些给齐。**每一样都用本轮的新材料**：不要复用旧项目（年终数据 KV / `examples/annual-review-2026` / `cache/`）的 PSD、Mivo 生成图、翻译或 Figma 节点。

## 必须提供

| # | 材料 | 具体要什么 | 用来做什么 / 注意 |
|---|---|---|---|
| 1 | **新 PSD** | 本次的简中标题字 PSD 源文件（完整画布，不是截图/导出图）；给出文件路径或直接放进任务目录 | 拆 CN 主标题、装饰层、副标题底、外发光参数。只读源文件；不复用旧 PSD，也不要旧 Mivo 结果 |
| 2 | **多语言翻译** | 按语言给出：主标题、副标题、活动时间、日期（本次实际有的字段）；建议表格或文档，标明语言代码（CN/TC/EN/KR/ES/PT/JP/FR/DE/TH/RU/ID 或本轮实际语言列表） | 生成 11 语言主标题提示词 + 副标题/活动时间/日期可编辑文字；需人工逐字核对，尤其变音符、泰文分词、日韩汉字 |
| 3 | **授权的 Figma 链接** | 文件链接 + 具体页面/节点链接（例如 `https://www.figma.com/design/<fileKey>/...?node-id=<page>`），并明确「可以写哪些页面/节点」 | 只写当次明确授权的页面/节点；**没有授权链接就不写 Figma**，默认只读。不要给旧任务节点 ID 当授权 |
| 4 | **画框尺寸** | 简中 frame 尺寸（例：592×348）和主标题区尺寸/位置（例：592×159.31 @ y=108.55）；没有的话说明由 PSD 哪个区域换算 | 写进 `deliverable-spec.json`（`frame` / `assetCanvas` / `titleRegion`），12 语言同尺寸 |
| 5 | **语言列表** | 本轮要交付哪些语言、顺序如何；默认 12 语言 CN/TC/EN/KR/ES/PT/JP/FR/DE/TH/RU/ID | 决定 Mivo 生成范围与组件母版变体 |

## 建议一并确认（避免返工）

| # | 材料 / 信息 | 说明 |
|---|---|---|
| 6 | **外发光参数**（或让脚本从 PSD 读） | PSD OuterGlow 的 size / choke / opacity / color；本轮按 `references/deliverable-spec.md` 换算 Figma 投影（spread 固定 0、勾选「显示在透明区域后面」）。若本轮 PSD 没有外发光，请说明；CN 源图自带发光与否也请确认 |
| 7 | **字体要求** | 副标题/活动时间/日期用 Noto Sans 系列（按语种 SC/TC/JP/KR/Thai 等）还是指定字体；缺失时的 fallback 偏好 |
| 8 | **任务级负向约束** | 本轮不要出现的东西（例：不要额外棕色描边、不要加背景、不要加装饰）；只写进本轮配置，不改通用模板 |
| 9 | **主标题是否要求可改字** | 默认 Mivo 主标题是位图，不可编辑；只有副标题/活动时间/日期是 Figma 可编辑 TEXT。要改字请提前说，方案不同 |
| 10 | **参考图 / 旧稿（可选）** | 如需对照简中观感，可给简中参考截图或旧稿；只读参考，不作为可复用素材写进新稿 |
| 11 | **拆层说明（可选）** | PSD 里装饰层（线谱、音符星点、顶部声波等）的图层路径或名称，或让 `inspect_psd.py` 先找；副标题底、日期底是否存在 |
| 12 | **主标题宽度上限 / 分行偏好（可选）** | 默认主标题硬上限 2400px（frame 坐标）、单行宽 > 2040px 按语义改两行；本轮若有不同上限或指定断点，一并给出（写进 `deliverable-spec.json` 的 `maxTitleWidth` / `lineBreak`） |

## 明确不要复用的东西

- `examples/annual-review-2026/` 里的 PSD 中间产物、装饰图、Mivo 主标题、预览、`manifest.json`、`deliverable-spec.json`
- `cache/annual-review-2026/` 下的任何缓存（PSD 解析、参考图、截图、Mivo 原图）
- 旧 Figma 组件母版 `4025:15`、旧页面 `2789:2` 等任务节点 ID（只读参考，不作为本轮授权或写入目标）
- 旧任务的外发光数值（`#FEFDD9` / 79% / 半径 2.5）——每轮按当前 PSD OuterGlow 重新换算

## 开工前核对（用户给齐后逐项打勾）

- [ ] 新 PSD 已拿到，且确认不是旧项目文件
- [ ] 翻译覆盖所有字段与语言，已标明语言代码
- [ ] Figma 授权链接明确到文件 + 页面/节点，且用户当次明确同意写入
- [ ] frame 尺寸 / 主标题区尺寸已确认（或给出换算依据）
- [ ] 语言列表与顺序已确认
- [ ] 外发光参数 / 字体 / 任务级负向约束 / 主标题是否可编辑 已确认
- [ ] 主标题宽度上限 / 分行偏好已确认（默认 2400 / 2040）
- [ ] 已按 `references/cn-title-style-analysis.md` 分析本轮简中字形，`mivo.styleNotes` / `mivo.negatives` 已写入 `deliverable-spec.json`（未沿用上一轮字形词）
- [ ] 已在独立任务目录开工，不覆盖源 PSD；中间产物与输出不写进 skill 目录

## 下一轮可做的优化（2026-12-31 复核遗留建议，非阻断）

- `compose_frames.py`：`boxWidth` 比 `maxWidth` 小时，折行宽度仍用 `maxWidth`；可改为优先用 `boxWidth` 并补用例。
- `mivo_prompt_builder.py`：支持从 `deliverable-spec.json` 的 `lineBreak` 自动读断点（目前只读 `--line-break`）；`mivo` 块非 dict 时给出友好报错。
- `validate_outputs.py`：`maxTitleWidth` 用 `is None` 判断（显式写 0 不应回落 2400）。
- `figma_build_component_set.py`：生成的 JS 里 `hexToRgb` 对 8 位/非法 hex 加兜底；dry-run 测试再断言回退后字体加载与写入用同一对 family/style。
- `examples/annual-review-2026/RETROSPECTIVE.md` 里的旧计数（pitfalls 1–15 / 18 项测试）可在下次归档时对齐。
