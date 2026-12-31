# Mivo 主标题提示词模板（banana3）

> 开工前先做 `references/cn-title-style-analysis.md`：先分析本轮简中字形，把字形词写进 `mivo.styleNotes`；不要把上一轮的字形词直接搬来。

只生成**其他 11 种语言的主标题字**（CN 来自 PSD 拆层）；默认模型 `banana3`。副标题 / 活动时间 / 日期不进 Mivo。

## 输入

- 参考图：**完整样式**的 CN 主标题（2x 渲染；只用 `layer.setEffectsVisible` 关闭 Outer Glow，不裁边、不带安全边距裁剪；不要用裁边图或有同样 bug 的拆层图）。
- 精确文案：目标语言的主标题文字（逐字符、保留 Unicode、换行按任务需要）。
- 画布 / 比例 / 安全边距 / 透明底。

## 模板结构（按顺序写进 prompt）

1. **任务**：Recreate the main title lettering in <LANG> for the given reference.
2. **文案（硬约束）**：exact text / Unicode，一字不改，不增不减；允许的换行位置。
3. **样式硬约束**：
   - **字形手感（必须写，不能只写材质）**：按参考图的字形特征写清——胖瘦、圆润度、笔画粗细、倾斜角度、上下跳动节奏；再加一句「不要退回标准几何体/默认无衬线体」。例（**仅示例，按本轮简中分析结果重写，不要照搬**）：cute, chubby, rounded, bouncy, soft round terminals, playful tilt, uneven baseline.
   - 任务级字形/风格词放 `deliverable-spec.json` 的 `mivo.styleNotes`（+ `mivo.negatives`），`mivo_prompt_builder.py` 会自动带入；不要每次临时口述。
   - “纹理严格照抄参考图（texture must be copied from the reference, not redesigned）”。
   - 材质 / 渐变 / 描边层数、颜色、宽度 / 立体 / 高光，全部按参考图参数写清。
   - 不重新设计材质。
4. **构图**：画布尺寸、宽高比、透明底、四周安全边距 ≥3–5%、完整不裁边。
5. **负向约束（通用）**：不要额外文字、不要额外描边/发光、不要额外装饰、不要背景。
6. **任务级负向约束（放任务配置，不写死进模板）**：例如“不要额外棕色描边”。

## 参考图要求

- 完整样式 2x 渲染（保留纹理、渐变、描边、立体，只关 Outer Glow）。
- 带 3–5% 透明安全边距；不能是裁到边的图。
- 11 语言用同一张参考图 / 同一版本，避免链式参考漂移。

## 生成后校验（缺一不可）

1. `check_generated_title.py`：四边/四角 alpha=0（阈值以上）、safe margin、aspect、bbox、边缘截断、长直线接缝、颜色/alpha 分布对比参考图、**背景残留闸 `background_residue`（最大连片奶油色 ≤ 字框 9%，可调 `--max-cream-blob-ratio`）**。
2. **人工逐字核对文案**（品牌名、变音符、泰文元音/声调、假名/汉字、RTL 无）。
3. 检查：多余文字 / 多余描边或发光 / 透明底 / 错误比例 / 烘焙装饰或 logo。
4. 不合格就重生成并留痕（记录 prompt、reference hash、seed/版本）；不要“先落版再说”。

