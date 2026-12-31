# Changelog

本 Skill 的变更记录。日期格式 YYYY-MM-DD，按版本从新到旧排列。

## [0.1.7] - 2026-12-31

### 复核遗留建议（2026-12-31 复核非阻断项）已落实

- `compose_frames.py`：文本框 `boxWidth` 比 `maxWidth` 窄时，折行宽度改用两者中更窄的一个（按文本框折行）；补用例。
- `mivo_prompt_builder.py`：自动读 `deliverable-spec.json` 的 `lineBreak`（`"第一行|第二行"` 或两元素数组），命令行 `--line-break` 优先覆盖；`mivo` 块非对象时给出中文报错。
- `validate_outputs.py`：`maxTitleWidth` 改用 `is None` 判断，显式写 `0` 不再回落 2400。
- `figma_build_component_set.py`：字体回退加载与写入共用同一个 `fontName` 对象；`hexToRgb` 支持 3/4/8 位 hex，非法值兜底黑色。
- `examples/annual-review-2026/RETROSPECTIVE.md`：对齐旧计数（踩坑 1–19 条、42 项测试）。
- 文档对齐：SKILL / deliverable-spec / script-inventory / README 同步 `lineBreak` 自动读入、`boxWidth` 折行与测试计数。

### 测试

- 新增 4 项：`boxWidth` 折行、spec `lineBreak` 自动读入 + 命令行覆盖 + 非法值/mivo 块报错、`maxTitleWidth=0` 拦截、Figma 构建 JS 字体回退与 hex 兜底断言。测试总数 38 → 42 项。

## [0.1.6] - 2026-12-31

### 新增规则

- **主标题宽度硬上限**：`maxTitleWidth`（默认 2400px，Figma frame 坐标），无论 frame 多宽都不超过；`validate_outputs.py` 校验每个语言「主标题」宽度。
- **主标题分行规则**：单行宽 > `maxTitleWidth × 0.85`（2400 → 2040px）改两行；只在词间按语义断（不拆词、最短行 ≥ 全宽 25%）；最多两行；单字/无空格不硬断。提示词用 `mivo_prompt_builder.py --line-break CODE=A|B`。

### 脚本

- `compose_frames.py`：文字层支持 `boxWidth`/`align`、`fill`/`stroke`/`strokeWeight`/`letterSpacingPct`；尊重翻译里已有的换行（`\n` 硬换行）；图片层支持自定义 `transform`。
- `figma_build_component_set.py`：建 TEXT 时可带行高、居中对齐、填充/描边、字距、`fontStyle`。
- `screenshot.py`：兼容 Figma `get_screenshot` 返回「JSON + 说明文字」两段内容。
- `validate_outputs.py`：新增主标题宽度上限校验。
- `check_generated_title.py`：新增 `background_residue` 闸（最大连片奶油色 ≤ 字框 9%），拦「字缝被底色填满」的生成图；`check_report.py` 增加「主标题背景干净」结论。
- `mivo_prompt_builder.py`：`--line-break A|B` 改为输出硬约束（`LINE LAYOUT (MANDATORY): EXACTLY TWO lines ...`），Mivo 才会照办；加入踩坑 #17。
- `mivo_prompt_builder.py`：模板固定加「字形手感（letterform）」段；支持从 `deliverable-spec.json` 的 `mivo.styleNotes` / `mivo.negatives` 自动带入任务级词；新增踩坑 #19。
- 新增 `references/cn-title-style-analysis.md`：每轮先分析简中字形的 10 维流程（观察 → 写 `mivo.styleNotes` → 1 张小样验证 → 再铺全语言）；SKILL / 提示词模板 / 交付合同 / 下一轮清单均已链接。

### 复核修复（2026-12-31）

- `compose_frames.py`：显式换行超出行数时把溢出合并到末行（不再截断丢字）；预览居中按缩放后的字宽修正。
- `validate_outputs.py`：新增「lines 拼回与 text 一致」校验，防断行/换行静默丢字。
- `figma_build_component_set.py`：`fontStyle` 回退到 Regular 时同步改写写入的 style，避免用未加载字重导致整批建组件失败。
- `mivo_prompt_builder.py`：校验 `mivo.styleNotes` / `mivo.negatives` 类型；`--line-break` 必须恰好两段非空。
- `screenshot.py`：`result` 非 dict 时也能兼容；新增「JSON + 说明文字」两段 content 测试。
- `check_report.py`：背景残留失败归到「生成的主标题有质量问题」结论；新增背景干净/不干净测试。
- 文档：澄清 `maxTitleWidth` / 2040 阈值的坐标口径（frame 坐标，`fit: titleRegion` 与显式 transform 两种情形）；补 `script-inventory.md`、SKILL References、README 索引与计数。

### 测试

