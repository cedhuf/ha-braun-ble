<script>
  import { untrack } from "svelte";
  import { mdiArrowDown, mdiArrowUp, mdiEyeOffOutline, mdiEyeOutline, mdiPencilOutline } from "@mdi/js";
  import Avatar from "./Avatar.svelte";
  import Empty from "./Empty.svelte";
  import Icon from "./Icon.svelte";
  import Ranges from "./Ranges.svelte";
  import SleepCard from "./SleepCard.svelte";
  import Spark from "./Spark.svelte";
  import Tile from "./Tile.svelte";
  import { ROWS, SOURCE_NAMES, USER_DATA, age, cell, formatValues, lastNight, rowOf, sortRows, status } from "./readings.js";

  let { hass, person, latest, sources = [], now, t, lang, onOpen } = $props();

  let days = $state(30);
  let points = $state({});
  let nights = $state([]);
  let hours = $state([]);
  let editing = $state(false);
  // Shared by every person: which tiles come first, which are hidden.
  let layout = $state({ order: [], hidden: [] });

  // hass changes on every state change in the house; requests must not depend on it.
  const ws = (message) => untrack(() => hass.connection.sendMessagePromise(message));

  const rows = $derived(person.storeId ? ROWS.filter((row) => cell(latest, person.storeId, row, lang)) : []);
  const ordered = $derived(sortRows(rows, layout, true));
  const shown = $derived(editing ? ordered : ordered.filter((r) => !layout.hidden.includes(r.key)));
  // Daily values read as a week whatever the period; the period applies to readings only.
  const sections = $derived([
    // The sleep cards already show the sleep tile's week.
    {
      key: "recent",
      title: t("sectionRecent"),
      note: t("span7"),
      rows: shown.filter((r) => r.daily && (editing || r.key !== "sleep_session" || !lastSleep)),
    },
    { key: "readings", title: t("sectionReadings"), rows: shown.filter((r) => !r.daily) },
  ]);
  const has = (key) => rows.some((r) => r.key === key);
  const span = $derived(t(days ? `span${days}` : "spanAll"));
  const last = $derived(
    latest.filter((r) => r.person_id === person.storeId).reduce((max, r) => Math.max(max, Date.parse(r.measured_at)), 0),
  );

  $effect(() => {
    ws({ type: "frontend/get_user_data", key: USER_DATA })
      .then(({ value }) => value?.charts && (layout = { order: value.charts.order ?? [], hidden: value.charts.hidden ?? [] }))
      .catch(() => {});
  });

  $effect(() => {
    const metrics = rows.flatMap((r) => r.metrics);
    if (!person.storeId || !metrics.length) return;
    latest; // a new reading reloads the charts
    ws({ type: "local_health/series", person_id: person.storeId, metrics, ...(days ? { days } : {}) }).then((p) => (points = p));
  });

  $effect(() => {
    latest;
    if (!person.storeId) return;
    untrack(() => {
      if (has("sleep_session")) ws({ type: "local_health/sleep", person_id: person.storeId, days: 7 }).then((n) => (nights = n));
      if (has("heart_rate")) ws({ type: "local_health/hours", person_id: person.storeId, metric: "heart_rate", limit: 24 }).then((h) => (hours = h.reverse()));
    });
  });

  function save(next) {
    layout = next;
    ws({ type: "frontend/set_user_data", key: USER_DATA, value: { charts: next } }).catch(() => {});
  }

  function move(rowsOfSection, key, step) {
    const keys = rowsOfSection.map((r) => r.key);
    const i = keys.indexOf(key);
    [keys[i], keys[i + step]] = [keys[i + step], keys[i]];
    save({ ...layout, order: [...keys, ...layout.order.filter((k) => !keys.includes(k))] });
  }

  function toggle(key) {
    const hidden = layout.hidden.includes(key) ? layout.hidden.filter((k) => k !== key) : [...layout.hidden, key];
    save({ ...layout, hidden });
  }

  // Wide cards under the tiles.
  const sleepRow = rowOf("sleep_session");
  const heartRow = rowOf("heart_rate");
  const pressureRow = rowOf("blood_pressure_systolic");
  const lastSleep = $derived(latest.find((r) => r.person_id === person.storeId && r.metric === "sleep_session"));
  const sleep = $derived(lastNight(nights[0], latest, person.storeId));
  const STAGE_METRICS = ["sleep_deep", "sleep_light", "sleep_rem", "sleep_awake"];
  const stagesSource = $derived(
    sources.find((s) => s.entities.some((e) => STAGE_METRICS.includes(e.metric) && !e.person_id)),
  );

  const week = $derived.by(() => {
    const sessions = (points.sleep_session ?? []).slice(-7);
    const deep = Object.fromEntries(
      nights.map((n) => [n.night, n.segments.filter((s) => s[2] === "deep").reduce((sum, [a, b]) => sum + (b - a) / 60000, 0)]),
    );
    const values = sessions.map(([, v]) => v);
    const mean = values.length ? values.reduce((a, b) => a + b, 0) / values.length : 0;
    const local = (at) => new Date(at).toLocaleDateString("sv");
    return {
      values,
      mean,
      deep: sessions.map(([at]) => deep[local(at)] ?? 0),
      long: values.filter((v) => v >= 420).length,
      labels: sessions.map(([at]) => new Date(at).toLocaleDateString(lang, { weekday: "narrow" })),
    };
  });

  const heart = $derived.by(() => {
    if (!hours.length) return null;
    return {
      ranges: hours.map((h) => [h.min, h.max]),
      min: Math.min(...hours.map((h) => h.min)),
      max: Math.max(...hours.map((h) => h.max)),
      mean: hours.reduce((s, h) => s + h.mean * h.count, 0) / hours.reduce((s, h) => s + h.count, 0),
      from: hours[0].hour,
      to: hours.at(-1).hour + 3600000,
    };
  });

  const pressure = $derived.by(() => {
    const dia = new Map((points.blood_pressure_diastolic ?? []).map(([at, v]) => [at, v]));
    const pairs = (points.blood_pressure_systolic ?? []).filter(([at]) => dia.has(at)).map(([at, v]) => [v, dia.get(at)]);
    if (!pairs.length) return null;
    const mean = [0, 1].map((i) => pairs.reduce((s, p) => s + p[i], 0) / pairs.length);
    return { pairs: pairs.slice(-40), mean, count: pairs.length };
  });

  const time = (ms) => new Date(ms).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
  const n = (v) => new Intl.NumberFormat(lang, { maximumFractionDigits: 0 }).format(v);
  const bpStatus = $derived(pressure && status(rowOf("blood_pressure_systolic"), pressure.mean, 0, now));
