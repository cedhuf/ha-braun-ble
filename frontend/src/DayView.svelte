<script>
  import Icon from "./Icon.svelte";
  import SleepCard from "./SleepCard.svelte";
  import Spark from "./Spark.svelte";
  import { formatValues, rowOf, stageTotals } from "./readings.js";

  // One day of a person: the night that ended it, the day's activity, the heart hour by hour.
  let { day, hint = null, t, lang, onOpen } = $props();

  const valueOf = (metric) =>
    day?.readings.findLast((r) => r.metric === metric)?.value ?? day?.dense?.[metric]?.[1] ?? null;
  const fmt = (metric, value) => formatValues(rowOf(metric), [value], lang);
  const unit = (metric) => rowOf(metric)?.unit ?? "";

  /** Change against the mean of the seven days before, as "+12 %", or null without a mean. */
  function delta(metric, value) {
    const mean = day?.means[metric];
    if (value == null || !mean) return null;
    const change = (value - mean) / mean;
    if (Math.abs(change) < 0.03) return "=";
    return new Intl.NumberFormat(lang, { style: "percent", maximumFractionDigits: 0, signDisplay: "always" }).format(change);
  }

  const sleepMinutes = $derived(valueOf("sleep_session"));
  const totals = $derived(stageTotals(day?.night ?? null, valueOf));
  // Always three slots, "–" when a night lacks one, so the card keeps its size from day to day.
  const breathing = $derived(valueOf("apnea_hypopnea_index") != null ? "apnea_hypopnea_index" : "breathing_disturbances");
  const nightExtras = $derived(["respiratory_rate", breathing, "wrist_temperature"].map((metric) => [metric, valueOf(metric)]));

  const ACTIVITY = ["active_energy", "distance", "floors"];
  const steps = $derived(valueOf("steps"));
  const activity = $derived(ACTIVITY.map((metric) => [metric, valueOf(metric)]));
  const active = $derived(steps != null || activity.some(([, v]) => v != null));
  const stepsShare = $derived(steps != null && day?.means.steps ? steps / day.means.steps : null);
  const stepHours = $derived.by(() => {
    if (!day?.steps.length) return null;
    const values = Array(24).fill(0);
    for (const [hour, amount] of day.steps) values[new Date(hour).getHours()] += Math.max(0, amount);
    return values;
  });

  const hours = $derived(day?.hours ?? []);
  // One slot per hour of the day, empty where nothing was measured.
  const slots = $derived.by(() => {
    const out = Array(24).fill(null);
    for (const h of hours) {
      const i = new Date(h.hour).getHours();
      out[i] = out[i] ? [Math.min(out[i][0], h.min), Math.max(out[i][1], h.max)] : [h.min, h.max];
    }
    return out;
  });
  const resting = $derived(valueOf("resting_heart_rate"));
  // RMSSD when the day has it, else SDNN: two measures, named apart.
  const hrvMetric = $derived(valueOf("hrv_rmssd") != null ? "hrv_rmssd" : "hrv_sdnn");
  const hrv = $derived(valueOf(hrvMetric));
  const heart = $derived(hours.length || resting != null || hrv != null);

  const n = (v) => new Intl.NumberFormat(lang, { maximumFractionDigits: 0 }).format(v);
  const R = 42;
  const C = 2 * Math.PI * R;
</script>

