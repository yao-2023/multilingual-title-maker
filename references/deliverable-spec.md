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

