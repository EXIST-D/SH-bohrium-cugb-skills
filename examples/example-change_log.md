# Change log

v000 = the starting deck (kept; `pslide.py rollback --to v000` restores it).

## v000 (2026-11-30T07:18:23Z)


## v001 (2026-11-30T07:18:35Z)

- **set_title** slide s2 / Title 1: school audience: a question instead of a technical problem statement, same two facts
  - before: With few labels, can slope and rainfall help optical imagery?
  - after: Can a computer spot a landslide with very few examples?
  - source: E003.2, E003.3
- **set_bullets** slide s2 / Content Placeholder 2: school audience: a question instead of a technical problem statement, same two facts
  - before: Most pipelines depend on thousands of hand labels / The paper asks what happens with only 120 samples
  - after: Most landslide maps are made from thousands of hand-labelled examples / This study tries it with only 120 examples
  - source: E003.2, E003.3
  - WARN UNIT_DROPPED: value+unit pairs no longer present: 120 samples
- **set_notes** slide s2 / notes: school audience: a question instead of a technical problem statement, same two facts
  - before: Set up why label scarcity is the real constraint, not model size. The number to keep in mind is 120, because every result later is conditional on it. If asked why not label more, the paper simply fixes the budget to make the question sharp.
  - after: Start with a question school students can picture: how many examples does a computer need before it can recognise a landslide? The paper deliberately limits itself to 120 examples. Use a photo of a hillside if you have one, and keep this sl
  - source: E003.2, E003.3
- **delete_slide** slide s4: the data-split details are too technical for school visitors (kept in the paper and the backup table)
  - before: 120 samples, a 70/30 split and a 312 km2 study area / Study area of 312 km2 in an invented catchment / 120 labelled samples: 48 landslide, 72 non-landslide / 70% of samples for training, 30% for testing / Source: Sec. 2, p.2
  - after: (deleted)
- **set_title** slide s7 / Title 1: the limitation slide is given in Chinese for the visiting teacher; numbers 76 and 15 unchanged
  - before: Accuracy falls to 76% where vegetation is sparse
  - after: 植被稀疏的地方，精度会降到 76%
  - source: E006.2, E006.3
- **set_bullets** slide s7 / Content Placeholder 2: the limitation slide is given in Chinese for the visiting teacher; numbers 76 and 15 unchanged
  - before: Trained on a single catchment / Accuracy drops to 76% where vegetation cover is below 15% / Transfer to other catchments needs testing
  - after: 模型只在单一流域上训练 / 植被覆盖度低于 15% 时，精度降到 76% / 能否推广到其他流域，还需要检验
  - source: E006.2, E006.3
- **set_notes** slide s7 / notes: the limitation slide is given in Chinese for the visiting teacher; numbers 76 and 15 unchanged
  - before: Say plainly that the model has seen one catchment only. The authors suggest optical features separate poorly on bare ground, which is an explanation, not a tested cause. This is the boundary of the claim and should get time. /  / Transition: To
  - after: 请用中文向带队老师说明：这个模型只见过一个流域，所以不能直接推广；植被覆盖度低于百分之十五时精度明显下降，作者认为是裸露地表上光学特征区分度不够，但这只是解释。这一页是结论的边界，要多花一点时间。
  - source: E006.2, E006.3
- **insert_slide** slide n1: one backup table requested by the task
  - before: (new slide, layout 'Two Content')
  - after: Backup: accuracy and recall of each model | Fused model: 91.2% accuracy and 88% recall
  - source: E005.2, E005.3
- **abandon** slide s5: the refused demonstration edit (95.0% is not in the paper) is withdrawn; the original numbers on this slide are correct and stay

## v001-rejected (2026-11-30T07:18:35Z)

- REJECTED set_bullets slide s5 (deck left unchanged): FACT_DROPPED: numbers of the original text are missing from the new text: 79.3, 84.7, 91.2 (keep them, or declare ; NUMBER_UNSOURCED: new numbers 95 are neither in the original text nor in the cited source (add `source: @anchor`, or r

