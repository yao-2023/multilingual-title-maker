# 案例：年终数据 KV（12 语言多语言标题字）

一次完整的「制作多语言标题字」测试案例：从简中标题字 PSD + 翻译，到 Figma 里 12 语言同尺寸标题组件母版。

## 输入

- 源 PSD：`年终数据KV_1123.psd`（3840×2160；标题区 1531×412，锚点 (1191, 895)）
- 翻译：12 语言（`inputs/translations.json`：主标题 / 副标题 / 活动时间 / 日期）
- 目标 Figma：草稿箱 `z6NloKVA0TZSCKEYsXUgYs` → 页面 `2789:2`（标题字skill测试）
- 组件母版：`年终数据 KV · 标题`（`4025:15`），12 变体 `语言=CN/TC/EN/KR/ES/PT/JP/FR/DE/TH/RU/ID`
- frame 592×348；主标题区 592×159.31 @ y=108.55

## 交付结果

- 主标题：CN 来自 PSD；其余 11 语言由 Mivo（banana3）生成。
- 装饰：`标题装饰 / 线谱`、`标题装饰 / 音符星点`（从完整 PSD 画布按锚点重绘，含 2px 外描边与 4 条横线）。
- 副标题 / 活动时间 / 日期：Figma 可编辑 TEXT（Noto Sans）。
- 外发光：非 CN 变体主标题在 Figma 用 Drop shadow 还原（radius 2.5、spread 0、`#FEFDD9` 79%、`showShadowBehindNode: true`）。

## 目录

- `inputs/` — deliverable-spec.json / translations.json / extract-plan.json / compose.json
- `outputs/` — manifest.json、validate.json、contact-sheet.png、preview-*.png、prompts.json、figma-glow-setup.json、audit-glow.json、layers.json、deco-lines/notes-full.png、titles/、validation/
- `screenshots/` — grid.jpg（12 语言总览）、en-glow.png / tc-glow.png / cn-ref.png、deco-notes-compare.jpg / deco-note-zoom-compare.jpg

## 复现流程（摘要）

1. `inspect_psd.py` → `psd.json`
2. `extract_title_layers.py --plan inputs/extract-plan.json` → deco 全画布图 + `layers.json`
3. `validate_deco_layers.py`（线谱 `--check-golden-wide-lines`，音符星点 `--max-ring-golden 0.15`）
4. `mivo_prompt_builder.py` → `prompts.json`
5. `mivo_batch.py` → 11 语言主标题 → `check_generated_title.py`
6. `compose_frames.py` → `manifest.json` + 预览 → `validate_outputs.py`
7. `figma_build_component_set.py` → `figma_apply_glow.py` → `figma_audit.py --glow-json figma-glow-setup.json`

> 体积大的中间产物（源 PSD、Mivo 原始大图、PhotoCraft 渲染）不入库；只保留配置、报告、预览与最终小图。

> 踩坑经过、评审结论与优化记录见 [RETROSPECTIVE.md](RETROSPECTIVE.md)。
