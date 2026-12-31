# 交付合同 `deliverable-spec.json`

每个任务开工先写 `task/deliverable-spec.json`，后续生成、校验、写 Figma、audit 都以它为准；写前写后都按合同校验。

## 字段

```json
{
  "task": "年终数据 KV",
  "languages": ["CN", "TC", "EN", "KR", "ES", "PT", "JP", "FR", "DE", "TH", "RU", "ID"],
  "componentSet": {
    "name": "年终数据 KV · 标题",
    "variantProperty": "语言",
    "defaultVariant": "CN",
    "description": "《心动小镇》年终数据 KV 多语言标题字（12 语言组件母版）"
  },
  "frame": { "width": 592, "height": 348 },
  "maxTitleWidth": 2400,
  "assetCanvas": { "width": 1531, "height": 412, "anchor": [1191, 895] },
  "titleRegion": { "x": 0, "y": 108.55, "width": 592, "height": 159.31 },
  "layers": [
    { "name": "标题装饰 / 线谱", "type": "image", "z": 0, "source": "psd", "tightAlpha": true },
    { "name": "主标题", "type": "image", "z": 1, "source": "cn-psd | mivo", "tightAlpha": true },
    { "name": "标题装饰 / 音符星点", "type": "image", "z": 2, "source": "psd", "tightAlpha": true },
    { "name": "副标题 / 底", "type": "image", "z": 3, "source": "psd", "optional": true },
    { "name": "副标题 / 文字", "type": "text", "z": 4, "font": "Noto Sans TC", "fontSize": 35.4, "maxLines": 3 },
    { "name": "活动时间", "type": "text", "z": 5 },
    { "name": "日期", "type": "text", "z": 6 }
  ],
  "textRules": {
    "maxLines": 3,
    "wrapPolicy": "单行优先，塞不下再 2 行，2 行塞不下再 3 行；按语种断行规则",
    "fonts": { "CN": "Noto Sans SC", "TC": "Noto Sans TC", "JP": "Noto Sans JP", "KR": "Noto Sans KR", "TH": "Noto Sans Thai" }
  },
  "checks": {
    "decoParity": true,
    "edgeAlphaZero": true,
    "safeMarginPct": 3,
    "componentVariants": true,
    "crossPageAudit": true
  }
}
```

## 规则

- `languages` 默认 12 个；顺序即组件集内变体顺序。
- `frame` 尺寸必须 12 语言完全一致；以用户给的简中 frame 尺寸为准。
- `maxTitleWidth`：主标题（艺术字）宽度硬上限（**Figma frame 坐标**：主标题层在 frame 里的落位宽度 `width`，默认 2400）。**无论 frame 多宽都不放宽**；`validate_outputs.py` 校验每个语言 `主标题` 宽度 ≤ 该值，超出即判失败。主标题用 `fit: "titleRegion"` 铺满时落位宽度 = `titleRegion.width`，所以 titleRegion 本身要 ≤ maxTitleWidth；用显式 `transform` 摆位时校验的是实际落位宽度。**注**：上面示例的 frame 只有 592 宽，2400 上限自然不触发；宽 frame 任务（如本轮真实任务 3840 宽）才实际生效。
- **主标题分行**：单行落位宽度（同一 frame 坐标）> `maxTitleWidth × 0.85`（默认 2400→2040px）时改两行；只在该语言词间断、不拆词、优先语义分界、最短行 ≥ 全宽 25%；最多两行（仍 >2400 再考虑三行/缩字）；单字/无空格不硬断。断点通过 `mivo_prompt_builder.py --line-break CODE=A|B` 写进 Mivo 提示词（必须恰好两段非空），或直接写进 `deliverable-spec.json` 的 `lineBreak`（`{"EN": "Year in|Review"}` 或 `{"EN": ["Year in", "Review"]}`，脚本自动读入，命令行 `--line-break` 优先覆盖）；生成后用宽高比粗判是否真的分两行（单行约 4.6–7，两行约 2.5–4.2）。
- **`mivo` 块（可选，每轮推荐）**：`{"styleNotes": "字形+材质描述", "negatives": ["本轮不要的东西"]}`；`mivo_prompt_builder.py` 会自动带入。字形词须按 `references/cn-title-style-analysis.md` 从本轮简中分析得出，不要复用上一轮。
- `assetCanvas` + `anchor`：源资产坐标（完整 PSD 画布）；`titleRegion`：源映射到 Figma 的主标题区。**三层坐标**（assetCanvas / titleRegion / frame）都在合同里写清，不要混用。
- `layers`：每个语言的实际层按合同命名；可选层（如没有副标题底）要用 `optional` 标出，不凭空造空层。
- 装饰层 `tightAlpha: true`：按自身 alpha bbox 紧裁；同一语言多个装饰共享 transform，不共享矩形。
- `textRules.maxLines` = 3（塞不下才换行）；`fonts` 是建议值，写入前用 `listAvailableFontsAsync` 校验并回填实际可用字体。
- `checks` 是验收门开关，必须全部为 true 才能宣告交付完成。

