# multilingual-title-maker

简中标题字 PSD + 多语言翻译 → Figma 12 语言同尺寸标题组件母版 Skill。

## 简介（设计师版）

- **12 语言一个组件母版**：切「语言」变体即可切换 CN / TC / EN / KR / ES / PT / JP / FR / DE / TH / RU / ID，12 个语言统一尺寸（如 592×348）。
- **主标题**：简中保留 PSD 原稿；其余 11 种语言照简中参考重新生成，纹理/描边/颜色/立体感一致，不额外加描边。
- **装饰独立成层**：线谱、音符星点、顶部声波等各自独立、按自身范围裁好；补齐了之前缺的 2px 外描边与 4 条横线，不再有「切线」。
- **文字可编辑**：副标题、活动时间、日期是 Figma 可编辑文字（Noto Sans），不强制两行——放不下才换行，最多三行。
- **外发光可调**：非简中主标题用 Figma 投影（Drop shadow）效果还原简中的外发光，半径/颜色/透明度都能在 Figma 面板里调。
- **交付更稳**：只改指定页面、旧稿不动，写完自动回读核对；拆层 → 出图 → 检查切边 → 合成预览 → 上传 → 建组件 → 复核可一条流程跑完，支持批量与断点续跑。
- **检查报告看得懂**：`check_report.py` 把各份校验/审计结果汇总成一页中文，直接说「12 个语言都在」「主标题边缘没有白边」「外发光和简中一致，半径可调」「副标题底能包住两行字」，不丢 json 指标。

## 仓库与克隆

- GitHub：https://github.com/yao-2023/multilingual-title-maker
- 默认分支：`main`（本机目录：`~/.agents/skills/multilingual-title-maker`）

```bash
# 新机器 clone 到本机 skills 目录（Cindy/Codex 通过 codex-home/skills/xdt-agents 链接到这里）
git clone https://github.com/yao-2023/multilingual-title-maker.git ~/.agents/skills/multilingual-title-maker

# 让 Claude Code 也能识别（可选）
ln -sfn ~/.agents/skills/multilingual-title-maker ~/.claude/skills/multilingual-title-maker

# 已在本机：拉到最新
cd ~/.agents/skills/multilingual-title-maker && git pull origin main

# 改完提交并推送
git add -A && git commit -m "…" && git push origin main
```

---

## 唤醒词

**制作多语言标题字**

当消息包含该短语时触发本 Skill。示例：

- `制作多语言标题字，PSD 和翻译给你了，Figma 链接是 [链接]`
- `制作多语言标题字，先做最小验证：EN + TH`

## 主要能力

- 简中标题字从 PSD 拆层；其他 11 种语言主标题用 Mivo（默认 `banana3`）生成。
- 12 语言统一固定尺寸（如 592×348）交付为一个 `COMPONENT_SET` 组件母版，变体属性 `语言`。
- 主标题 / 标题装饰 / 副标题底 / 副标题文字 / 活动时间 / 日期 独立分层；副标题为 Figma 可编辑 TEXT（Noto Sans）。
- 装饰从完整 PSD 画布按锚点渲染，按自身 alpha bbox 紧裁，共享 transform 不共享矩形。
- 生成与交付前都有校验：CN 对照、四边 alpha 切边检查、合同校验、写后跨页 audit。

## 使用前准备

- 简中标题字 PSD（用户本次提供的新文件，不复用旧项目素材）
- 多语言翻译（主标题 / 副标题 / 活动时间 / 日期）
- 目标 Figma 页面链接（明确授权）与简中 frame 尺寸
- PhotoCraft（PSD 拆层，不用 Photoshop）、Mivo（`banana3`）、Python 3 + Pillow + numpy

完整材料清单见 [`references/next-round-checklist.md`](references/next-round-checklist.md)（新 PSD + 新语言翻译 + 授权 Figma 链接，不复用旧项目素材）。

## 脚本用法

所有脚本在 `scripts/`，在 skill 目录下运行（或写绝对路径）；输出写到任务目录，不写 skill 目录。详细参数见 `references/script-inventory.md`。

### 一条龙（orchestrator）

```bash
# 第一段：本地生成 → 校验 → 预览（可断点续跑，状态写 task/pipeline-state.json）
python3 scripts/orchestrator.py local --workdir task \
  --psd <psd> --spec task/deliverable-spec.json --plan task/extract-plan.json \
  --golden task/out/cn-figma-title.png --translations task/translations.json \
  --compose task/compose.json --resume

# 第二段：Figma 落版 + 复核（需人工确认后加 --confirm，否则退出码 2）
python3 scripts/orchestrator.py handoff --workdir task \
  --file-key <fileKey> --parent-id <section-id> --page-id <page-id> \
  --helper task/figma_mcp.py --confirm

python3 scripts/orchestrator.py status --workdir task
```

### P0：核心链路

