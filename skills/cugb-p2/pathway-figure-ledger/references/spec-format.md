# Spec block format

`figctl.py spec` reads **blocks** on stdin. A block starts with `=== <kind> <id>` and holds `key: value` lines (a line that starts with a space continues the previous value). Send as many blocks as you like in one call;
a block whose id already exists **replaces** that object; `=== drop <id>` removes an object and every edge that touches it. Every call is verified against the sources, rebuilt, saved (so something is always delivered) and recorded as a version.

## Anchors (where something comes from)
| anchor | meaning |
|-|-|
| `E012` / `E012.3` | paragraph / sentence 3 of paragraph E012 of a PDF or text source (`figctl.py read E012` lists the sentences) |
| `E010-E014` | range (only for `read`) |
| `fig:3` `tab:2` `p:5` `sec:s4` | caption of figure 3 / table 2 / whole page 5 / section |
| `D:name` `D:name#r4` `D:name#cValue` `D:name#r4cValue` | a data table / row 4 / column Value / one cell (rows count from 1 below the header; the unit in a header such as `Value (mg/L)` is read as the unit). The tables of a PDF are available as `D:T1` (= `tab:1`), `D:T2` ... converted best-effort: merged cells stay as the parser found them, check with `read tab:1` |

`source: @E012.3 @fig:2` cites anchors; `source: @E012.3 || "word for word quote"` adds a verbatim quote that must occur in the anchors.

## === graph   (the fast way: one line per relation; recommended for schematics, pathways, apparatus and routes)
```
=== graph
group nuc | Nucleus | compartment | 4                 group <id> | <label> | <kind> [| <order>] [| <parent>] [| @anchors]
node axn | Axn-GSK | complex | cyto | @E003.1 | alias: destruction complex | badge: 2       node <id> | <label> | <kind> [| <group>] [| @anchors] [| alias: a; b] [| badge: n] [| value: 5 mg]
in cyto: Dvlx, Bcat1                                  put nodes into a group (creates them if needed)
Frzl2 -> Dvlx @E002.2                                 A <arrow> B [: edge label] @anchors [|| "verbatim quote"] [!indirect] [!feedback] [!ack why]
Dvlx -| axn @E003.1                                   A and B are node ids or labels; a new label creates a node (`MYCX{gene}` sets its kind)
```
arrows: `->` activates | `-|` inhibits | `--` binds | `-P->` phosphorylates | `~>` transports | `=>` flows / produces | `..>` indirect (dashed) | `-[type]->` any edge type (`-[association]->`, `-[part_of]->`, `-[precedes]->`).
A node created by a relation line gets that line's anchors (its label must occur in them); a `node` line with the label of an existing node updates it. The graph block can be sent several times: relations with the same two ends replace each other.

## === figure
`kind` schematic | pathway | apparatus | route | chart | abstract; `title`; `species` human|mouse|rat; `lang` en|zh; `width_mm` (print width, default 180); `dpi` (default 300); `min_font_pt` (default 6); `font` (px, default 15); `max_node_w`; `mode` bands|tb|lr (layout);
`direction: LR`; `columns` (chart grid / abstract panels per row); `chart_size: 440x340`; `bg`; `numbered_steps: yes`.

## === group <id>
`label`; `kind` compartment (a horizontal band, ordered by `order`) | lane | container (a dashed box around its members) | stage | panel; `parent` (nesting); `order` (number); `source`; `fill`; `reason`; `ack`.

