# 从装置连接到可核对的流股表

先列设备和步骤，再逐条核对“从哪里来、传递什么、到哪里去”。有编号的步骤用 `precedes`，传感器安装位置用 `association`。对于有明确介质和方向的连接，把介质类型写在边上。

| 材料中的表述 | 图面编码 | 紧凑规格示例 |
|---|---|---|
| Tank supplies water to Basin | 物料，实线箭头 | `Tank -[material_flow]-> Basin @E001.1` |
| Display receives readings from Sensor | 信息，短点线箭头 | `Sensor -[signal_flow]-> Display @E002.1` |
| Lamp delivers light to Probe | 能量，长划线箭头 | `Lamp -[energy_flow]-> Probe @E003.1` |

运行 `figctl.py rels` 可从原文定位包含传输动作和介质的句子。分流用起点相同的两条边，合流用终点相同的两条边，各引相应句子。回流保留介质类型并加 `!feedback`。多条边接到设备同一侧时，按声明顺序分配接入点；可调整声明顺序并复核交叉数。渲染后的每条分类流股在 `stream_register.csv` 占一行。用第一列定位 SVG 元素，用最后一列读取来源。线型是本工具图例约定。

设备条件应采用材料里的数值和单位。例如“每 5 s 采样，质量 20 mg”支持标签“Sensor (5 s)”。写成“Sensor (5 mg)”会触发 `CONDITION_UNIT_MISMATCH`。核验覆盖常用质量、温度、时间、体积流率等单位。超出这些单位或存在设备简称、共指、省略时，逐项回读方法段。运行 `python scripts/selftest.py` 可复现中英文检查。

设备标签、流向箭头和流股表的组织方式参考西北大学过程设计课程。[Northwestern University, Process flow diagram](https://processdesign.mccormick.northwestern.edu/index.php/Process_flow_diagram)
