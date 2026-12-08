# Export presets and what the checks mean

| need | how |
|-|-|
| journal single column ~85 mm / double ~180 mm | `width_mm: 85` or `180` in the figure block; the check prints the smallest text in pt at that width and the width at which it reaches the minimum |
| 300 / 600 dpi PNG | `dpi: 600`; the file carries the dpi; `png_size_px` is in `result.json` |
| vector | `figure.svg` (layered, text as `<text>`) and `figure.pdf` (vector drawing, text selectable, TTF fonts embedded) are always written |
| TIFF | write `TIFF` or `tiff` in the work order text (or `CMYK`): `figure.tiff` (LZW) is added; CMYK is a naive conversion without ICC profile and is listed in `exceptions` |
| EPS | needs ghostscript (`gs`); otherwise listed in `exceptions` and the vector PDF / SVG stand in |
| minimum font | `min_font_pt: 6` (default); `SMALL_TEXT_AT_PRINT_SIZE` when text would print smaller |
| fonts | Latin text uses Arial / Liberation Sans / DejaVu Sans (whatever `probe` finds); Chinese / Japanese text needs a CJK font (Noto Sans CJK, PingFang, Heiti ...); without one `CJK_FONT_MISSING` is an error |
| colour | sRGB; palette Okabe-Ito (colour-blind safe); series differ by shape as well as colour; text contrast >= 4.5:1 is checked on node boxes |

PNG and PDF are produced by the skill's own renderers from the same scene as the SVG, so all three agree; an SVG that came with the task is exported through rsvg-convert / inkscape / LibreOffice when present, otherwise through pymupdf (fonts replaced by Times - flagged in the record).

Set `width_mm`, `dpi`, and `min_font_pt` in the workorder's `export` object when available. Structured values take priority over measurements mentioned in prose. For newly drawn figures, use matching figure-block settings when specifying these values explicitly.