## 校验清单（写前 / 写后）

1. 12 个变体都在、属性 `语言` 取值与 `languages` 完全一致、变体名 `语言=XX`。
2. 所有变体 `frame` 同尺寸；图层名/顺序与 `layers` 一致（可跳过可选层）。
3. 每个图片层非空、紧 bbox、矩形比例与图片一致、在 frame 内。
4. 文字层是 Figma TEXT（可编辑），不是图片；字体实际可用。
5. 写后跨页 audit：未授权页面/旧母版/旧实例无变化；无重复组件集。
6. 外发光（如有）：非 CN 变体主标题 DROP_SHADOW、spread=0、showShadowBehindNode=true，半径/颜色/透明度与 figma-glow.json 一致。

## 外发光（可选，`figma-glow.json`）

非 CN 变体的主标题如果需要还原 PSD 外发光：用 `figma_apply_glow.py` 产出 `figma-glow.json`：

```json
{
  "componentSetId": "4025:15",
  "skipLanguages": ["CN"],
  "mainLayerName": "主标题",
  "effect": {
    "type": "DROP_SHADOW",
    "offset": {"x": 0, "y": 0},
    "radius": 2.5,
    "spread": 0,
    "color": [254, 253, 217],
    "opacity": 0.79,
    "showShadowBehindNode": true
  },
  "nodes": {"TC": "4010:2", "EN": "2829:21"}
}
```

- `radius` = PSD OuterGlow size × 主标题缩放（`scale = titleRegion.width / assetCanvas.width`）；实测可按简中观感微调（如 9 × 592/1531 ≈ 3.5 取 2.5）。
- `color` / `opacity` = 该任务 PSD OuterGlow 的颜色（hex）和不透明度（0–1，CLI 传 0–100 百分比）；支持 `#FEFDD9` / `FEFDD9` / 3 位简写。
- `spread` 必须 0（PS choke 不换算成 spread；`figma_apply_glow.py` 会拒绝非 0 值）；`showShadowBehindNode` 必须 true（「显示在透明区域后面」，否则马赛克）。
- `skipLanguages` 默认 `["CN"]`（CN 原图自带发光）；若某任务 CN 源图没有发光，用 `--skip-languages ""` 或列出需要加发光的语言。
- 写后 audit 加 `--glow-json figma-glow.json` 复核每个非 CN 变体主标题的 DROP_SHADOW 参数。容差：半径 ±0.3、颜色 ±2/255、不透明度 ±0.02、偏移 ±0.3；glow json 里 `opacity` 写 `0.79` 或 `79`、`color` 写 `[r,g,b]` 或 `#RRGGBB` 都能识别；同一图层有多个投影时取可见的 DROP_SHADOW 复核。

