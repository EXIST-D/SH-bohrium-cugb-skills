# apparatus-route-ledger

## v1.8.0

- Transfer checks bind the source and destination to the stated ports, including passive and receiving clauses and Chinese flow descriptions. Nearby devices do not imply connections.
- Structured work orders can set print width, raster DPI and minimum text size. A local regression measures 85.5 mm and 450 DPI in the exported files.
- Result generation supports typed contract fields and reports missing or incompatible required values with a partial status.
- Local regression covers port geometry, three operating states and source-preserving route edits with browser and offline renderers.

[任务操作说明](SKILL.md) · [规格字段](references/spec-format.md) · [导出参数](references/export-presets.md) · [检查代码](references/checks.md)

## 安装

使用 Python 3.9 或更高版本，安装 PyMuPDF、Pillow、lxml 和 NumPy。可选安装 openpyxl 读取 XLSX。需要 OCR 的扫描件须另配识别工具。已有 SVG 的导出可使用 Inkscape、rsvg-convert 或 LibreOffice。准备可用的拉丁字体和适合材料的中文字体。运行 `python scripts/figctl.py probe` 查看本机能力。

## 本地复测

在 Skill 根目录运行 `python scripts/demo_bound_edit.py <新目录>`，可查看虚构光学案例的原图、绑定方案及最终 SVG、PNG、PDF。安装 Playwright 与 Chromium 可回读实际 CSS、端点和箭头，并按工单宽度打印矢量 PDF。程序也会查找系统 Chromium、Chrome 或 Edge。可用 `FIGCTL_BROWSER=none` 复测离线路径，查看结果中记录的导出器和限制。

在 Skill 根目录运行 `python scripts/selftest.py`。它从合成材料生成可编辑图和预览，检查已知错误输入的处理。运行 `python scripts/verify_print_ports.py . <新目录> --check` 可保留专项案例的产物和 metrics.json。最小调用、输入及一次真实运行输出见 [examples](examples/README.md)。

独立运行可设置 FIGCTL_INPUT、FIGCTL_WORK 和 FIGCTL_OUT，分别指定材料、工作文件和成品目录。分句与关系识别使用词法规则，跨句指代、复杂条件和设备别名需要回看材料。多 PDF 时默认索引最大的文件，其他来源须单独核实。外部 SVG 的文字和箭头效果依赖实际渲染器。许可证见 [LICENSE.txt](LICENSE.txt)。
