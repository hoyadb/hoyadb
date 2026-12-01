---
id: CMP-0004
title: Link card
type: component
status: draft
owner: contact@btk-consulting.fr
created: 2026-11-04
updated: 2026-11-26
parents: [UX-0003]
tags: [TOK-0001, design-system, documentation]
---

# CMP-0004: Link card
A whole-card link with an action title and one-sentence description, laid out
in a `.cards` grid. Used for primary reading paths, for example on the home page.

```html
<div class="cards">
<a class="card" href="getting-started.html"><strong>Start with a working database →</strong><span>Follow a complete JavaScript Todo app…</span></a>
</div>
```

## Props
| Name | Type | Required | Default |
| --- | --- | --- | --- |
| `href` | local page link | yes | — |
| `title` | verb-led action ending in " →" | yes | — |
| `description` | one sentence | yes | — |

## Events
None; native link activation.

## Slots
None.

## Visual states
- Default: `color.surface.subtle` background, `color.border.subtle` border, `radius.large`, `space.card-padding`;
  title in `color.accent.default`, description in `color.text.muted`.
- Focus: `color.focus.ring` outline (shared link rule).
- Grid: two equal columns with `space.card-gap`; one column at or below
  `layout.breakpoint-narrow`.

- Hover: `color.accent.default` border on the existing subtle surface.
- Primary (`.card-primary`): the homepage getting-started card uses
  135-degree `color.brand.*` mint–cyan gradient and dark `color.accent.on-accent`
  title/body; hover uses `color.accent.hover` on the border. Its structure and native link stay the same.
- Print: primary card text uses `color.print.text` on `color.print.paper`, without gradient fill, including hover.

## Accessibility contract
- One native `<a>` per card; its accessible name is the title plus description.
- Do not nest links or buttons inside a card.
- The title states the destination action, so the link makes sense out of
  context (SC 2.4.4).

## Tokens
`color.text.default`, `color.text.muted`, `color.accent.default`,
`color.border.subtle`, `color.focus.ring`, `color.brand.*`, `color.accent.on-accent`,
`color.print.*`, `radius.large`,
`space.card-padding`, `space.card-gap`, `layout.breakpoint-narrow`
