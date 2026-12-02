# Accessibility Audit — WCAG 2.1 A/AA

**Date:** 2026-12-01
**Scope:** the Duckling web app (`frontend/`) in the dark and light themes, plus a spot check of the documentation site.
**Standard:** WCAG 2.1 levels A and AA.

## Result

After the fixes below, the automated checks report no violations on any audited
screen in either theme, and the manual checks listed under "What was checked"
pass.

This is not a conformance claim. No screen reader or other assistive technology
was used, and no one with a disability tested the app. See "Not covered".

## What was checked

| Check | Tool / method | Screens |
|-------|---------------|---------|
| WCAG 2.0/2.1 A and AA rules, plus best practices | axe-core 4.14 in a real browser (59 distinct rules passed) | All screens below, both themes |
| Text contrast (1.4.3) | Script that composites each text colour over its real background, including translucent layers axe cannot resolve | All screens, both themes |
| Form-control boundary contrast (1.4.11) | Script comparing each control's border and fill against the surface behind it | All screens, both themes |
| Reflow (1.4.10) | App loaded at 320 px and 375 px wide; any element wider than the viewport reported | Home, URL tab, all panels |
| Keyboard operation (2.1.1, 2.1.2, 2.4.3, 2.4.7) | Tab order, focus moving into and out of dialogs, Escape, visible focus ring | Header, dialogs |
| Character key shortcuts (2.1.4) | Shortcuts ignored while typing and with modifier keys; can be turned off | Whole app |

Screens audited: home (file upload), URL input, settings, history, statistics,
documentation panel, keyboard-shortcuts dialog, conversion error, and the
conversion result with every preview (Markdown rendered and raw, HTML, JSON)
and the Images, Tables and RAG Chunks tabs.

## Findings and fixes

| # | WCAG | Finding | Fix |
|---|------|---------|-----|
| 1 | 1.4.11 Non-text Contrast | Text inputs, selects, the URL textarea, the search field, sliders and off-state switches had boundaries at 1.4–2.5:1 against their surface | New `control` colour (at least 3:1 on every surface in both themes) for control borders; switches gained a border and a darker thumb |
| 2 | 1.4.11 / 2.4.7 | Focus ring used a fixed teal that is 2.5:1 on white | Focus ring uses a theme-aware colour |
| 3 | 1.4.3 Contrast | White text on the teal tab and button backgrounds was 2.5:1 | Dark text on all teal surfaces |
| 4 | 1.4.3 Contrast | Count badge on the active result tab was 4.35:1 | Lighter badge background |
| 5 | 1.4.3 Contrast | Label and description beside inactive settings were dimmed to 2.3–4.3:1 | Only the inactive control is dimmed; its text stays at full contrast |
| 6 | 1.3.1 / 4.1.2 | The folder file input had no accessible name | Both file inputs are labelled |
| 7 | 2.5.3 Label in Name | History entries and the "open docs site" link had `aria-label`s that did not contain their visible text | Names now come from the visible text, with screen-reader-only context added |
| 8 | 1.4.1 Use of Color | History entry status was shown only as a coloured dot | Status is also shown in words for entries that are not completed |
| 9 | 4.1.3 Status Messages | Conversion completion and failure were not announced | Persistent status region for completion; the error panel and upload validation errors are alerts |
| 10 | 2.4.1 Bypass Blocks | No way to skip the header | "Skip to main content" link, visible on focus |
| 11 | 1.4.10 Reflow | At 320 px the header was 552 px wide (horizontal scrolling) and the upload area's text was clipped | Header wraps onto a second row; upload area content wraps |
| 12 | 1.3.1 | The error screen's heading skipped a level (h1 to h3) | Now an h2 |
| 13 | 2.3.3 (AAA, done anyway) | Only some animations respected the reduced-motion setting | All Framer Motion and CSS animations and transitions honour it |
| 14 | 2.1.4 Character Key Shortcuts | New single-key shortcuts | Never fire while typing or with a modifier key held, and can be turned off (the setting is remembered) |
| 15 | 2.1.2 No Keyboard Trap (usability) | With focus inside the embedded documentation, Escape did not close the documentation panel | The docs frame passes Escape to the app; the embedded docs also follow the app's light/dark theme |

Light theme: built so that every text and control colour used in the dark theme
has a light counterpart with at least the same contrast level; verified by the
same checks.

### Documentation site (MkDocs Material)

Spot check of the English home page in both colour schemes.

| WCAG | Finding | Fix |
|------|---------|-----|
| 1.4.3 | White text on the stock teal header and table headers was 3.76:1; teal links on white were 3.76:1 | Darker teals in `docs/stylesheets/extra.css` |
| 1.4.3 | Cyan hover/focus accent on white was 2.33:1 | Darker accent in the light scheme |

## Known remaining issues

- **Docs site version selector** (2.5.3): the button's `aria-label` ("Select version") does not include the visible version number. This comes from the theme's version plugin.
- **Docs site code highlighting** (1.4.3): one syntax-highlight colour in the dark scheme is 4.48:1, just under 4.5:1.
- **Statistics chart**: the pages-per-second line chart has no text alternative for its data points.

## Not covered

- Screen readers (VoiceOver, NVDA, JAWS, TalkBack) and voice control were not used.
- Zoom to 200% and 400% and text-spacing overrides (1.4.4, 1.4.12) were not tested directly; reflow at 320 px covers the 400% case for layout only.
- The in-progress conversion screen and batch-conversion screens were not scanned (they are transient); their progress bars and live regions were reviewed in code only.
- Only the English UI was scanned. Translated strings can be longer and may wrap differently.
- Only one documentation page was checked.
- The docs-site colour fixes were verified by applying the same CSS to the already built site, not by scanning a fresh build.

## Re-running the automated checks

`axe-core` is a dev dependency of the frontend. Component-level axe checks run
with the unit tests (`npm test` in `frontend/`). Colour contrast needs real
layout, so it is checked in a browser: start the app, load
`/node_modules/axe-core/axe.min.js` from the dev server and run `axe.run()`
with the `wcag2a`, `wcag2aa`, `wcag21a` and `wcag21aa` tags on each screen in
both themes.
