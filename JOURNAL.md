# JOURNAL: profile-assets

> random notes on decisions, pivots, bugs, and whatever else is worth remembering later.
> newest stuff at the top.

## 2026-10-26: synced the project grid to the portfolio #decision

swapped out Enclave and Helm for TCG CABT Lab and VGC Rulebreak in slots 17 and 18 to match the portfolio, and renamed IMC Prosperity to TradeTell (keeping `IMC_Prosperity` as the ID so logo keys and card numbers stay put).

updated EconOS, Halberd, DataFest, TradeTell, and MicroMatch marks pinned to `sources.json`, fixed Halberd's signal from the declared `p50 <= 200 us` ceiling to the measured 2.6 us, and updated the tech table count to 13 after dropping Next.js.

## 2026-10-11: drew the unboxed stack schematic #decision

built the Stack section as unboxed connector branches in SVGator (`assets/stack/source.json`) to separate it visually from the project gallery, exporting static light/dark wide and mobile SVGs so GitHub Markdown preserves viewport/color-scheme media queries.

first preview looked too bland, so i swapped gray hairlines for colored routes, bumped logos from 22px to 34px on desktop (30px in 3 mobile columns), and split Web into frontend and backend/full-stack branches.
