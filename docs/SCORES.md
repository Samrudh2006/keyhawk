# Lighthouse scores

Measured on the live page with Lighthouse (the version is in the row: 12 on 2026-12-24, 13.9.1 on 2027-01-02), mobile emulation, Moto G, 4x CPU throttle, simulated slow 4G), headless Chrome, cold load. One run per page; the numbers are a single sample, not an average.

Page: https://samrudh2006.github.io/keyhawk/

| run | performance | accessibility | best practices | SEO | CLS |
|---|---|---|---|---|---|
| before the 2026-12-24 pass | 100 | 97 | 96 | 100 | 0.014 |
| 2026-12-24, Lighthouse 12 | 100 | 100 | 100 | 100 | 0.014 |
| 2027-01-02, Lighthouse 13.9.1 | 100 | 91 | 100 | 100 | 0.02 |

2026-12-24: Largest Contentful Paint 1.44s, Total Blocking Time 0ms, Cumulative Layout Shift 0.014.

2027-01-02: Largest Contentful Paint 1.71s, Total Blocking Time 20ms, Cumulative Layout Shift 0.02. Recorded in `bench/results/lighthouse-2027-01-02.json` with the failing audits and their selectors.

The row above this one used to say "current", which was true on the day it was taken and was not true by January: the page had gained a comparison section, a generated claim block and a sixteen-repository table. It is a dated record now, and so is the row beside it.

**Accessibility fell from 100 to 91, and the fall is named rather than averaged.** Three audits fail today: `color-contrast` (7 instances - the hero note at 3.12:1, the face-list items at 2.63:1, and their links at 3.6:1), `heading-order` (1 instance: a mechanism heading inside `ol.mech`), and `target-size` (6 instances, the 10px carousel dots). Part of the gap is the tool rather than the page: `target-size` is a stricter audit in Lighthouse 13 than in 12. The contrast and heading-order failures are not, and they are open work rather than accepted cost.

## What these numbers do not claim

- A single cold run. Re-running moves each score by a point or two; treat a one-point difference as noise, not a change.
- Mobile emulation only. Desktop scores are higher and are not shown here.
- Lighthouse measures the page, not the tool. A 100 here says the page loads fast and is marked up correctly. It says nothing about whether the analyser behind it is right, which is what the measured tables on the page are for.
