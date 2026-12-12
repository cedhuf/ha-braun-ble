---
version: 1
slug: "frontend-src-panel-svelte"
primary_target: "frontend/src/Panel.svelte"
related_targets: []
---

## Scope

Local Health sidebar panel (HA custom panel, also the standalone PWA later). Mode: Operate.

## Audience and task

Household members on a phone or desktop: see everyone's latest readings, then open one person to follow their values over time (fever night, daily blood pressure, doctor visit). Admin setup pages (sources, devices) come later.

## Direction contract

THESIS: A household health board, not a dashboard of tiles. Home is the family board; each person opens into a bedside chart (metrics as lanes on one shared time axis) with a regularity calendar under it. Refuses the default grid of metric cards with sparklines.

OWN-WORLD: The user's HA theme only: HA CSS variables for ground, cards, text, dividers and the primary colour; HA's body font. Our own components. Values in tabular figures, units smaller and secondary. No alarm colours, no gradients, no glass.

STORY: The visitor sees who in the household has been measured and how recently, taps a person, reads their latest values and their course over the chosen range, and knows when a value is a raw reading or an aggregate.

FIRST VIEWPORT: Toolbar (menu button on narrow, title "Local Health"). Family board: one column per person (HA persons plus people without an account), avatar and name as column head, the current user's column first and marked; one row per metric that has data, cell = latest value, unit, age. Empty household or no data: calm empty state in place of the rows, saying how readings will arrive.

FORM: Mix chosen by Cédric of dealt structures 4 (family board, home), 1 (bedside chart lanes, person page) and 7 (regularity calendar, person page). seed:c010dae2709b2b35

SIGNATURE: Age as ink: each value carries its age ("20 min", "3 j"), and stale values recede in emphasis, so the freshest reading reads first without colour coding.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance

## Undecided

Sources and Devices pages; chart lanes and calendar are built when real data exists (no demo data, decided 2026-12-12).
