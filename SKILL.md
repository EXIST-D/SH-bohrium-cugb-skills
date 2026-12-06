---
name: apparatus-route-ledger
description: 从设备清单、方法段或工单生成可编辑的装置与技术路线图，核对设备接口、流向及条件分支，支持编辑指定 SVG 并导出 PNG、PDF。
---

# 实验装置与技术路线

读取 `/input/case.json`、`task.md`、材料和实际工单。确认生成或编辑模式，列出要求保留的原件、需要解释的输入输出、运行工况及印刷尺寸。每条管路应能回答哪个设备的哪个接口向哪里输送什么。

## 新绘装置或路线

1. 运行 `python /skills/weekly-skill/scripts/figctl.py prepare`，再用同一 CLI 的 `read` 核对证据段或表格行。原文没有给出接口名时将接口字段留空。传感器装在腔体上的位置关系用 `association`，采集信号另记为独立有向边。
2. 参照 [完整示例](examples/spec.txt) 在工作目录写 blocks 文件。设备、步骤、决策分别用 `device`、`step`、`decision`。物料、信号、能量使用各自流型。多条边共用设备时用独立的 `=== edge <id>`，逐条填写 `from`、`to`、`type`、`source`。已知端口和工况再填 `from_port`、`to_port`、`condition`。核对否定条件及分支终点。按材料区分已断开和状态未知的接口，并在结果中说明。[流型与来源示例](references/domain-guide.md)
3. 运行 `python /skills/weekly-skill/scripts/figctl.py spec < /app/work/blocks.txt`，再运行同一 CLI 的 `make`。用 `stream_register.csv` 对照介质和方向，用 `connection_ports.csv` 对照源接口、设备和 SVG 实际接入坐标。遇到隔离的边，在 `issues.json` 定位依据，修正后再出图。

跨工况使用同一物理接口时，在同一设备上复用原文接口名。导出的端口圆环可在 SVG 中单独选中，`connection_ports.csv` 里该设备和端口的坐标应相同。按工况逐条检查，明确停用与尚未确认的流向分别记录在 `issues.json`。

逐条比对 stream_states.csv 的工况、端点、接口与来源。active 表示有依据的输送，inactive 表示来源明确否定，unknown 表示输送本身尚未确认，unverified 表示提出的连线未通过核验。已装配的设备可以保留；仅从状态表推不出设备间必然有物理管道。流速或浓度未报告时保留有依据的流向，将未报告参数列作限制。

查看 `stream_overlaps.csv`。它从最终 SVG 的物料、信号和能量线段回读共线重合区间，列出两条线的 ID、坐标、介质、工况和来源锚点。结合来源判断是否确有共用干线。自动布线按实际折线逐段检查器件遮挡，并优先为无共同端口的独立通道分开可用路径。原有端口锚点会保留。仍有独立通道重合时复查版式或分面展示。

## 编辑给定装置图

工作 SVG 无法读取时，`check` 和 `make` 会刷新原稿预览，保留工作文件及历史记录，并在 `issues.json` 标出待恢复状态。预览渲染失败时，结果只指向仍可读取的 SVG。

用 `prepare --source-svg <输入目录内的相对路径>` 选择原稿，运行 `inventory` 获取线路、端口和标签 ID。将含 `target`、`op`、`reason` 的 `=== edit` 块送入 `edit`，再用 `check` 或 `make` 更新当前编辑稿的预览与修改记录。对于已绑定的改接计划，两者均重新校验当前证据，并在引文失效时输出原路线及失败说明。原图含嵌套变换或 CSS 箭头时，需独立核对最终画布坐标、实际箭头端和受保护对象。接口坐标表来自新绘布局。编辑外部 SVG 后应检查实际原图和修改记录。

**改接已有线路。** 运行 `prepare --source-svg original.svg` 与 `inventory --geometry`，核对源端口、目标端口、当前路径 d 和箭头。把起止设备及接口对应到工单的同一条有向记录，把必须保留的装置和图例列入 protected。在工作目录写 JSON，以下 ID、路径、转折点及引用均须换成当前材料的值。

```json
{"protected":["meter","display","legend"],"routes":[{
  "id":"readout","from":{"id":"OUT"},"to":{"id":"B"},
  "old":{"d":"M100 40H210"},"old_markers":["arrow",null,null],"arrow":"arrow",
  "via":[[160,40],[160,90]],
  "citation":{"file":"order.json","pointer":"/readout","quote":"Reading goes from OUT to B."}}]}
```

运行 `python /skills/weekly-skill/scripts/figctl.py bind /app/work/plan.json`。结构化引用行的 from、to 要与端口名吻合。材料名称不同于 SVG id 时，在端口对象里加 name。也可引用文本中的唯一原句，工具会同时读取该句的完整语境。原文否定、方向反向或仅表述可能性时拒绝新增方向箭头。若结构化来源明确给出两端口和 `direction: unknown`，可用 `"arrow": null` 改正端点并清除方向标记。圆形与矩形端口默认取中心，其他形状可用 at 指定端口自身坐标，via 使用根 viewBox 坐标。工具将端点换算为线路自己的坐标，对照原 d、原箭头与受保护对象，重设起点、中段、终点箭头。`make` 重放修订。打开 `edit_proof.json`，用其中的实际端点、误差、箭头及证据核对原稿。对物料、信号和工况分支逐条核查。复杂 CSS 和嵌套视口可安装 Playwright 与 Chromium 读取浏览器几何；普通 SVG 仿射变换另有离线核验。

## 交付

按工单宽度打开最终 SVG、PNG、PDF，检查并行管线、条件文字、灰度线型、字号和字形。长标题、工况及接口说明按原字号换行，沿用实际端口坐标。用 `source_map.json` 和 `edit_record.json` 将关键设备、流向与改动对应到材料。按实际 `case_id`、`output_contract` 和文件名检查 `/app/output/result.json`。对未证实的连接、被隔离的分支和导出异常记录具体影响。[规格语法](references/spec-format.md) · [安装与复测](README.md)
