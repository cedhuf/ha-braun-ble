<script>
  import { onDestroy, untrack } from "svelte";
  import { mdiChevronDown, mdiDeleteOutline } from "@mdi/js";
  import Chart from "./Chart.svelte";
  import Ranges from "./Ranges.svelte";
  import { formatValues, originLabel } from "./readings.js";

  let { hass, person, row, latest, isAdmin, t, lang } = $props();

  const PAGE = 100;
  const UNDO_MS = 5000;
  const dense = $derived(row.metrics[0] === "heart_rate");

  let days = $state(30);
  let points = $state({});
  let origins = $state([]);
  let items = $state([]);
  let more = $state(false);
  let open = $state(null);
  // { key, run, label, timer } of a deletion that can still be undone
  let pending = $state(null);

  const ws = (message) => untrack(() => hass.connection.sendMessagePromise(message));
  const base = $derived({ person_id: person.storeId });

  $effect(() => {
    latest; // a new reading reloads the chart and the sources
    ws({ type: "local_health/series", ...base, metrics: row.metrics, ...(days ? { days } : {}) }).then((p) => (points = p));
    ws({ type: "local_health/metric", ...base, metrics: row.metrics }).then((r) => (origins = r.origins));
  });

  $effect(() => {
    untrack(() => load(true));
  });

  // Blood pressure: the two halves of one reading share a time and a source.
  function group(rows) {
    if (row.metrics.length === 1) return rows.map((r) => ({ key: r.id, ids: [r.id], at: r.measured_at, values: [r.value], first: r }));
    const byKey = new Map();
    for (const r of rows) {
      const key = `${r.measured_at}|${r.origin}`;
      if (!byKey.has(key)) byKey.set(key, { key, ids: [], at: r.measured_at, values: row.metrics.map(() => null), first: r });
      const item = byKey.get(key);
      item.ids.push(r.id);
      item.values[row.metrics.indexOf(r.metric)] = r.value;
    }
    return [...byKey.values()];
  }

  async function load(reset) {
    const before = reset || !items.length ? {} : { before: items.at(-1).at };
    if (dense) {
      const rows = await ws({ type: "local_health/hours", ...base, metric: row.metrics[0], limit: PAGE, ...before });
      const next = rows.map((h) => ({ key: `h${h.hour}`, hour: h.hour, at: h.hour, values: [h.mean], h }));
      items = reset ? next : [...items, ...next];
      more = rows.length === PAGE;
    } else {
      const rows = await ws({ type: "local_health/readings", ...base, metrics: row.metrics, limit: PAGE * row.metrics.length, ...before });
      const next = group(rows);
      items = reset ? next : [...items, ...next];
      more = rows.length === PAGE * row.metrics.length;
    }
  }

  // Grouped by day for the list headers.
  const days_ = $derived.by(() => {
    const out = [];
    for (const item of items) {
      if (pending?.key === item.key) continue;
      const label = new Date(item.at).toLocaleDateString(lang, { weekday: "long", day: "numeric", month: "long", year: "numeric" });
      if (out.at(-1)?.label !== label) out.push({ label, items: [] });
      out.at(-1).items.push(item);
    }
    return out;
  });

  const time = (ms) => new Date(ms).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  const date = (ms) => new Date(ms).toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" });
  const unit = $derived(row.duration ? "" : row.unit);

  const stats = $derived.by(() => {
    const series = row.metrics.map((m) => (points[m] ?? []).map(([, v]) => v));
    if (!series[0]?.length) return null;
    const pick = (f) => series.map((values) => (values.length ? f(values) : null));
    return {
      min: pick((v) => Math.min(...v)),
      mean: pick((v) => v.reduce((a, b) => a + b, 0) / v.length),
      max: pick((v) => Math.max(...v)),
    };
  });

  function flush() {
    if (!pending) return;
    clearTimeout(pending.timer);
    pending.run();
    pending = null;
  }

  function remove(item) {
    flush();
    const run = () =>
      dense
        ? ws({ type: "local_health/hours/delete", ...base, metric: row.metrics[0], hour: item.hour })
        : ws({ type: "local_health/readings/delete", ids: item.ids });
    open = null;
    pending = { key: item.key, run, timer: setTimeout(flush, UNDO_MS) };
  }

  function undo() {
    clearTimeout(pending.timer);
    pending = null;
  }

  onDestroy(flush);

  const extras = (r) => Object.entries(r.extra ?? {}).filter(([k]) => !["app", "daily", "entity_id"].includes(k));