```bash
# 1. 读 PSD 图层/效果/矢量描边
python3 scripts/inspect_psd.py --psd <psd> --out task/psd.json --find 音符

# 2. 从完整 PSD 画布按锚点渲染装饰/主标题等图层
python3 scripts/extract_title_layers.py --psd <psd> --plan task/extract-plan.json \
  --spec task/deliverable-spec.json --out task/raw

# 3. 装饰层与简中对照（缺描边/缺横线/切线）
python3 scripts/validate_deco_layers.py --candidate task/raw/deco-notes-full.png \
  --golden task/out/cn-figma-title.png --max-ring-golden 0.15 --out task/val-notes.json
python3 scripts/validate_deco_layers.py --candidate task/raw/deco-lines-full.png \
  --golden task/out/cn-figma-title.png --check-golden-wide-lines --out task/val-lines.json

# 4. Mivo 生成主标题的切边/质量校验
python3 scripts/check_generated_title.py --image task/mivo/en-v2.png \
  --reference task/out/cn-figma-title.png --out task/check-en.json

# 5. 生成 11 语言 Mivo 提示词
python3 scripts/mivo_prompt_builder.py --spec task/deliverable-spec.json \
  --translations task/translations.json --reference task/out/cn-title-ref.png \
  --out task/prompts.json --negative "Do not add an extra brown stroke."

# 6. 12 语言本地合成（transform + tight bbox + 文本换行）
python3 scripts/compose_frames.py --spec task/deliverable-spec.json \
  --compose task/compose.json --out task/out-local --contact-sheet

# 7. 校验 manifest 合同（尺寸/越界/命名/换行/副标题底包含文字）
python3 scripts/validate_outputs.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --out task/out-local/validate.json

# 8. 建 Figma 组件母版（先 --dry-run 看 JS；正式跑需 figma_mcp helper）
python3 scripts/figma_build_component_set.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --file-key <fileKey> \
  --parent-id <section-id> --page-id <page-id> --helper task/figma_mcp.py \
  --baseline-out task/out-local/baseline.json --out task/out-local/build.json

# 9. 外发光还原：给非 CN 变体主标题加 Figma 投影（参数来自 PSD OuterGlow）
python3 scripts/figma_apply_glow.py --component-set-id <setId> \
  --file-key <fileKey> --helper task/figma_mcp.py \
  --radius 2.5 --color FEFDD9 --opacity 79 --spread 0 --out task/figma-glow.json

# 10. 写后跨页 audit + 外发光复核（只读）
python3 scripts/figma_audit.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --component-set-id <setId> \
  --file-key <fileKey> --helper task/figma_mcp.py \
  --baseline task/out-local/baseline.json --glow-json task/figma-glow.json \
  --out task/out-local/audit.json
```

### P1：提速与批量

```bash
# 批量上传图片到既有节点（按内容 hash 缓存、crop、重试）
python3 scripts/upload_assets.py --file-key <fileKey> --helper task/figma_mcp.py \
  --map task/upload-map.json --cache task/upload-cache.json --out task/upload-report.json

# 批量截图（MCP 串行 + 下载并行、202 退避）
python3 scripts/screenshot.py --file-key <fileKey> --helper task/figma_mcp.py \
  --node 2833:698=task/shots/section.png --out task/shots/report.json

# 多语言并行生成 + 缓存（pending 不重复提交）
python3 scripts/mivo_batch.py --prompts task/prompts.json --out task/mivo \
  --helper task/mivo_helper.py --concurrency 3
```

### P2：辅助

```bash
# 检查 Figma 可用字体并记录 fallback
python3 scripts/check_fonts.py --spec task/deliverable-spec.json \
  --manifest task/out-local/manifest.json --file-key <fileKey> \
  --helper task/figma_mcp.py --fallback "Noto Sans SC=Inter" --out task/out-local/fonts.json

# PSD 元数据缓存（get / status / clear）
python3 scripts/psd_meta_cache.py get --psd <psd> --cache task/psd-cache.json --out task/psd.json
python3 scripts/psd_meta_cache.py status --cache task/psd-cache.json

# 设计师能看懂的一页检查报告（自动发现任务目录里的校验/审计/发光报告）
python3 scripts/check_report.py --workdir task
```

### 测试

```bash
python3 -m unittest discover -s tests -v   # 28 项
```

## 测试案例

- [`examples/annual-review-2026`](examples/annual-review-2026/) — 年终数据 KV：12 语言组件母版（CN PSD + 11 语言 Mivo 生成 + 装饰重绘 + 外发光还原）；含 [踩坑与优化记录](examples/annual-review-2026/RETROSPECTIVE.md)

## 文档

- `SKILL.md` — 规范与流程
- `CHANGELOG.md` — 变更记录
- `references/pitfalls.md` — 踩坑日志
- `references/script-inventory.md` — 脚本清单（P0 / P1 / P2 + 用法示例）
- `references/deliverable-spec.md` — 交付合同
- `references/mivo-prompt-template.md` — Mivo 提示词模板
- `references/next-round-checklist.md` — 下一轮实战材料清单
- `tests/test_scripts.py` — 脚本测试
- `examples/annual-review-2026/` — 测试案例（年终数据 KV）

