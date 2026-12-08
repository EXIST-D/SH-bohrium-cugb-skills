# paper-kg-builder · 文献 → 带证据的知识图谱（跨篇对齐 · 增量更新 · 可查询）

面向「阅读15｜文献知识图谱构建」：把一批论文转成**节点与边**，每个节点必须是论文自己命名的对象，每条边都有**关系类型、方向、极性、适用条件、证据强度**，并绑定
**逐字引文 + 页码/章节/bbox/字符偏移**；跨论文做**保守的实体对齐**（合并必须有可展示的理由）；新论文进来时**节点与边的编号保持不变**，并记录新增/合并/冲突；
查询（节点、邻居、路径、比较、过滤、溯源、未确定项）返回子图、证据和「无法确定」清单；导出 JSON / CSV / GraphML / Cypher / Mermaid / 报告，并带完整性校验。

图谱内容由模型阅读后撰写；凡是「必须确定、可以复核」的事情都交给脚本：证据单元化（`E012`、句级 `E012.3`）、**每个实体和每条边提交即核验**（实体是否真的出现在论文里、引文是否逐字、
数字是否在证据里、关系方向和措辞、是否只是共现、是不是引用他人的结论、证据是否最小）、缩写定义检测、跨篇对齐、冲突检测、查询、导出、校验。

> 文中数字都来自开发自测（4 篇真实论文上手写的条目 + 4 篇虚构示例论文 + 公开数据集 SciERC），**不是平台成绩**；条目由开发者本人撰写，没有与「不加载 Skill 的模型」做过对照，
> 因此不宣称相对基线的提升；未在评测模型（DeepSeek）和真实预算下实跑。

## 对应题面的四个问题
| 题面问题 | 做法 | 自查手段 |
|---|---|---|
| 抽得准 | 实体的写法必须在论文正文（不含参考文献/致谢）里作为整词出现；11 种实体类型（研究者、机构、方法、工具、任务、数据集、材料、指标、结果、结论、概念）；类型可声明也可由名字线索猜测，猜的会被标出 | `entity_not_in_paper`（凭常识补的概念被拒）、`type_hint`、别名必须在论文中出现 |
| 连得对 | 边 = 带证据的断言：逐字引文、数字在证据里、主客体在证据里、方向（主动/被动/逆比较级）、关系措辞、并列关系拆分；**只共现不算边**；引用他人的结论强度为 `weak`，推测为 `speculative`；类型签名 | `cooccurrence_only`、`relation_type`（相关≠因果）、`direction`、`attribution`、`type_signature` |
| 对得齐 | 只在三种理由下合并：规范化后同名（大小写/连字符/空格/复数）、论文中出现的别名、论文定义的缩写↔全称；同名不同类型=同名异物（两个节点）；同缩写不同全称=两个节点；相似名只列为候选；数字不同的名字绝不合并；人工决定可回溯（`redirects`） | `align`、`add` 的 MERGED/CANDIDATE/FLAG 输出、`changes.jsonl` |
| 查得到、回得去 | `query`：node / neighbors / path / between / edges（`--rel --s --o --on --min-strength`）/ type / provenance / undetermined，均返回子图+引文+未确定项；每个节点和边可回到页码、章节、原文片段 | `validate`：定位能还原引文、端点存在、每条边有证据、重定向有效；GraphML 可解析 |

## 目录
```
SKILL.md                         Agent 入口：何时用、步骤、条目格式、关系/类型、检查规则、异常处理
README.md                        本文件
scripts/kgb.py                   命令行：inputs / prepare / outline / read / find / candidates / atoms / meta / ingest / next / check / drop / add / align / merge-nodes / keep-separate / query / export / validate / status
scripts/kgitems.py               实体与边的解析与核验、缩写检测（Schwartz-Hearst）
scripts/kgstore.py               图的存储、跨篇对齐、冲突、增量更新、人工决定
scripts/kgquery.py               查询与渲染（Markdown / JSON / Mermaid）
scripts/kgexport.py              CSV / GraphML / Cypher / 报告导出与完整性校验
scripts/claims.py, vocab.py      断言核验与词表（关系、类型签名、线索词）；srcmeta.py 来源元数据；units.py 论文读取；nlib.py, parse_pdf.py
references/                      关系词表、实体类型、检查规则（含实测）、对齐规则、查询说明、字段字典、故障处置、方法说明
examples/                        4 篇虚构论文、实体/边文件、真实运行输出 minimal-example.md、example_output/（图谱导出）
GITHUB_URL.txt                   作品的 GitHub 公开链接
dev/ （仅仓库）                  回归测试、植入缺陷评测、SciERC 评测、4 篇真实论文的条目样例与评测结果
```

## 依赖与安装
- Python 3.8+，图谱流程只用标准库。
- PDF 输入用自带 `scripts/parse_pdf.py`，需要 `pymupdf`（可回退 `pdfplumber` / `pypdf`）；扫描件需要 OCR：`pip install rapidocr`（中英文）或 `tesseract`。
- Markdown / 文本 / LaTeX / `.docx` / `.json` 无需额外依赖；`/input/case.json` 里的一段文字也可作为输入。运行时不联网。
- 开发环境 Python 3.11、pymupdf 2.1、rapidocr 3.10。

