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

## 本地回归自检（不写 Figma）

已入库的 3 语言子集（`inputs/spec-small.json` + `inputs/compose.json`，对应 `outputs/validate.json`）可在本地复跑：

```bash
# 1) 用已入库的装饰图 + 主标题图复跑合成与合同校验（把 compose.json 里的 task/... 路径换成 outputs/ 下的文件）
python3 scripts/compose_frames.py --spec examples/annual-review-2026/inputs/spec-small.json \
  --compose <改写路径后的 compose.json> --out /tmp/reg/out --no-preview
python3 scripts/validate_outputs.py --spec examples/annual-review-2026/inputs/spec-small.json \
  --manifest /tmp/reg/out/manifest.json --out /tmp/reg/out/validate.json

# 2) 只生成 JS / glow 记录，不写 Figma
python3 scripts/figma_build_component_set.py --spec examples/annual-review-2026/inputs/spec-small.json \
  --manifest /tmp/reg/out/manifest.json --out /tmp/reg/build.json --dry-run
python3 scripts/figma_apply_glow.py --component-set-id 4025:15 \
  --radius 2.5 --color FEFDD9 --opacity 79 --out /tmp/reg/glow.json --dry-run

# 3) 汇总成设计师能看懂的一页报告
python3 scripts/check_report.py --workdir examples/annual-review-2026 --out /tmp/reg/check-report.md
```

- `validate_deco_layers.py`（线谱/音符星点对照）需要简中 golden（`cn-figma-title.png`，本地在 `cache/annual-review-2026/out/`，不入库）；`figma_audit.py` 需要 Figma helper（只读）；`check_generated_title.py` 针对 Mivo 原始大图，入库的 `outputs/titles/*.png` 是已贴合主标题区的成稿，不能直接当原始生成图检查。
- 示例报告见 [`outputs/check-report.md`](outputs/check-report.md)。

## 目录

- `inputs/` — deliverable-spec.json / spec-small.json / translations.json / extract-plan.json / compose.json
- `outputs/` — manifest.json、validate.json、check-report.md、contact-sheet.png、preview-*.png、prompts.json、figma-glow-setup.json、audit-glow.json、layers.json、deco-lines/notes-full.png、titles/、validation/
  - `audit-glow.json` 是当时用 3 语言子集 spec 对 12 语言正式母版跑的复核记录（`ok:false` 是子集清单与正式稿不一致，不是链路故障；正式复核以 12 语言 spec 为准）。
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
