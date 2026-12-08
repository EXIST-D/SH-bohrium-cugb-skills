# Bohrium CUGB Skills

中国地质大学（北京）Bohrium Playground 分站赛的 19 个 Agent Skills 已按两期归入同一 GitHub 仓库。

```bash
git clone https://github.com/EXIST-D/SH-bohrium-cugb-skills.git
cd SH-bohrium-cugb-skills
```

## 第一期 · 文献阅读与学术写作

| 赛题 | Skill | 功能概述 | 原仓库导入提交 |
| --- | --- | --- | --- |
| 阅读 01 文献文档解析 | [scholarly-pdf-parser](skills/cugb-p1/scholarly-pdf-parser/SKILL.md) | 解析文献 PDF，提取结构、图表与可核查的证据定位。 | [`687a7d071`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/687a7d0712318fcf0eee51e2dbe1430f89a4fefa) |
| 阅读 03 文献翻译 | [scholarly-paper-translator](skills/cugb-p1/scholarly-paper-translator/SKILL.md) | 翻译论文段落，在文中维护术语表并核对原文对应关系。 | [`8ff3e019e`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/8ff3e019e1bf02e052f3f352f700caf21c03fc9d) |
| 阅读 10 文献总结与结构化笔记 | [scholarly-note-cards](skills/cugb-p1/scholarly-note-cards/SKILL.md) | 把论文整理成带证据编号的结构化笔记。 | [`e41f0e01c`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/e41f0e01c5ccf5dd71c90bf7322005a7e586697c) |
| 阅读 14 Nanopublication | [nanopub-claim-builder](skills/cugb-p1/nanopub-claim-builder/SKILL.md) | 从论文抽取原子化主张，生成带来源信息的 nanopublication。 | [`cfe80dafb`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/cfe80dafbe93b64cc72c480f85f3dbd5ace3dddc) |
| 阅读 15 文献知识图谱 | [paper-kg-builder](skills/cugb-p1/paper-kg-builder/SKILL.md) | 将论文实体与关系整理成带来源的知识图谱。 | [`88938a678`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/88938a6783de5fce1e3e05c859ec8e39c95d5eb7) |
| 写作 02 学术语言润色 | [academic-polish-guard](skills/cugb-p1/academic-polish-guard/SKILL.md) | 识别可修改的学术表达，保留研究含义与作者意图。 | [`b1360237d`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/b1360237d73e13aea71ab64325b36553a6859d94) |
| 写作 04 参考文献与引用管理 | [citation-ledger](skills/cugb-p1/citation-ledger/SKILL.md) | 整理参考文献和文内引用，检查匹配、重复及格式。 | [`f715a6e31`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/f715a6e31e4af021a539b261ca5ecfaafa7de7df) |
| 写作 08 引言与相关工作 | [intro-ledger](skills/cugb-p1/intro-ledger/SKILL.md) | 从文献证据组织引言与相关工作，记录主张与研究空白。 | [`80138d8d7`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/80138d8d79a6072dd6e76ad4f92f946f7b9832a8) |
| 写作 09 方法与实验 | [methods-ledger](skills/cugb-p1/methods-ledger/SKILL.md) | 汇总方法、实验参数、环境及复现缺口。 | [`f299080e8`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/f299080e88ebecbd085f2fb16ff7effa2b241e84) |
| 写作 13 LaTeX 写作与编译 | [tex-ledger](skills/cugb-p1/tex-ledger/SKILL.md) | 检查并修复 LaTeX 项目、引用与编译问题。 | [`ba9c27539`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/ba9c27539dd30793c5c88a11b46bcf47b8716f1d) |

## 第二期 · 科研绘图与学术 PPT