{#if sleepMinutes == null && !active && !heart}
  <p class="nothing">{t("dayEmpty")}</p>
{:else}
  <div class="day">
      <div class="s7">
        <SleepCard night={day.night} {totals} minutes={sleepMinutes} title={t("night")} {hint} {t} {lang} onOpen={() => onOpen("sleep_session")}>
          <div class="extras">
            {#each nightExtras as [metric, v] (metric)}
              <div><span>{t(metric)}</span><b>{v != null ? `${fmt(metric, v)} ${unit(metric)}` : "–"}</b></div>
            {/each}
          </div>
        </SleepCard>
      </div>

    <article class="card s5">
        <button class="open" aria-label={t("openMetric", { name: t("steps") })} onclick={() => onOpen("steps")}></button>
        <header><Icon row={rowOf("steps")} /><h3>{t("activity")}</h3></header>
        <div class="activity">
          <div class="ring">
              <svg viewBox="0 0 100 100" aria-hidden="true">
                <circle cx="50" cy="50" r={R} class="track" />
                {#if stepsShare}<circle cx="50" cy="50" r={R} class="fill" stroke-dasharray="{C * Math.min(stepsShare, 1)} {C}" />{/if}
              </svg>
              <div class="inside">
                <b>{steps != null ? n(steps) : "–"}</b>
                <span>{t("steps")}</span>
                {#if stepsShare != null}<span>{t("ofMean", { n: Math.round(stepsShare * 100) })}</span>{/if}
              </div>
            </div>
          <div class="acts">
            {#each activity as [metric, v] (metric)}
              {@const d = delta(metric, v)}
              <div class="act">
                <Icon row={rowOf(metric)} />
                <div><b>{v != null ? `${fmt(metric, v)} ${unit(metric)}` : "–"}</b><span>{t(metric)}</span></div>
                {#if d}<span class="delta">{d}</span>{/if}
              </div>
            {/each}
          </div>
        </div>
        <div class="byhour">
          <Spark kind="bars" data={{ values: stepHours ?? Array(24).fill(0), mean: 0 }} height={56} color="var(--lh-green)" />
          <p class="axis"><span>00:00</span><span>{t("stepsByHour")}</span><span>23:00</span></p>
        </div>
      </article>

    {#if heart}
      <article class="card s12">
        <button class="open" aria-label={t("openMetric", { name: t("heart_rate") })} onclick={() => onOpen(hours.length ? "heart_rate" : "resting_heart_rate")}></button>
        <header><Icon row={rowOf("heart_rate")} /><h3>{t("heartOfDay")}</h3><span class="when">{t("hourByHour")}</span></header>
        <!-- Always three slots and the chart's room, so the card keeps its size from day to day. -->
        <div class="heart">
          <dl>
            <div><dt>{t("resting_heart_rate")}</dt><dd>{resting != null ? `${n(resting)} bpm` : "–"}</dd></div>
            <div><dt>{t(hrvMetric)}</dt><dd>{hrv != null ? `${n(hrv)} ms` : "–"}</dd></div>
            <div><dt>{t("lowHigh")}</dt><dd>{hours.length ? `${n(Math.min(...hours.map((h) => h.min)))} · ${n(Math.max(...hours.map((h) => h.max)))} bpm` : "–"}</dd></div>
          </dl>
          {#if hours.length}
            <div>
              <Spark kind="range" data={slots} height={130} color="var(--lh-pink)" />
              <p class="axis"><span>00:00</span><span>23:00</span></p>
            </div>
          {:else}
            <p class="nohours">{t("noHours")}</p>
          {/if}
        </div>
      </article>
    {/if}
  </div>
{/if}

<style>
  .day {
    display: grid;
    gap: 12px;
    grid-template-columns: minmax(0, 1fr);
  }
  .day > div {
    display: grid;
  }
  @media (min-width: 760px) {
    .day {
      grid-template-columns: repeat(12, minmax(0, 1fr));
    }
    .s7 {
      grid-column: span 7;
    }
    .s5 {
      grid-column: span 5;
    }
    .s12 {
      grid-column: 1 / -1;
    }
  }
  .nothing {
    margin: 0;
    padding: 24px;
    border-radius: var(--lh-radius);
    background: var(--card-background-color);
    color: var(--secondary-text-color);
    text-align: center;
  }
  .card {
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
    margin: 0;
    font-size: 0.875rem;
    font-weight: 500;
  }
  .when {
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  .extras {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    margin-top: 14px;
  }
  .extras div {
    min-width: 0;
    padding: 8px 10px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.07);
  }
  .extras span {
    display: block;
    overflow: hidden;
    font-size: 0.6875rem;
    color: var(--lh-night-muted);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  .extras b {
    font-size: 0.9375rem;
    font-weight: 600;
  }
  .activity {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 20px;
    margin: auto 0;
    padding-top: 12px;
  }
  .ring {
    position: relative;
    width: 132px;
    height: 132px;
    flex: none;
  }
  .ring svg {
    width: 100%;
    height: 100%;
    transform: rotate(-90deg);
  }
  .ring circle {
    fill: none;
    stroke-width: 10;
  }
  .track {
    stroke: color-mix(in srgb, var(--lh-green) 14%, transparent);
  }
  .fill {
    stroke: var(--lh-green);
    stroke-linecap: round;
  }
  .inside {
    position: absolute;
    inset: 0;
    display: grid;
    place-content: center;
    text-align: center;
  }
  .inside b {
    font-size: 1.375rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }
  .inside span {
    font-size: 0.6875rem;
    color: var(--secondary-text-color);
  }
  .acts {
    flex: 1 1 10rem;
    display: grid;
    gap: 10px;
  }
  .act {
    display: grid;
    grid-template-columns: auto 1fr auto;
    align-items: center;
    gap: 10px;
  }
  .act b {
    display: block;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .act span {
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  .act .delta {
    font-weight: 600;
  }
  .heart {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 14px;
    margin-top: 12px;
  }
  @media (min-width: 760px) {
    .heart {
      grid-template-columns: 13rem minmax(0, 1fr);
      gap: 28px;
    }
  }
  dl {
    display: flex;
    flex-wrap: wrap;
    gap: 12px 28px;
    margin: 0;
    align-content: start;
  }
  @media (min-width: 760px) {
    .heart dl {
      flex-direction: column;
    }
  }
  dt {
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  dd {
    margin: 0;
    font-size: 1.125rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .byhour {
    margin-top: 16px;
  }
  .nohours {
    display: grid;
    place-items: center;
    /* The chart's 130 px plus its axis line. */
    min-height: 152px;
    margin: 0;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .axis {
    display: flex;
    justify-content: space-between;
    margin: 6px 0 0;
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
</style>