- `tests/test_scripts.py` 新增：背景残留闸、`maxTitleWidth` 超宽拦截、`mivo.styleNotes` / `negatives` / `--line-break` 硬约束与非法断点拒绝、可编辑文字 `boxWidth`/`align`/显式换行/溢出不丢字、`lines` 与 `text` 不一致拦截、图片层自定义 `transform`、Figma 构建 JS 的字段注入、`screenshot` 多段 content、`check_report` 背景结论。测试总数 28 → 38 项。

## [0.1.5] - 2026-12-30

### 文档

- README 补充迁移后的目录结构与踩坑索引：
  - 「仓库与克隆」更新本机工作目录（`~/Agent Workspace/codex/projects/multilingual-title-maker`，Cindy 项目「多语言标题字」）与 `~/.agents/skills` / `~/.claude/skills` 软链说明。
  - 新增「目录结构（2026-12-30 迁移后）」：`examples/`（成品/配置/截图）、`cache/`（本地缓存，gitignored）、`references/`、`scripts/`、`tests/`。
  - 新增「踩坑记录（快速索引）」：指向 `references/pitfalls.md`（16 条）与 `examples/annual-review-2026/RETROSPECTIVE.md`。

### 变更（迁移摘要）

- 仓库从 `~/.agents/skills/multilingual-title-maker` 迁到 `~/Agent Workspace/codex/projects/multilingual-title-maker`，原路径改为软链；Cindy 项目「多语言标题字」注册到同一目录。
- 对话 `task/`（823MB）挪到 `cache/annual-review-2026/` 并 gitignore；`examples/annual-review-2026/` 收录成品、配置、截图与 RETROSPECTIVE.md。


## [0.1.4] - 2026-12-30

### 新增

- `scripts/check_report.py`：设计师能看懂的一页中文检查报告。读取 validate_outputs / check_generated_title / validate_deco_layers / figma_audit / figma_apply_glow 的报告（`--workdir` 自动发现或显式传路径），输出「12 个语言都在」「主标题边缘没有白边」「外发光和简中一致，半径可调」「副标题底能包住两行字」这类直白结论；默认写 `<task>/check-report.md`，拒绝写入 skill 目录；有未通过项退出码 1（`--allow-fail` 强制 0）。
- `orchestrator.py local` 末尾自动生成 `check-report.md`（非阻塞）。
- `examples/annual-review-2026/inputs/spec-small.json`：补齐 3 语言回归子集合同（对应已入库的 validate.json）；新增 `outputs/check-report.md` 示例报告与 README「本地回归自检」说明。
- `references/next-round-checklist.md`：下一轮实战（新 PSD + 新语言翻译 + 授权 Figma 链接）开工前材料清单，明确不复用旧项目素材/节点/外发光数值。
- 测试 18 → 28 项：检查报告（通过/失败/拒写 skill 目录/示例回归）、外发光通用参数与边界、figma_audit 本地假 helper 端到端、示例案例本地合成+校验+dry-run 回归。

### 变更

- 外发光通用性补强：`figma_apply_glow.py` 支持任意 3/6 位 hex、0–100 不透明度、自定义跳过语言；拒绝非 0 spread、负半径、非法颜色/透明度。`figma_audit.py --glow-json` 支持 `opacity` 写 0.79 或 79、`color` 写数组或 hex、多个投影时取可见 DROP_SHADOW、校验 offset 偏移；容差写入 `references/deliverable-spec.md`。
- `SKILL.md` 规范五改为通用换算（按当前任务 PSD OuterGlow 取值），新增 pitfall 16「外发光参数写死成年终数据那一套」。


## [0.1.3] - 2026-12-30

### 新增

- `examples/annual-review-2026/RETROSPECTIVE.md`：本案例踩坑经过、评审结论与已落实优化记录。
- `.gitignore` 增加 `cache/`：案例大文件（PSD 中间产物、Mivo 原图等）放本地缓存，不进 git。


## [0.1.2] - 2026-12-30

### 新增

- `examples/annual-review-2026/`：年终数据 KV 测试案例入库（inputs / outputs / screenshots / README）。
- `README.md` 新增「测试案例」入口；`SKILL.md` 顶部加入 Figma 写入红线。

### 变更

- 项目与 Skill 合并：仓库迁移到 `~/Agent Workspace/codex/projects/multilingual-title-maker`，`~/.agents/skills/multilingual-title-maker` 改为软链指向它。


## [0.1.1] - 2026-12-29

### 新增

- `scripts/figma_apply_glow.py`：给非 CN 变体的 `主标题` 批量加 Figma 投影（外发光）—— DROP_SHADOW：offset 0/0、spread 0、showShadowBehindNode=true、颜色/不透明度按 PSD OuterGlow；输出 `figma-glow.json` 记录参数与节点。
- `scripts/figma_audit.py --glow-json`：写后复核外发光（DROP_SHADOW 存在、spread=0、showShadowBehindNode=true、半径/颜色/透明度与 glow json 一致）。
- `SKILL.md` 新增「规范五：外发光还原（Figma 投影）」与流程第 7 步 / 校验门；`references/deliverable-spec.md` 新增 `figma-glow.json` 小节；`references/pitfalls.md` 第 15 条。

