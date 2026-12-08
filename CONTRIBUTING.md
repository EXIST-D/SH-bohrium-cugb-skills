# 维护统一 Skills 仓库

GitHub 上的 `EXIST-D/SH-bohrium-cugb-skills` 是 19 个 Skill 的统一维护入口。各 Skill 的原始提交可从总目录查阅。发布标签以 legacy/<原仓库名>/<版本> 保存在本仓库。

## 修改一道题

在 `skills/cugb-p1/<skill>/` 或 `skills/cugb-p2/<skill>/` 修改该题的 `SKILL.md`、脚本、参考资料、示例。每道题的 `GITHUB_URL.txt` 指向当前统一目录。

第二期 PPT 的实际 PDF 渲染与文字溢出检查需要 LibreOffice。阅读每道题 README 的依赖说明。`python scripts/pslide.py --help` 可查看命令入口。

## 第二期科研绘图 01–05

共用实现和建包代码在 `dev/shared/figkit-dev/`。构建脚本将临时 Skill 生成到 `.build/figures/`，可用来验证共用引擎和示例。

```bash
python dev/shared/figkit-dev/build_skills.py
python dev/shared/figkit-dev/build_skills.py chart
```

开发时改共享引擎，再比较临时生成的 Skill 和对应目录，并把需要的变更同步到正式 Skill。运行题目级 `scripts/selftest.py` 后再提交。跨题回归用 `verify_figure_updates.py .build/check-figure-updates` 和 `verify_revision_seven.py .build/check-revision-seven`。输出只写到 `.build/`。

## 第二期 PPT 共享适配

`dev/shared/slidekit/fixfit.py` 保存共用溢出修复的参考实现。07、09 各自的 `scripts/fixfit.py` 包含后续修订。修改溢出修复时先核对两题的实现，再通过对应入口复测。

跨模板回归要求提供本地 `.pptx` 模板目录。结果输出到 `.build/slide-sweep/`。

```bash
python dev/shared/slidekit/sweep.py --templates /path/to/pptx-templates
```
