---
name: sci-schematic-ledger
description: 根据科研材料生成含层级、包含或方向关系的可编辑示意图，或对指定 SVG 做局部编辑，交付带来源的 SVG、PNG 和 PDF。
---

# 科研示意图

读取 `/input/case.json`、`task.md`、实际工单和原始材料。先确定要解释的关系、图号或子图、须保留的对象、交付文件名和尺寸。每条方向性结论都应能指向一句原文或一行数据。无方向的关联可用 `association`，包含关系用嵌套容器。

## 新绘示意图

1. 运行 `python /skills/weekly-skill/scripts/figctl.py prepare`。用同一 CLI 的 `cites 3` 定位所需图号（这里以图 3 为例），用 `read E012.3` 等命令读原文。核对引文所述的对象、条件和方向。自动草稿仅供起步。
2. 参照 [完整示例](examples/spec.txt) 在工作目录写 blocks 文件。用 `=== group` 的 `parent` 和节点的 `group` 表达内外层，用具名 `=== edge` 的 `from`、`to`、`type`、`source` 表达关系。优先给边引用具体句子。需要按原表表达类别时，逐实体核对条件、单位、重复视图及图例计数。
3. 运行 `python /skills/weekly-skill/scripts/figctl.py spec < /app/work/blocks.txt`，再运行同一 CLI 的 `make`。查看 `issues.json` 和 `source_map.json` 的 `rendered` 标记。修正证据、关系或几何后重发相应 block。用 `versions`、`diff` 和 `rollback --to v002` 查看或恢复已有版本。

纯包含图可给子组写 `parent`，给叶节点写 `group`，并把直接归属的原句锚点写到 `membership_source`。例如，原文 “Cabinet contains Relay” 支持将 Relay 放在 Cabinet 中。生成后在 SVG 编辑器选中父组，检查所有子件是否跟随，独立仪表是否在外。物理容器的直接归属必须由同一句材料支持。未单列 `membership_source` 时，工具尝试从成员和父组已引用的锚点核实。引句只支持设备名称或相邻关系时，设备会保留在容器外，`content_map.memberships` 记录实际支持的锚点。

对照原文，将“由……组成”“is composed of”和“contains”按同一个直接归属核验。仅与机柜相邻的实体应留在外面。在有箭头的装配图中选中机柜，检查内部节点和内部连线是否一同移动，再核对跨组箭头的端点。原图改色需检查有效的 fill 或 stroke。CSS 可覆盖同名 SVG 属性，须打开成品并抽查目标色与受保护对象。

## 编辑给定原图

用 `prepare` 读取工单的 `source_svg` 相对路径，需要手动指定时使用 `prepare --source-svg <输入目录内的相对路径>`。可用 `inventory` 读取对象 ID。在工作目录写 `=== edit 修改名`，给出 `target`、`op` 和 `reason`。局部改字用 `replace_text`、`old`、`text`。局部改色用 `recolor`、`target`、`from`、`to`。编辑数字时附材料锚点。将文件送入 `edit` 的标准输入，然后运行 `check` 或 `make`，两者均针对当前编辑稿刷新预览和修改记录。从最终 SVG 和预览逐项核对指定修改、应保留对象、箭头及图例。数据表更新后，重新核对已有 SVG 的文字与颜色绑定。

工作 SVG 无法读取时，`check` 与 `make` 会刷新原图预览并标记为待修复，同时保留工作文件和已保存的编辑版本。

案例与工单顶层的 `protected_ids` 收集需保留的 SVG ID，直接编辑和 `bind` 均会核对。绑定计划中的 `protected` 可补充受保护对象。检查涵盖目标子树、祖先的变换和样式属性、共享定义与本地引用。打开 PNG 或 PDF 检查局部渲染，尤其是复杂 CSS 和外部资源。

**表格驱动的原图修订。** 当工单要求按数据着色、更新阈值分类或同步放大图时，把 CSV 行、各处元素 ID 与图例绑定一次。先运行 `prepare --source-svg original.svg`、`inventory --geometry`，从实际文件核对条件、单位、色标与每个重复视图。在工作目录写如下 JSON，根据工单替换示例字段。

```json
{"protected":["title"],"data_legend":{
  "citation":{"file":"rules.txt","quote":"Below 5 mV is low, otherwise high."},
  "csv":"measure.csv","where":{"mode":"run"},"key":"id","value":"value","unit_column":"unit","unit":"mV",
  "bands":[{"below":5,"code":"L","color":"#16706b","text":"low-label","swatch":"low-chip"},
           {"code":"H","color":"#bb5418","text":"high-label","swatch":"high-chip"}],
  "targets":{"X":[{"text":"main-label","swatch":"main-chip"},{"text":"inset-label","swatch":"inset-chip"}]}}}
```

运行 `python /skills/weekly-skill/scripts/figctl.py bind /app/work/plan.json`。文件字段相对于输入目录，`below` 为严格小于，末档覆盖剩余值，图例按实体去重。点或线按需指定 `"paint":"stroke"`，多段文字选具体 tspan 的 ID。`label` 支持 {value}、{unit}、{code}、{entity}，每个档位的 `legend` 可使用 {interval}、{unit}、{code}、{count}。改表后运行同一 CLI 的 `make`，从 `edit_proof.json` 逐行核对用到的原值、单位、目标和计数，确保主图及放大图都已更新。工单为 JSON 时，citation 可加 JSON Pointer 定位唯一引句。表中已有类别时可指定 `category_column`，每档改用 `equals` 对应原表类别。遇到重行、错单位或失效绑定，先检查筛选条件和原文。

## 交付

从 `/app/output` 打开 `figure.svg`、`figure.png`、`figure.pdf`。按目标印刷宽度检查包含边界、箭头指向、标签遮挡和字形。长标题、连线标签、工况及图例说明会以原字号换行，保留上下标和可编辑文本。查看 `edit_record.json` 的实际差异。新绘图另有可重建的 `figure.source.json`。对照 `case_id` 与 `output_contract` 核对 `result.json`，按工单交付指定文件。对证据冲突、隔离对象、字体替换和未完成项记录具体影响。[规格语法](references/spec-format.md) · [安装与复测](README.md)