### 修复

- Figma 无独立「外发光」→ 用投影（Drop shadow）实现；PS choke 不能直接换算为 Figma spread（会让投影按整个矩形铺成亮带），**spread 必须 0**；**必须勾选「显示在透明区域后面」**（`showShadowBehindNode: true`），否则马赛克。
- 半径按 PSD OuterGlow size × 主标题缩放换算（9 × 592/1531 ≈ 3.5，实测 2.5 更接近简中观感）。


## [0.1.0] - 2026-12-29

首次把《心动小镇》年终数据 KV 多语言标题字任务沉淀为独立 Skill（规范 + 参考文档 + 脚本 + 测试）。

### 新增

- **Skill 规范**：`SKILL.md`（触发词「制作多语言标题字」、开工前输入清单、硬边界、坐标/分层规范、流程与校验门）、`README.md`、`agents/openai.yaml`。
- **参考文档**：
  - `references/pitfalls.md` — 踩坑日志（14 条，含评审纠偏）
  - `references/script-inventory.md` — 脚本清单（P0 / P1 / P2 + 用法示例）
  - `references/deliverable-spec.md` — 交付合同 `deliverable-spec.json`
  - `references/mivo-prompt-template.md` — Mivo 主标题提示词模板
- **15 个脚本**（`scripts/`）：
  - P0：`inspect_psd.py`、`extract_title_layers.py`、`validate_deco_layers.py`、`check_generated_title.py`、`mivo_prompt_builder.py`、`compose_frames.py`、`validate_outputs.py`、`figma_build_component_set.py`、`figma_audit.py`
  - P1：`upload_assets.py`、`screenshot.py`、`mivo_batch.py`、`orchestrator.py`
  - P2：`check_fonts.py`、`psd_meta_cache.py`
  - 共用：`_figma_common.py`（MCP helper 加载 / 调 use_figma / 页面快照）
- **测试**：`tests/test_scripts.py`（16 项，含 CLI 冒烟与合成图单测）

### 变更（按任务轮次）

- **2026-12-24 最小验证（EN + TH）**：定下「简中从 PSD 拆层、其他语言用 Mivo（`banana3`）生成主标题、副标题保持 Figma 可编辑 TEXT（Noto Sans）」的方案。
- **2026-12-24 描边/纹理校准**：主标题描边粗细对齐简中、移除多出来的棕色描边；提示词加入硬约束「纹理严格照抄参考图」。
- **2026-12-25 全语言上稿（11 语言）**：其他 11 种语言主标题和装饰全部换进 Figma；主标题与装饰独立成层，副标题/活动时间/日期为可编辑文字。
- **2026-12-25 装饰层重做**：装饰（线谱、音符星点）改为从完整 PSD 画布按锚点 (1191,895) 重新导出，补齐音符/星点的 2px 外描边与线谱的 4 条横线；EN 音符星点与线谱矩形对齐（修掉 2.87 / 0.99 的偏移）。
- **2026-12-25 组件母版**：12 个语言画板合并为一个 `COMPONENT_SET`「年终数据 KV · 标题」，变体属性 `语言`（CN/TC/EN/KR/ES/PT/JP/FR/DE/TH/RU/ID），12 个变体统一尺寸 592×348。
- **2026-12-29 规范与脚本**：按评审结果整理规范；实现全部 15 个脚本（生成提示词 → 并行出图 → 切边/对照校验 → 合成预览 → 上传 Figma → 建组件母版 → 写后 audit；含缓存、断点续跑、批量上传/截图、字体检查、PSD 元数据缓存）。

### 修复

- **装饰“切线”误判**：先按 1531×412 画布 padding 补透明边仍被切；真正根因是 PSD 导出的装饰图缺 2px 外描边与 4 条横线（按 tight bbox 导出时被裁掉 / 零高度矢量描边丢失）。改为从完整画布按锚点重绘。
- **繁中主标题切边**：重新生成（v4b）并在合成时保留安全边距。
- **EN 音符层偏移**：对齐到线谱层坐标。
- **组件母版合并不上**：`combineAsVariants` 不接受 FRAME → 先 `createComponentFromNode` 转 COMPONENT，合并后再命名 `语言=XX` 生成变体属性。
- **脚本健壮性**：修掉 `check_generated_title.py` 帮助文本的 `%` 格式化报错、`mivo_batch.py` pending 时的退出码等小问题。

### 文档

- 新增 `CHANGELOG.md`（本文件）；`README.md` 补充脚本用法说明与文档索引。

