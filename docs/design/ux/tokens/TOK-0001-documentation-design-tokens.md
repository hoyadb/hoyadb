---
id: TOK-0001
title: hoyadb documentation design tokens
type: tokens
status: draft
owner: contact@btk-consulting.fr
created: 2026-11-04
updated: 2026-11-26
parents: [UX-0003]
tags: [design-system, documentation, public-html, accessibility]
---

# TOK-0001: hoyadb documentation design tokens

The visual decisions of hoyadb's only rendered interface, the public HTML
documentation (UX-0003, SPEC-0041, SPEC-0043). The tokens define the validated
mint–cyan gradient identity, dark neutral
reading surfaces and compact rounded panels implemented in
`docs/public/assets/style.css`. The [design system overview](../README.md)
explains principles and how to change them.

## Source file
[`TOK-0001-documentation.tokens.json`](TOK-0001-documentation.tokens.json), in
the W3C Design Tokens Format Module (DTFM). The stylesheet remains handwritten;
it does not consume the token file at build time. CSS custom properties exist for
`--ink`, `--muted`, `--accent`, `--accent-hover`, `--on-accent`, `--line`,
`--paper`, `--soft`, `--code`, `--radius`, `--control`, `--intro-padding`,
`--focus`, `--brand-*`, `--print-*` and `--syntax-*`; other values are literals in
`style.css`. Changing either file requires changing the other in the same change.

## Tokens
Contrast ratios were computed with the WCAG 2.2 relative-luminance formula on
2026-11-26. Text pairs must reach 4.5:1 (SC 1.4.3); control boundaries and focus
indicators must reach 3:1 (SC 1.4.11).

| Name | Type | Value | CSS | Description |
| --- | --- | --- | --- | --- |
| `color.text.default` | color | `#eef2f6` | `--ink` | Body text and headings on dark reading surfaces. 17.28:1 page / 16.00:1 subtle. |
| `color.text.muted` | color | `#a5b0be` | `--muted` | Lead, captions, footer and navigation groups. 8.84:1 page / 8.19:1 subtle. |
| `color.accent.default` | color | `#62e2cc` | `--accent` | Solid links, labels, current navigation rule and callouts. 12.28:1 page / 11.37:1 subtle. |
| `color.accent.hover` | color | `#9af5bd` | `--accent-hover` | Solid link hover. 14.96:1 page / 13.86:1 subtle. |
| `color.accent.on-accent` | color | `#0b0d12` | `--on-accent` | Dark text on the primary mint–cyan gradient. |
| `color.surface.page` | color | `#0b0d12` | `--paper` | Dark neutral page, input and skip-link background. |
| `color.surface.subtle` | color | `#12171e` | `--soft` | Sidebar, cards, table headings, inline code and callouts. |
| `color.border.subtle` | color | `#2a3441` | `--line` | Decorative dividers and card outlines. |
| `color.border.control` | color | `#6b7c91` | `--control` | Search boundary on page and subtle surfaces. 4.55:1 page / 4.21:1 subtle. |
| `color.focus.ring` | color | `#9af5bd` | `--focus` | Keyboard focus outline. 14.96:1 page / 13.86:1 subtle. |
| `color.code.background` | color | `#080b10` | `--code` | Darkest reading surface for source. |
| `color.code.text` | color | `#e3f1e9` | `literal` | Plain selectable source. 16.91:1 on code. |
| `color.syntax.keyword` | color | `#d8b4fe` | `--syntax-keyword` | Keywords on code.background (UX-0003). 11.15:1 on code. |
| `color.syntax.string` | color | `#a7f3a1` | `--syntax-string` | String literals on code.background. 14.99:1 on code. |
| `color.syntax.comment` | color | `#afbdb5` | `--syntax-comment` | Comments on code.background. 10.11:1 on code. |
| `color.syntax.number` | color | `#f6c177` | `--syntax-number` | Numeric literals on code.background. 12.02:1 on code. |
| `color.syntax.type` | color | `#8bd5ff` | `--syntax-type` | Type names on code.background. 12.25:1 on code. |
| `color.syntax.callable` | color | `#f5b4d2` | `--syntax-callable` | Function and method names on code.background. 11.58:1 on code. |
| `color.syntax.punctuation` | color | `#dce5df` | `--syntax-punctuation` | Punctuation on code.background. 15.31:1 on code. |
| `color.brand.mint` | color | `#9af5bd` | `--brand-mint` | Gradient start at 0%. 14.96:1 with primary text. |
| `color.brand.turquoise` | color | `#39e0c3` | `--brand-turquoise` | Gradient middle at 50%. 11.68:1 with primary text. |
| `color.brand.cyan` | color | `#40afff` | `--brand-cyan` | Gradient end at 100%. 8.14:1 with primary text. |
| `color.print.text` | color | `#17212b` | `--print-ink` | Printed article text. 16.29:1 on paper. |
| `color.print.paper` | color | `#ffffff` | `--print-paper` | Printed page background. |
| `font.family.sans` | fontFamily | `system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif` | literal | All prose and interface text |
| `font.family.mono` | fontFamily | `ui-monospace, SFMono-Regular, Consolas, monospace` | literal | Code blocks |
| `font.size.base` | dimension | `16px` | literal | Root size |
| `font.size.code` | dimension | `13px` | literal | Code above the narrow breakpoint |
| `font.size.code-narrow` | dimension | `12px` | literal | Code at or below the narrow breakpoint |
| `font.weight.regular` | fontWeight | `400` | literal | Body text |
| `font.weight.label` | fontWeight | `650` | literal | Form labels, brand name and current navigation |
| `font.weight.heading` | fontWeight | `650` | literal | Page title |
| `font.weight.strong` | fontWeight | `750` | literal | Eyebrow |
| `font.line-height.body` | number | `1.7` | literal | Body text |
| `font.line-height.code` | number | `1.75` | literal | Code at every width |
| `font.line-height.title` | number | `1.15` | literal | Page title |
| `font.line-height.heading` | number | `1.35` | literal | Section heading |
| `radius.large` | dimension | `12px` | `--radius` | Cards, code blocks |
| `radius.medium` | dimension | `8px` | literal | Callout trailing corners |
| `radius.control` | dimension | `8px` | literal | Search input |
| `radius.inline` | dimension | `4px` | literal | Inline code |
| `radius.pill` | dimension | `20px` | literal | Version badge |
| `focus.width` | dimension | `3px` | literal | Focus outline width |
| `focus.offset` | dimension | `4px` | literal | Focus outline offset |
| `space.intro-padding` | dimension | `32px` | `--intro-padding` | Homepage panel padding |
| `space.card-gap` | dimension | `16px` | literal | Gap between cards |
| `space.card-padding` | dimension | `22px` | literal | Card, callout and wide code padding |
| `space.code-padding-narrow` | dimension | `15px` | literal | Narrow code padding |
| `space.gutter-narrow` | dimension | `20px` | literal | Narrow page gutter |
| `layout.max-width` | dimension | `1440px` | literal | Sidebar plus article grid |
| `layout.sidebar-width` | dimension | `270px` | literal | Sidebar column |
| `layout.article-max-width` | dimension | `1110px` | literal | Article column |
| `layout.header-min-height` | dimension | `80px` | literal | Site header |
| `layout.breakpoint-narrow` | dimension | `760px` | literal | Single-column layout threshold |