</script>

<Ranges bind:days {t} />

<section class="card">
  {#if row.metrics.some((m) => points[m]?.length)}
    <Chart {row} {points} {days} {t} {lang} height={260} />
  {:else}
    <p class="none">{t("noPeriod")}</p>
  {/if}
  {#if stats}
    <dl class="stats">
      {#each [["statMin", stats.min], ["statMean", stats.mean], ["statMax", stats.max]] as [key, values] (key)}
        <div><dt>{t(key)}</dt><dd>{formatValues(row, values, lang)} <span class="unit">{unit}</span></dd></div>
      {/each}
    </dl>
  {/if}
</section>

{#if origins.length}
  <h2>{t("sources")}</h2>
  <ul class="list">
    {#each origins as o (o.origin)}
      <li class="origin">
        <span class="name">{originLabel(o.origin, t)}</span>
        <span class="meta">
          {t(dense ? "samplesCount" : "readingsCount", { n: new Intl.NumberFormat(lang).format(o.count) })} · {t("span", { from: date(o.first), to: date(o.last) })}
        </span>
      </li>
    {/each}
  </ul>
{/if}

<h2>{t(dense ? "hoursTitle" : "readingsTitle")}</h2>
{#each days_ as day (day.label)}
  <h3>{day.label}</h3>
  <ul class="list">
    {#each day.items as item (item.key)}
      <li>
        <button class="line" aria-expanded={open === item.key} onclick={() => (open = open === item.key ? null : item.key)}>
          <span class="time">{row.daily ? "" : time(item.at)}</span>
          <span class="value">{formatValues(row, item.values, lang)} <span class="unit">{unit}</span></span>
          <span class="from">
            {#if dense}{t("hourRange", { min: formatValues(row, [item.h.min], lang), max: formatValues(row, [item.h.max], lang) })}{:else}{originLabel(item.first.origin, t)}{/if}
          </span>
          <svg class="chevron" class:up={open === item.key} viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronDown} /></svg>
        </button>
        {#if open === item.key}
          <div class="detail">
            <dl>
              {#if dense}
                <div><dt>{t("samples")}</dt><dd>{new Intl.NumberFormat(lang).format(item.h.count)}</dd></div>
                <div><dt>{t("sources")}</dt><dd>{item.h.sources.map((s) => originLabel(s, t)).join(", ")}</dd></div>
              {:else}
                <div><dt>{t("source")}</dt><dd>{originLabel(item.first.origin, t)}</dd></div>
                {#if item.first.device_id}<div><dt>{t("device")}</dt><dd>{item.first.device_id}</dd></div>{/if}
                <div><dt>{t("received")}</dt><dd>{date(item.first.received_at)} {time(item.first.received_at)}</dd></div>
                {#each extras(item.first) as [k, v] (k)}
                  <div><dt>{k}</dt><dd>{typeof v === "object" ? JSON.stringify(v) : v}</dd></div>
                {/each}
              {/if}
            </dl>
            {#if isAdmin}
              <button class="delete" onclick={() => remove(item)}>
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiDeleteOutline} /></svg>
                {t(dense ? "deleteHour" : "deleteReading")}
              </button>
            {/if}
          </div>
        {/if}
      </li>
    {/each}
  </ul>
{:else}
  <p class="none">{t("noReadings")}</p>
{/each}
{#if more}
  <button class="more" onclick={() => load(false)}>{t("showMore")}</button>
{/if}

{#if pending}
  <div class="toast" role="status">
    <span>{t(dense ? "hourDeleted" : "readingDeleted")}</span>
    <button onclick={undo}>{t("undo")}</button>
  </div>
{/if}

<style>
  .card,
  .list {
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .card {
    padding: 14px 16px;
  }
  .stats {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin: 12px 0 0;
    padding-top: 12px;
    border-top: 1px solid var(--divider-color);
  }
  .stats dt {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  .stats dd {
    margin: 2px 0 0;
    font-size: 1.0625rem;
    font-variant-numeric: tabular-nums;
  }
  .unit {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  h2 {
    margin: 28px 4px 8px;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--secondary-text-color);
  }
  h3 {
    margin: 18px 4px 6px;
    font-size: 0.8125rem;
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  h3::first-letter {
    text-transform: uppercase;
  }
  .list {
    margin: 0;
    padding: 0;
    list-style: none;
    overflow: hidden;
  }
  .list > li + li {
    border-top: 1px solid var(--divider-color);
  }
  .origin {
    display: grid;
    gap: 2px;
    padding: 12px 16px;
  }
  .name {
    font-size: 0.9375rem;
  }
  .meta {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  .line {
    display: grid;
    grid-template-columns: auto auto 1fr 20px;
    align-items: baseline;
    gap: 12px;
    width: 100%;
    padding: 12px 16px;
    font: inherit;
    text-align: left;
    color: var(--primary-text-color);
    background: none;
    border: 0;
    cursor: pointer;
  }
  .line:hover {
    background: color-mix(in srgb, var(--primary-text-color) 4%, transparent);
  }
  .time {
    white-space: nowrap;
    font-size: 0.875rem;
    font-variant-numeric: tabular-nums;
    color: var(--secondary-text-color);
  }
  .value {
    font-size: 1rem;
    font-variant-numeric: tabular-nums;
  }
  .from {
    overflow: hidden;
    font-size: 0.8125rem;
    text-align: right;
    text-overflow: ellipsis;
    white-space: nowrap;
    color: var(--secondary-text-color);
  }
  .chevron {
    align-self: center;
    width: 20px;
    height: 20px;
    fill: var(--secondary-text-color);
    transition: transform 0.15s;
  }
  .chevron.up {
    transform: rotate(180deg);
  }
  .detail {
    padding: 0 16px 14px;
  }
  .detail dl {
    display: grid;
    gap: 4px;
    margin: 0;
    font-size: 0.8125rem;
  }
  .detail dl div {
    display: flex;
    gap: 8px;
  }
  .detail dt {
    min-width: 6rem;
    color: var(--secondary-text-color);
  }
  .detail dd {
    margin: 0;
    overflow-wrap: anywhere;
  }
  .delete {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin-top: 10px;
    padding: 6px 12px 6px 8px;
    font: inherit;
    font-size: 0.875rem;
    color: var(--error-color);
    background: none;
    border: 1px solid color-mix(in srgb, var(--error-color) 40%, transparent);
    border-radius: 999px;
    cursor: pointer;
  }
  .delete svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
  .more {
    display: block;
    margin: 16px auto 0;
    padding: 8px 18px;
    font: inherit;
    font-size: 0.875rem;
    color: var(--primary-color);
    background: none;
    border: 1px solid var(--divider-color);
    border-radius: 999px;
    cursor: pointer;
  }
  .none {
    margin: 8px 4px;
    color: var(--secondary-text-color);
  }
  .toast {
    position: fixed;
    left: 50%;
    bottom: calc(16px + env(safe-area-inset-bottom));
    z-index: 5;
    display: flex;
    align-items: center;
    gap: 16px;
    padding: 10px 10px 10px 18px;
    color: var(--text-primary-color, #fff);
    background: var(--primary-text-color);
    border-radius: 999px;
    transform: translateX(-50%);
    box-shadow: 0 4px 16px rgba(0, 0, 0, 0.2);
  }
  .toast span {
    color: var(--card-background-color);
    font-size: 0.875rem;
  }
  .toast button {
    padding: 6px 12px;
    font: inherit;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--primary-color);
    background: var(--card-background-color);
    border: 0;
    border-radius: 999px;
    cursor: pointer;
  }
</style>
