<script>
  import Icon from "./Icon.svelte";
  import Spark from "./Spark.svelte";
  import { LOOKS, age, cell, sparkOf, status, summary } from "./readings.js";

  // One metric of one person: icon and name, latest value, a small chart of the period, a one-line summary.
  // fill: the chart takes whatever height the tile is given, at least height.
  let { row, personId, latest, points, span, now, t, lang, onOpen = null, spark = null, foot = null, height = 44, fill = false, action = null } = $props();
  let box = $state(0);
  const count = $derived((points[row.metrics[0]] ?? []).length);

  const reading = $derived(cell(latest, personId, row, lang));
  const values = $derived(row.metrics.map((m) => latest.find((r) => r.person_id === personId && r.metric === m)?.value ?? null));
  const badge = $derived(reading && status(row, values, reading.at.getTime(), now));
  const chart = $derived(spark ?? sparkOf(row, points));
  const color = $derived(`var(--lh-${(LOOKS[row.key] ?? [, "teal"])[1]})`);
  const note = $derived(foot ?? summary(row, points, span, t, lang));
</script>

{#if reading}
  <article class="tile">
    {#if onOpen}<button class="open" aria-label={t("openMetric", { name: t(row.key) })} onclick={onOpen}></button>{/if}
    <header>
      <Icon {row} />
      <h3>{t(row.key)}</h3>
      <time datetime={reading.at.toISOString()} title={reading.at.toLocaleString(lang)}>{age(reading.at, now, t).text}</time>
      {@render action?.()}
    </header>
    <p class="value">{reading.value}{#if reading.unit}<span class="unit">{reading.unit}</span>{/if}</p>
    {#if fill}
      <div class="chart" style:min-height="{height}px" bind:clientHeight={box}>
        <div class="inner">
          {#if chart}<Spark kind={chart.kind} data={chart.data} {color} height={Math.max(box, height)} />{:else}<p class="empty">{t(count ? "oneReadingIn" : "noReadingIn", { span })}</p>{/if}
        </div>
      </div>
    {:else if chart}<Spark kind={chart.kind} data={chart.data} {color} {height} />{:else}<div style:height="{height}px"></div>{/if}
    <p class="foot">
      {#if badge}<span class="badge {badge.tone}">{t(badge.key)}</span>{/if}
      <span class="note">{note}</span>
    </p>
  </article>
{/if}

<style>
  .tile {
    position: relative;
    display: flex;
    flex-direction: column;
    min-width: 0;
    padding: 16px;
    border-radius: var(--lh-radius);
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
  .open {
    position: absolute;
    inset: 0;
    z-index: 1;
    padding: 0;
    border: 0;
    border-radius: inherit;
    background: none;
    cursor: pointer;
  }
  .open:hover {
    background: color-mix(in srgb, var(--primary-text-color) 3%, transparent);
  }
  header {
    display: flex;
    align-items: center;
    gap: 8px;
    height: 28px;
  }
  h3 {
    flex: 1;
    min-width: 0;
    margin: 0;
    overflow: hidden;
    font-size: 0.875rem;
    font-weight: 500;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  time {
    font-size: 0.75rem;
    color: var(--secondary-text-color);
    white-space: nowrap;
  }
  .value {
    display: flex;
    align-items: baseline;
    gap: 4px;
    margin: 14px 0 12px;
    font-size: 1.875rem;
    font-weight: 600;
    line-height: 34px;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .unit {
    font-size: 0.875rem;
    font-weight: 400;
    letter-spacing: 0;
    color: var(--secondary-text-color);
  }
  .chart {
    position: relative;
    flex: 1;
  }
  .inner {
    position: absolute;
    inset: 0;
  }
  .empty {
    display: grid;
    place-items: center;
    height: 100%;
    margin: 0;
    border-radius: 12px;
    background: color-mix(in srgb, var(--primary-text-color) 4%, transparent);
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
    text-align: center;
  }
  .foot {
    display: flex;
    align-items: center;
    gap: 6px;
    min-height: 30px;
    margin: auto 0 0;
    padding-top: 10px;
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  .note {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  .badge {
    flex: none;
    height: 20px;
    padding: 0 8px;
    border-radius: 999px;
    font-size: 0.6875rem;
    font-weight: 600;
    line-height: 20px;
  }
  .ok {
    background: color-mix(in srgb, var(--lh-green) 14%, transparent);
    color: var(--lh-green);
  }
  .mid {
    background: color-mix(in srgb, var(--lh-amber) 18%, transparent);
    color: var(--lh-amber);
  }
  .hot {
    background: color-mix(in srgb, var(--lh-orange) 16%, transparent);
    color: var(--lh-orange);
  }
</style>