## Type scale
DTFM dimensions accept only `px` and `rem`, so these relative and fluid values
stay in this table. They are part of the token set and follow the same change rule.

| Style | Size | Weight | Line height | Tracking | Other |
| --- | --- | --- | --- | --- | --- |
| Page title (h1) | `clamp(2rem, 3.5vw, 3.4rem)` | 650 | 1.15 | `-0.045em` | wraps anywhere |
| Section heading (h2) | `1.45rem` | 700 (browser default) | 1.35 | `-0.025em` | wraps anywhere |
| Subheading (h3) | `1.07rem` | 700 (browser default) | inherited | none | wraps anywhere |
| Lead | `1.14rem` | 400 | 1.7 | none | muted, max `70ch` |
| Body / list item | `1rem` | 400 | 1.7 | none | max `78ch` |
| Brand name | `1.4rem` | 650 | inherited | `-0.045em` | — |
| Eyebrow | `0.7rem` | 750 | inherited | `0.15em` | uppercase, accent |
| Sidebar group heading | `0.7rem` | 700 (browser default) | inherited | `0.13em` | uppercase, muted |
| Sidebar link | `0.84rem` | 400 (650 current) | inherited | none | — |
| Table | `0.85rem` | 400 | inherited | none | — |
| Inline code | `0.87em` | 400 | inherited | none | subtle background |
| Caption | `0.75rem` | 400 | inherited | none | muted |
| Footer | `0.73rem` | 400 | inherited | none | muted |

Homepage title width is `16ch`. Sidebar links use `7px 12px` padding, a `3px`
leading rule and `8px` trailing corners. The SVG mark is 34 × 44 px. These are
component-local values documented in CMP-0001.

## Validated identity — 2026-11-26
The operator selected the mint–cyan concept after reviewing the botanical and
monochrome explorations. This supersedes the earlier Monstera-inspired pale
panels and organic corners. The initial research remains recorded in SPEC-0041
and the append-only decision log.

`docs/public/assets/hoyadb-mark.svg` is the local vector rendition of the
selected h/leaf/database symbol. The same mark supplies the header and favicon.
Its gradient runs top-left to bottom-right through mint (0%), turquoise (50%)
and cyan (100%). CSS uses the same three stops at 135 degrees on the primary
reading card and the decorative 3 px homepage panel rule. The wordmark and
article text stay solid. The introduction transitions from subtle to page
surface; contrast is checked on both endpoints. No animations or remote assets.

`test_design.py` checks text, focus and control contrast on both surfaces, CSS
and token parity, the local SVG stops, and dark primary text at 101 samples of
each half of the sRGB gradient. `test_highlight.py` measures syntax colors on
the actual code background. Print uses the print text/paper pair, strips
panel/card gradients and renders code as dark text. Browser checks inspect the
actual rendering, local logo load, focus, search, reflow and print states.

## Consumers
- [CMP-0001](../components/CMP-0001-documentation-page-shell.md) — page shell.
- [CMP-0002](../components/CMP-0002-documentation-search.md) — search.
- [CMP-0003](../components/CMP-0003-code-example.md) — code example.
- [CMP-0004](../components/CMP-0004-link-card.md) — link card.
- [CMP-0005](../components/CMP-0005-callout.md) — callout.
