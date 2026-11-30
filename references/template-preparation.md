# Preparing a template so that adaptation works well

* Provide a real master with layouts for: title, title + content, two content (text + media), title only, section header. Layouts the template lacks are replaced by the nearest one and listed.
* Put fonts in the **theme** (major / minor, Latin + East Asian), colours in the theme colour scheme. Do not rely on explicit fonts in layouts: the adaptation inherits whatever the theme says.
* Keep footer and slide-number placeholders on the layouts that should show them; the footer text is `footer` from the workorder or the deck's own short title.
* Placeholder boxes decide the text area: leave room for 5-6 bullets at the body size; the tool steps the size down to 60% at most and reports it.
* A media area (second content placeholder or a picture placeholder) is used for figures, tables and charts; without it the content placeholder is split on the slide and the deviation is recorded.
* Fonts must exist on the machine that renders: the render check lists fonts that were substituted (`FONT_SUBSTITUTED`) because that is where layout drift comes from.
* `.potx` templates are accepted (converted in memory); a template with sample slides is fine, the samples are removed.
* The starting deck: one slide = one idea works best; charts must be native charts (not pictures) to stay editable; SmartArt and grouped shapes are not carried over.