## === node <id>
`label` (the source's words; `*italic*`, `_{sub}`, `^{sup}` markup allowed: `H_{2}O`); `alias` (synonyms that occur in the source: `alias: MFC; mass flow controller`); `kind` gene | protein | complex | molecule | process | step | device | material | input | output | cell | organelle | result | text;
`group`; `badge` (step number); `value` (a number with unit that must be in the cited text); `generic: yes` (your own wording: allowed, but listed in exceptions); `italic`; `fill`; `stroke`; `source`; `reason`; `ack`.

## === edge <id>
`from`, `to` (node ids); `type` activates | inhibits | binds | phosphorylates | transports | produces | flows | precedes | feedback | part_of | association; `label`; `confidence: indirect` (dashed); `route: feedback` (closing edge of a loop, kept out of the layering); `source` (must name BOTH endpoints in one sentence); `reason`; `ack`.

## === legend
`show: yes|no`; bullet lines `- label | #fill | #stroke` add custom entries. The legend is otherwise built from the node kinds and edge types that are drawn.

## === chart <id>
`type` bar | line | scatter | heat; `data: D:table`; `x` (category / x column); `y` (value column, or a comma list for a wide table); `series` (long tables); `error` (a column, or `sd`|`sem` with `agg: mean`); `error_kind` sd | sem | ci95 | range;
`sig` (column with significance marks); `agg: mean` (duplicate rows -> mean, rows listed); `title`; `xlabel`; `ylabel`; `unit`; `log: yes`; `ymin`; `ymax`; `orient: h`; `values: yes` (print the cells); `order: A, B, C`; `colors: Series=#009E73`; `legend: bottom|right`; `size: 640x420`; `source` (caption sentence, e.g. the one saying what the error bars are).

## === panel <id>   (graphical abstract)
`title`; `role` problem | method | result | conclusion | context; `order`; `chart: <chart id>`; bullet lines `- text | source: @E010.2 @fig:3` (claim card) or `- 47 | value: 47 % | label: what it measures | source: @D:t#r3cVal` (key number).
`node` blocks with `group: <panel id>` and the `edge` blocks between them are drawn as a small flow inside the panel.

## === edit <id>   (only `figctl.py edit`, for an SVG that came with the task)
`op` set_text | replace_text | set_attr | set_marker | recolor | move | delete | add_text; `target` (element id or locator such as `text[3]`; `figctl.py inventory` lists them); `text`; `name` + `value`; `from` + `to` (hex colours); `dx` + `dy`; `reason` (required); `source: @anchor`.
Numbers in new text must be in the old text or in a cited anchor; a refused edit changes nothing.

## Acknowledging a warning
Warnings (not errors) on a node / edge / group can be accepted with `ack: why this is right` on that block: they leave `exceptions` and are recorded in `source_map.md`.


# 从证据句到机制图

先为每条候选边记下施动者、靶点、关系词、限定词和句子锚点。图上的蛋白名称可以使用材料中出现过的别名。遇到不同实验条件给出相反结论时，应标清条件并各自引用对应句子。

| 材料中的表述 | 画法 | 复核要点 |
|---|---|---|
| Rilo is inhibited by Pavo | Pavo 指向 Rilo，末端为横杠 | 英文被动句和“星甲被星乙抑制”都要交换表面词序 |
| Pavo regulates Rilo | `Pavo -[unknown_influence]-> Rilo @E005.1` | 空心菱形表示方向已知、作用正负未知 |
| Pavo may activate Rilo | 正向箭头，边块写 `confidence: weak`、`label: proposed` | 虚线和图例保留推测性 |
| Pavo does not activate Rilo | 删除这条正向边；如需表达阴性结果，把原句放入图注 | 否定激活也不足以证明抑制 |

这组规则覆盖常见中英文短句。遇到代词、复杂从句或只给出共现的段落，用 `figctl.py read` 回看全文和图注，确认两个端点的身份。错误边会保留在 `figure.source.json` 和 `issues.json` 中，修订同一个边 ID 即可重建。运行 `python scripts/selftest.py` 可复现这些检查，具体输入见 `examples/review-cases.json`。

未知影响的末端取自 SBGN Activity Flow 符号卡。本工具另有结合、磷酸化和区室布局等自定义画法。[SBGN Activity Flow reference card](https://sbgn.github.io/downloads/referencecards/AF_L1V1.2.pdf)

For recolor, use `target:` to limit the change to one element or group. The editor supports literal SVG attributes and inline paint. Resolve stylesheet paint and shared clones before a local edit.
