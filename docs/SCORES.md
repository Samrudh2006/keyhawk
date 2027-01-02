# Lighthouse scores

Measured on the live page with Lighthouse (the version is in the row: 12 on 2026-12-24, 13.9.1 on 2027-01-02), mobile emulation, Moto G, 4x CPU throttle, simulated slow 4G), headless Chrome, cold load. One run per page; the numbers are a single sample, not an average.

Page: https://samrudh2006.github.io/keyhawk/

| run | performance | accessibility | best practices | SEO | CLS |
|---|---|---|---|---|---|
| before the 2026-12-24 pass | 100 | 97 | 96 | 100 | 0.014 |
| 2026-12-24, Lighthouse 12 | 100 | 100 | 100 | 100 | 0.014 |
| 2027-01-02, Lighthouse 13.9.1 | 100 | 91 | 100 | 100 | 0.02 |
| 2027-01-02, after the fixes (live) | 100 | 100 | 100 | 100 | 0.009 |

2026-12-24: Largest Contentful Paint 1.44s, Total Blocking Time 0ms, Cumulative Layout Shift 0.014.

2027-01-02: Largest Contentful Paint 1.71s, Total Blocking Time 20ms, Cumulative Layout Shift 0.02. Recorded in `bench/results/lighthouse-2027-01-02.json` with the failing audits and their selectors.

The row above this one used to say "current", which was true on the day it was taken and was not true by January: the page had gained a comparison section, a generated claim block and a sixteen-repository table. It is a dated record now, and so is the row beside it.

**Re-measured on the live page after the deploy, at build `60eb791`, the fixes hold: 100 in every category, Largest Contentful Paint 1.74s, Total Blocking Time 0ms, Cumulative Layout Shift 0.009.** The row above is the same day before the fixes, kept so the change is visible rather than absorbed.

**The three failures are fixed in the tree, and measured.** The hero note carried `--muted` at 80% opacity (3.12:1); it now carries `--soft`, which is 9.23:1 on the paper. The comparison column's items carried `--muted` at 70% (2.63:1) and their links `--accent` (3.60:1); both are `--soft` and `--accent-ink`, which are 9.23:1 and 7.22:1. The mechanism list gained an `h2` that is visually hidden, so its `h3`s no longer skip from the page's `h1`. The carousel dots keep their 10px visual and gained a 24px target drawn as padding. Served locally and measured with the same Lighthouse, accessibility is **100** with all three audits passing; the live row above is re-measured after the deploy, and until then this sentence is a measurement of the tree rather than of the site.

**Accessibility fell from 100 to 91, and the fall is named rather than averaged.** Three audits fail today: `color-contrast` (7 instances - the hero note at 3.12:1, the face-list items at 2.63:1, and their links at 3.6:1), `heading-order` (1 instance: a mechanism heading inside `ol.mech`), and `target-size` (6 instances, the 10px carousel dots). Part of the gap is the tool rather than the page: `target-size` is a stricter audit in Lighthouse 13 than in 12. The contrast and heading-order failures are not, and they are open work rather than accepted cost.

## What these numbers do not claim

- A single cold run. Re-running moves each score by a point or two; treat a one-point difference as noise, not a change.
- Mobile emulation only. Desktop scores are higher and are not shown here.
- Lighthouse measures the page, not the tool. A 100 here says the page loads fast and is marked up correctly. It says nothing about whether the analyser behind it is right, which is what the measured tables on the page are for.

## The console page, measured the same way

`console.html` is a second page a reader lands on, and it had never been measured. Same Lighthouse 13.9.1, same emulation, the tree served locally:

| run | performance | accessibility | best practices | SEO | CLS |
|---|---|---|---|---|---|
| console, 2027-01-02 | 69 | 100 | 81 | 100 | 0.013 |

Largest Contentful Paint 1.95s, Total Blocking Time 8,039ms. Recorded in `bench/results/lighthouse-2027-01-02-console.json`.

**The performance number is the Python runtime, and the page says so itself:** the console fetches about 10 MB from a CDN on first load and starts it in the tab, which is why Total Blocking Time is eight seconds and the score is 69. A page whose job is to run a scanner in the browser is not a page to judge by a load-time score, and this file records the number rather than omitting it.

**Two things were wrong and are fixed.** Accessibility was 98: `div.limits > h3` skipped from the page's `h1`, and it is an `h2` now, with the stylesheet rule moved with it - measured again, accessibility is 100 and `heading-order` passes. Best practices is 81 on one audit, `deprecations`, and that one is not ours to fix: it is `SharedArrayBuffer will require cross-origin isolation`, which the Python runtime asks for, not the page.
