<script>
  import Icon from "./Icon.svelte";
  import Spark from "./Spark.svelte";
  import { formatValues, rowOf } from "./readings.js";

  // A night in stages, on the dark card; the same zones on every night, so the card keeps its size.
  let { night, totals, minutes, hint = null, title = null, t, lang, onOpen, children } = $props();

  const row = rowOf("sleep_session");
  const STAGES = ["awake", "rem", "core", "deep"];
  const time = (ms) => new Date(ms).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  const parts = $derived(STAGES.filter((s) => totals[s]));
  const span = $derived(
    night?.segments.length ? `${time(night.segments[0][0])} ${t("to")} ${time(Math.max(...night.segments.map((s) => s[1])))}` : "",
  );
</script>

<article class="sleep">
  <button class="open" aria-label={t("openMetric", { name: t("sleep_session") })} onclick={onOpen}></button>
  <header>
    <Icon {row} />
    <h3>{title ?? t("lastNight")}</h3>
    <span class="when">{span}</span>
  </header>
  <div class="numbers">
    <p class="value">{minutes != null ? formatValues(row, [minutes], lang) : "–"}</p>
    {#each ["deep", "rem", "awake"] as stage (stage)}
      {#if totals[stage]}
        <p class="part"><span>{t(`stage_${stage}`)}</span>{formatValues(row, [totals[stage]], lang)}</p>
      {/if}
    {/each}
  </div>
  <div class="graph">
    {#if night}
      <Spark kind="stages" data={night.segments} height={112} />
    {:else if parts.length}
      <Spark kind="split" data={parts.map((s) => [s, totals[s]])} height={28} />
    {:else}
      <p>{hint ?? t(minutes == null ? "noNight" : "noStages")}</p>
    {/if}
  </div>
  <p class="legend">
    {#each night ? STAGES : parts as stage (stage)}<span style:--d="var(--lh-{stage})">{t(`stage_${stage}`)}</span>{/each}
  </p>
  {@render children?.()}
</article>

<style>
  .sleep {
    position: relative;
    display: flex;
    flex-direction: column;
    min-width: 0;
    padding: 16px;
    border-radius: var(--lh-radius);
    background: var(--lh-night);
    color: var(--lh-night-text);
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
    background: rgba(255, 255, 255, 0.04);
  }
  header {
    display: flex;
    align-items: center;
    gap: 8px;
    height: 28px;
  }
  header :global(.icon) {
    background: rgba(255, 255, 255, 0.12);
  }
  header :global(svg) {
    fill: var(--lh-night-accent);
  }
  h3 {
    flex: 1;
    margin: 0;
    font-size: 0.875rem;
    font-weight: 500;
  }
  .when {
    font-size: 0.75rem;
    color: var(--lh-night-muted);
  }
  .numbers {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: 8px 28px;
    margin: 14px 0 16px;
  }
  .value {
    margin: 0;
    font-size: 1.875rem;
    font-weight: 600;
    line-height: 34px;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
  }
  .part {
    display: grid;
    margin: 0;
    font-size: 1.125rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .part span {
    font-size: 0.75rem;
    font-weight: 400;
    color: var(--lh-night-muted);
  }
  .graph {
    display: flex;
    flex-direction: column;
    justify-content: center;
    height: 112px;
  }
  .graph p {
    margin: 0;
    font-size: 0.8125rem;
    color: var(--lh-night-muted);
    text-align: center;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 16px;
    min-height: 1lh;
    margin: auto 0 0;
    padding-top: 12px;
    font-size: 0.75rem;
    color: var(--lh-night-muted);
  }
  .legend span::before {
    content: "";
    display: inline-block;
    width: 8px;
    height: 8px;
    margin-right: 6px;
    border-radius: 2px;
    background: var(--d);
  }
</style>
