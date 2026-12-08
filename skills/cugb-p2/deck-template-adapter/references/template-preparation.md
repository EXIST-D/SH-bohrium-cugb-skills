# Preparing a template so that adaptation works well

* Provide a real master with layouts for: title, title + content, two content (text + media), title only, section header. Layouts the template lacks are replaced by the nearest one and listed.
* Put fonts in the **theme** (major / minor, Latin + East Asian), colours in the theme colour scheme. Do not rely on explicit fonts in layouts: the adaptation inherits whatever the theme says.
* Keep footer and slide-number placeholders on the layouts that should show them; the footer text is `footer` from the workorder or the deck's own short title.
* Placeholder boxes decide the text area: leave room for 5-6 bullets at the body size; the tool steps the size down to 60% at most and reports it.
* A media area (second content placeholder or a picture placeholder) is used for figures, tables and charts; without it the content placeholder is split on the slide and the deviation is recorded.
* Fonts must exist on the machine that renders: the render check lists fonts that were substituted (`FONT_SUBSTITUTED`) because that is where layout drift comes from.
* `.potx` is accepted. For templates with sample slides, adaptation retains the verified design and fills the selected layout with source content. For a single example, name institutional artwork `logo`, `wordmark`, `letterhead` or `watermark` so it can be identified away from the margins.
* Use a `map` block with `slide: s2` and `prototype: 3` to use the layout and approved design of template page 3 for source slide `s2`. Add `keep_shapes: 7, 10` to name the exact native template objects by their top-level PowerPoint IDs. Use `python-pptx` to read each shape's `shape_id` and `name` on the selected page. The selector retains the prototype's own background. If `layout:` is also given, its resolved template layout must be the prototype's layout.
* The starting deck can contain native charts, merged-cell tables and grouped diagrams with internal connectors. Group connectors can remain attached to a retained title or identifiable transferred shape. Unsupported objects, including SmartArt and unresolved endpoints, are reported for review.

### Figure and table captions

Keep figure and table captions in their own editable text boxes near the source object. A short caption such as "Figure 2. North-facing field site" can use PowerPoint's default shape name when it is horizontally aligned with exactly one nearby object. The adapter reserves space below a figure or on the original side of a table and records the association in `mapping.json`. Ordinary references such as "Figure 2 shows the site" stay at their scaled positions. Name an intentional slide-level caption "Caption ..." when it belongs to the whole media area.