## 使用步骤
```bash
python3 scripts/kgb.py prepare p1.pdf --work W1              # 每篇论文一个 work 目录；打印论文定义的缩写和来源元数据
python3 scripts/kgb.py candidates W1                         # 像关键结果/关系的句子
python3 scripts/kgb.py ingest W1 < items.txt                 # 提交实体与边，立即核验
python3 scripts/kgb.py add W1 --graph G                      # 合并进图谱：新增 / 合并(含理由) / 候选 / 冲突
python3 scripts/kgb.py align G                               # 候选、同名异物、冲突；用 merge-nodes / keep-separate 决定
python3 scripts/kgb.py query G edges --rel outperforms --o "Otsu thresholding"
python3 scripts/kgb.py export G --out out && python3 scripts/kgb.py validate G
```
条目格式（无需 JSON 转义）：
```
=== entity
name: Transformer      type: Method      ev: E027.1
=== edge
s: Transformer      p: outperforms      o: best previously reported models
cond: WMT 2014 English-to-German; by more than 2.0 BLEU
ev: E104.1
quote: "outperforms the best previously reported models (including ensembles) by more than 2.0 BLEU"
```
完整示例（真实运行输出，4 篇虚构论文逐篇加入，展示别名合并、缩写、同名异物、冲突、增量扩充证据、查询）见 `examples/minimal-example.md`，导出文件见 `examples/example_output/`。

## 输出
`kg.json` · `nodes.csv` · `edges.csv` · `evidence.csv` · `graph.graphml` · `graph.cypher` · `graph.mmd` · `queries.json` · `changes.jsonl` · `graph_report.md` ·
`result.json`（契约字段 + `case_id` + `status` + `sources` + `uncertainty` + `change_records`；推导不出的字段置 `null` 并列出，不编造）。
状态：`success`（有节点和边、完整性校验通过）/ `partial` / `failed`。无法支撑的条目 `status=unsupported` 并说明查找范围，不进入图谱。

## 实测（开发自测，非平台成绩）
**植入缺陷**（`dev/seeded_kg_eval.py`）：Attention、BERT、GPT-3（前 12 页）、ResNet 四篇真实论文 + 4 篇虚构论文上手写 88 个条目（36 条边、52 个实体，由开发者撰写，数字偏乐观），逐个植入一种缺陷，用与 `ingest` 相同的代码检测。
正确条目：错误级误报 0，6/88 带合理警告。

| 植入的缺陷 | 检出（任一提示） | 错误级检出 |
|---|---|---|
| 伪造引文（改两个词） | 100 % | 100 % |
| 证据锚点指到别处（带引文 / 无引文） | 100 % / 100 % | 100 % / 90 % |
| 证据换成论文里的随机句子 | 100 % | 78 % |
| 实体来自常识（论文里没有） | 100 % | 92 %（其余在论文里确实出现） |
| 伪造别名 | 94 % | 0 %（设计为警告） |
| 实体锚点放错单元 | 69 % | 0 %（设计为警告） |
| 主体 / 客体换成别处的实体 | 53 % / 77 % | 40 % / 53 % |
| 关系换成 `causes` / `proposed_by` | 92 % / 97 % | 25 % / 25 % |
| 极性翻转 | 100 % | 0 %（设计为警告） |
| 主客体互换（方向错） | 73 % | 0 %（设计为警告） |
把端点换成「同样出现在证据里的名字」词汇规则无法发现（主体/客体替换的检出率偏低）。

**SciERC**（公开数据集，500 篇 CS 摘要，`dev/scierc_signature_eval.py`）：把金标准关系映射到本工具关系，检验类型签名表。最初的签名表只有 71 %（2,377 条带类型的金标准关系，`USED-FOR` 61 %）相容；
把 `uses` / `evaluated_on` / `measured_by` 放宽到任意非人名类型后为 99.6 %。放宽是在同一份数据上做的，所以这是拟合而非独立测试；它说明签名不会拒绝常见的科学关系，主要用来挡住「人/机构做端点」和「指标误用」。

**回归测试**（`dev/test_all.py`，17 项，标准库）：别名/大小写/连字符合并、缩写合并带标记、同名异物、冲突与条件、增量扩充证据、重新加入同一论文编号不变、候选不自动合并、
查询带证据与未确定项、导出与校验、篡改被发现、手工合并后旧编号可解析、常识实体被拒、共现不成边、伪造引文被拒、引用他人的边为 `weak`、推测的边为 `moderate/speculative`。

## 已知限制
- 检查是词汇与结构层面的：沿用证据用词但改了意思的关系（对称标签、不改词序的比较反转）可以通过；方向依赖词序与被动/逆比较级标记。
- 对齐是字符串级的：没有文字依据的同义词（两个名字指同一方法但没有论文把它们等同起来）不会被发现——它们保持分开（安全的错误）。缩写只检测 `全称 (缩写)` 与 `缩写 stands for 全称`。
- 冲突检测只覆盖比较方向、极性、支持/反驳；类型靠声明，猜测的类型常常是泛化的 `Concept`。
- 图片中的数字/公式不在文本层，无法绑定证据；扫描件依赖 OCR；PDF 版面质量决定上限。
- 未在评测模型（DeepSeek）和真实预算下实跑；请求数（每篇 4–6 次，另加对齐/查询/导出 5–8 次）是按流程推算，不是实测；未测英中之外的语言。
- 示例论文和 `dev/*_kg.txt` 条目由开发者撰写；GPT-3 只用了前 12 页。

## 版本与维护
`kgb.py` 1.0.0 · schema `paper-kg/1`（图），`paper-kg-builder/1`（导出）· 问题与改进请在 GitHub 仓库提 issue。


## 示例文件的后缀
平台只接受部分文件类型作为 Skill 资源，所以示例里这些文件的名字后面加了 `.txt`：`examples/example_output/changes.jsonl`、`examples/example_output/graph.cypher`、`examples/example_output/graph.graphml`、`examples/example_output/graph.mmd`。去掉 `.txt` 就是脚本实际读写的文件名；脚本本身的输出文件名没有变。