| 赛题 | Skill | 功能概述 | 原仓库导入提交 |
| --- | --- | --- | --- |
| 科研绘图 01 科研示意图 | [sci-schematic-ledger](skills/cugb-p2/sci-schematic-ledger/SKILL.md) | 从来源证据绘制结构清楚、可编辑的科研示意图。 | [`6464b8f90`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/6464b8f907c2610efe910c312aacc1a7e286071a) |
| 科研绘图 02 科研数据图表 | [sci-chart-ledger](skills/cugb-p2/sci-chart-ledger/SKILL.md) | 从真实数据表绘制科研图表并追溯到数据单元格。 | [`94ccad279`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/94ccad27905e8f1e9474ab9de61ceb3e2ea26e99) |
| 科研绘图 03 生物机制图与通路图 | [pathway-figure-ledger](skills/cugb-p2/pathway-figure-ledger/SKILL.md) | 按论文中的实体、定位与关系绘制生物机制通路。 | [`c1b8c2de6`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/c1b8c2de6d83e4ce97eb95fae16db5fdeb3edf7c) |
| 科研绘图 04 实验装置与技术路线图 | [apparatus-route-ledger](skills/cugb-p2/apparatus-route-ledger/SKILL.md) | 按设备、端口、流股与来源证据绘制实验装置和技术路线。 | [`c2ca63d97`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/c2ca63d97524c56b2b645dc832f372eaca91ba9a) |
| 科研绘图 05 图形摘要 | [graphical-abstract-ledger](skills/cugb-p2/graphical-abstract-ledger/SKILL.md) | 组织带证据来源的图形摘要，展示问题、方法和结果。 | [`1b16787dc`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/1b16787dc99a8bfc5428be7bf42121b1ee89e8fe) |
| 学术 PPT 06 论文转学术 PPT | [paper-slide-ledger](skills/cugb-p2/paper-slide-ledger/SKILL.md) | 从论文规划叙事、取材和布局，生成有证据映射的学术 PPT。 | [`fe4e143d9`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/fe4e143d99f66e43afbc112c96bf8df24762f472) |
| 学术 PPT 07 PPT 生成与编辑 | [deck-edit-ledger](skills/cugb-p2/deck-edit-ledger/SKILL.md) | 生成或编辑学术演示文稿，保留来源、变更记录与页面校验。 | [`5bed9bf5c`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/5bed9bf5cf7a5676829ff63c2b6740bf164bf8da) |
| 学术 PPT 08 学术汇报内容组织 | [talk-organizer-ledger](skills/cugb-p2/talk-organizer-ledger/SKILL.md) | 围绕听众、时长和证据组织学术报告、讲稿与问答。 | [`a53d853cd`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/a53d853cd7e126055b4dfd2c251415325be8f7f4) |
| 学术 PPT 09 PPT 模板适配 | [deck-template-adapter](skills/cugb-p2/deck-template-adapter/SKILL.md) | 将现有演示文稿适配到目标模板并核查继承、内容和渲染。 | [`e67a88485`](https://github.com/EXIST-D/SH-bohrium-cugb-skills/commit/e67a88485fb11b473c12b796e399dd6421a8e73d) |

## 安装与使用

每题目录可独立使用。打开对应 Skill 的说明，按题安装依赖、调用脚本并查看示例。支持从本地加载 Skill 的客户端可直接使用含 SKILL.md 的目录。

## 维护方式

此仓库作为唯一的开发维护入口。更新时只需进入对应的 `skills/cugb-p1/` 或 `skills/cugb-p2/` 目录。每题目录保留完整的运行文件、参考资料和示例。各 Skill 使用的 Python、PDF、图表和演示文稿依赖见各自的 README。

所有 19 个原仓库的 `main` 历史都保留在 Git 中。表格中的提交链接指向本仓库保留的原始版本。旧版本标签集中在 git 标签的 legacy/ 命名空间。第二期 06、07、09 在合并历史后另有独立提交，记录比赛结束时保存在本地的后续改进。

绘图共享引擎和建包工具位于 `dev/shared/figkit-dev/`，PPT 共用回归和 `fixfit.py` 位于 `dev/shared/slidekit/`。日常维护和本地复测入口见[维护指南](CONTRIBUTING.md)。

每题原有的许可证声明保存在对应目录。正式竞赛成绩对应各题的比赛提交，历史源码可通过上表的提交链接查阅。
