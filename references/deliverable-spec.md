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