</script>

<header class="who">
  <Avatar {person} size={56} />
  <div class="name">
    <h1>{person.name}{#if person.isMe}<span class="me">{t("you")}</span>{/if}</h1>
    {#if last}<p>{t("lastReading", { age: age(new Date(last), now, t).text })}</p>{/if}
  </div>
  {#if rows.length}
    <button class="edit" class:on={editing} aria-pressed={editing} onclick={() => (editing = !editing)}>
      {#if editing}{t("finish")}{:else}<svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiPencilOutline} /></svg>{t("editCharts")}{/if}
    </button>
  {/if}
</header>

{#snippet tiles(list)}
  <div class="grid">
    {#each list as row, i (row.key)}
      {@const off = layout.hidden.includes(row.key)}
      <div class="cell" class:off>
        <Tile {row} personId={person.storeId} {latest} {points} {span} {now} {t} {lang} onOpen={editing ? null : () => onOpen(row.key)}>
          {#if editing}
            <div class="editbar">
              <button class="tool" disabled={i === 0} aria-label={t("moveUp")} title={t("moveUp")} onclick={() => move(list, row.key, -1)}>
                <svg viewBox="0 0 24 24"><path d={mdiArrowUp} /></svg>
              </button>
              <button class="tool" disabled={i === list.length - 1} aria-label={t("moveDown")} title={t("moveDown")} onclick={() => move(list, row.key, 1)}>
                <svg viewBox="0 0 24 24"><path d={mdiArrowDown} /></svg>
              </button>
              <button class="tool" aria-label={off ? t("showChart") : t("hideChart")} title={off ? t("showChart") : t("hideChart")} onclick={() => toggle(row.key)}>
                <svg viewBox="0 0 24 24"><path d={off ? mdiEyeOffOutline : mdiEyeOutline} /></svg>
              </button>
            </div>
          {/if}
        </Tile>
      </div>
    {/each}
  </div>
{/snippet}

{#if rows.length}
  {@const showNights = !editing && week.values.length > 1}
  {#if sections[0].rows.length || (!editing && lastSleep)}
    <section>
      <header class="section"><h2>{sections[0].title}</h2><span class="when">{sections[0].note}</span></header>
      {#if !editing && (lastSleep || showNights)}
        <div class="bento">
          {#if lastSleep}
            <div class={showNights ? "s8" : "s12"}>
              <SleepCard
                night={sleep.night}
                totals={sleep.totals}
                minutes={lastSleep.value}
                hint={stagesSource && !Object.keys(sleep.totals).length
                  ? t("stagesAvailable", { source: SOURCE_NAMES[stagesSource.domain] ?? stagesSource.title })
                  : null}
                {t}
                {lang}
                onOpen={() => onOpen("sleep_session")}
              />
            </div>
          {/if}
          {#if showNights}
            <article class="card {lastSleep ? 's4' : 's12'}">
              <button class="open" aria-label={t("openMetric", { name: t("sleep_session") })} onclick={() => onOpen("sleep_session")}></button>
              <header><Icon row={sleepRow} /><h3>{t("lastNights", { n: week.values.length })}</h3></header>
              <p class="value">{formatValues(sleepRow, [week.mean], lang)}<span class="unit">{t("onAverage")}</span></p>
              <div class="nights">
                {#each week.values as v, i (i)}
                  <div class="night" class:now={i === week.values.length - 1}>
                    <span class="bar" style:height="{(v / Math.max(...week.values)) * 100}%">
                      <span class="deep" style:height="{(week.deep[i] / v) * 100}%"></span>
                    </span>
                    <small>{week.labels[i]}</small>
                  </div>
                {/each}
              </div>
              <p class="foot"><span>{t("longNights", { n: week.long })}</span></p>
            </article>
          {/if}
        </div>
      {/if}
      {#if sections[0].rows.length}{@render tiles(sections[0].rows)}{/if}
    </section>
  {/if}

  {#if sections[1].rows.length}
    <section>
      <header class="section">
        <h2>{sections[1].title}</h2>
        {#if !editing}<Ranges bind:days {t} />{/if}
      </header>
      {@render tiles(sections[1].rows)}
      {#if !editing && (pressure || heart)}
        <div class="bento">
          {#if pressure}
            <article class="card {heart ? 's8' : 's12'}">
              <button class="open" aria-label={t("openMetric", { name: t("blood_pressure") })} onclick={() => onOpen("blood_pressure")}></button>
              <header><Icon row={pressureRow} /><h3>{t("blood_pressure")}</h3><span class="when">{span}</span></header>
              <p class="value">{formatValues(pressureRow, pressure.mean, lang)}<span class="unit">mmHg · {t("onAverage")}</span></p>
              <Spark kind="pressure" data={pressure.pairs} height={150} color="var(--lh-red)" />
              <p class="foot">
                {#if bpStatus}<span class="badge {bpStatus.tone}">{t(bpStatus.key)}</span>{/if}
                <span>{t("pressureNote", { n: pressure.count })}</span>
              </p>
            </article>
          {/if}
          {#if heart}
            <article class="card {pressure ? 's4' : 's12'}">
              <button class="open" aria-label={t("openMetric", { name: t("heart_rate") })} onclick={() => onOpen("heart_rate")}></button>
              <header><Icon row={heartRow} /><h3>{t("heart_rate")}</h3><span class="when">{t("last24")}</span></header>
              <dl class="stats">
                <div><dt>{t("statMin")}</dt><dd>{n(heart.min)}</dd></div>
                <div><dt>{t("statMean")}</dt><dd>{n(heart.mean)}</dd></div>
                <div><dt>{t("statMax")}</dt><dd>{n(heart.max)}</dd></div>
              </dl>
              <Spark kind="range" data={heart.ranges} height={150} color="var(--lh-pink)" />
              <p class="foot"><span>{time(heart.from)}</span><span>{time(heart.to)}</span></p>
            </article>
          {/if}
        </div>
      {/if}
    </section>
  {/if}
{:else}
  <div class="sheet">
    <Empty title={t("personEmptyTitle", { name: person.name })} body={t("personEmptyBody")} />
  </div>
{/if}

<style>
  .who {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 16px;
    margin: 4px 4px 20px;
  }
  .name {
    flex: 1 1 12rem;
    min-width: 0;
  }
  h1 {
    margin: 0;
    font-size: 1.75rem;
    font-weight: 600;
    line-height: 1.15;
    letter-spacing: -0.02em;
  }
  .name p {
    margin: 4px 0 0;
    color: var(--secondary-text-color);
  }
  .me {
    margin-left: 10px;
    padding: 2px 8px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-color) 12%, transparent);
    color: var(--primary-color);
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0;
    vertical-align: 5px;
  }
  section + section {
    margin-top: 28px;
  }
  .section {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
    min-height: 38px;
    margin: 0 4px 12px;
  }
  h2 {
    flex: 1;
    margin: 0;
    font-size: 1.125rem;
    font-weight: 600;
  }
  .section :global(.ranges) {
    margin: 0;
  }
  .bento + .grid {
    margin-top: 12px;
  }
  button {
    font: inherit;
    color: inherit;
    cursor: pointer;
  }
  .edit {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 38px;
    padding: 0 14px;
    border: 0;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent);
    font-size: 0.875rem;
  }
  .edit.on {
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font-weight: 500;
  }
  .edit svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
  .grid,
  .bento {
    display: grid;
    gap: 12px;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .grid + .bento {
    margin-top: 12px;
  }
  .bento > * {
    grid-column: 1 / -1;
  }
  .bento > div {
    display: grid;
  }
  @media (min-width: 760px) {
    .grid {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
    .bento {
      grid-template-columns: repeat(12, minmax(0, 1fr));
    }
    .s4 {
      grid-column: span 4;
    }
    .s8 {
      grid-column: span 8;
    }
    .s12 {
      grid-column: 1 / -1;
    }
  }
  .cell {
    display: grid;
  }
  .cell.off :global(.tile) {
    opacity: 0.5;
  }
  .editbar {
    display: flex;
    gap: 4px;
    margin-top: 10px;
  }
  .tool {
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    border: 0;
    border-radius: 50%;
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent);
  }
  .tool:disabled {
    opacity: 0.35;
    cursor: default;
  }
  .tool svg {
    width: 20px;
    height: 20px;
    fill: currentColor;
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
  }
  .open:hover {
    background: color-mix(in srgb, var(--primary-text-color) 3%, transparent);
  }
  .card header {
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
  .value {
    display: flex;
    align-items: baseline;
    gap: 6px;
    margin: 14px 0 16px;
    font-size: 1.875rem;
    font-weight: 600;
    line-height: 34px;
    letter-spacing: -0.02em;
    font-variant-numeric: tabular-nums;
  }
  .unit {
    font-size: 0.875rem;
    font-weight: 400;
    letter-spacing: 0;
    color: var(--secondary-text-color);
  }
  .stats {
    display: flex;
    gap: 28px;
    margin: 14px 0 16px;
  }
  .stats dt {
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  .stats dd {
    margin: 0;
    font-size: 1.25rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .foot {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
    min-height: 30px;
    margin: auto 0 0;
    padding-top: 10px;
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  .foot .badge + span {
    flex: 1;
  }
  .nights {
    display: flex;
    gap: 10px;
    height: 112px;
  }
  .night {
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    align-items: stretch;
    gap: 6px;
  }
  .bar {
    position: relative;
    display: flex;
    flex-direction: column;
    justify-content: flex-end;
    border-radius: 6px;
    background: color-mix(in srgb, var(--lh-violet) 22%, transparent);
    overflow: hidden;
  }
  .now .bar {
    background: var(--lh-violet);
  }
  .deep {
    background: var(--lh-deep);
  }
  .night small {
    font-size: 0.6875rem;
    text-align: center;
    color: var(--secondary-text-color);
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
  .sheet {
    border-radius: var(--lh-radius);
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
</style>
