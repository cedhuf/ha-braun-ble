<script>
  import { untrack } from "svelte";
  import { mdiArrowDown, mdiArrowUp, mdiChevronLeft, mdiChevronRight, mdiEyeOffOutline, mdiEyeOutline, mdiPencilOutline } from "@mdi/js";
  import Avatar from "./Avatar.svelte";
  import DayView from "./DayView.svelte";
  import Empty from "./Empty.svelte";
  import Icon from "./Icon.svelte";
  import Ranges from "./Ranges.svelte";
  import Tile from "./Tile.svelte";
  import { GROUPS, ROWS, SOURCE_NAMES, USER_DATA, age, cell, formatValues, localDay, rowOf, sortRows, sparkOf, status, summary } from "./readings.js";

  let { hass, person, latest, sources = [], now, t, lang, onOpen } = $props();

  let days = $state(30);
  let points = $state({});
  let editing = $state(false);
  // Shared by every person: which tiles come first, which are hidden.
  let layout = $state({ order: [], hidden: [] });
  const todayKey = $derived(localDay(now));
  let date = $state(null);
  const shownDate = $derived(date ?? todayKey);
  let today = $state(null);
  let day = $state(null);

  // hass changes on every state change in the house; requests must not depend on it.
  const ws = (message) => untrack(() => hass.connection.sendMessagePromise(message));

  const rows = $derived(person.storeId ? ROWS.filter((row) => cell(latest, person.storeId, row, lang)) : []);
  const ordered = $derived(sortRows(rows, layout, true));
  const shown = $derived(editing ? ordered : ordered.filter((r) => !layout.hidden.includes(r.key)));
  const groups = $derived(
    GROUPS.map((g) => ({ ...g, rows: shown.filter((r) => g.rows.includes(r.key)) })).filter((g) => g.rows.length),
  );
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
    const id = person.storeId;
    const key = todayKey;
    const selected = shownDate;
    if (!id) return;
    ws({ type: "local_health/day", person_id: id, date: key })
      .then((d) => {
        today = d;
        if (selected === key) day = d;
      })
      .catch(() => (today ??= { readings: [], means: {} }));
    if (selected !== key) ws({ type: "local_health/day", person_id: id, date: selected }).then((d) => (day = d));
  });

  function shift(step) {
    const [y, m, d] = shownDate.split("-").map(Number);
    const next = localDay(new Date(y, m - 1, d + step));
    date = next >= todayKey ? null : next;
  }
  const dateLabel = $derived.by(() => {
    if (shownDate === todayKey) return t("today");
    const [y, m, d] = shownDate.split("-").map(Number);
    const text = new Date(y, m - 1, d).toLocaleDateString(lang, { weekday: "long", day: "numeric", month: "long" });
    return text.charAt(0).toUpperCase() + text.slice(1);
  });

  function save(next) {
    layout = next;
    ws({ type: "frontend/set_user_data", key: USER_DATA, value: { charts: next } }).catch(() => {});
  }

  function move(list, key, step) {
    const keys = list.map((r) => r.key);
    const i = keys.indexOf(key);
    [keys[i], keys[i + step]] = [keys[i + step], keys[i]];
    const rest = ordered.map((r) => r.key).filter((k) => !keys.includes(k));
    save({ ...layout, order: [...keys, ...rest] });
  }

  function toggle(key) {
    const hidden = layout.hidden.includes(key) ? layout.hidden.filter((k) => k !== key) : [...layout.hidden, key];
    save({ ...layout, hidden });
  }

  // Unlinked stage sensors: last night's card points to them.
  const STAGE_METRICS = ["sleep_deep", "sleep_light", "sleep_rem", "sleep_awake"];
  const stagesSource = $derived(sources.find((s) => s.entities.some((e) => STAGE_METRICS.includes(e.metric) && !e.person_id)));
  const stagesHint = $derived(stagesSource && t("stagesAvailable", { source: SOURCE_NAMES[stagesSource.domain] ?? stagesSource.title }));

  // The personal band: today in one sentence, last night's score, today against the week.
  const todayValue = (metric) => today?.readings.findLast((r) => r.metric === metric)?.value ?? null;
  const latestOf = (metric) => latest.find((r) => r.person_id === person.storeId && r.metric === metric);

  const sentence = $derived.by(() => {
    const parts = [];
    const sleep = todayValue("sleep_session");
    if (sleep != null) {
      const d = formatValues(rowOf("sleep_session"), [sleep], lang);
      parts.push(t(sleep >= 420 ? "sumNightGood" : sleep < 360 ? "sumNightShort" : "sumNight", { d }));
    }
    const steps = todayValue("steps");
    const usual = today?.means.steps;
    if (steps != null && usual) {
      if (steps >= usual * 1.1) parts.push(t("sumMoreActive"));
      else if (steps <= usual * 0.9 && new Date(now).getHours() >= 20) parts.push(t("sumLessActive"));
    }
    const sys = latestOf("blood_pressure_systolic");
    const dia = latestOf("blood_pressure_diastolic");
    if (sys && dia && now - Date.parse(sys.measured_at) < 7 * 86400000) {
      const bp = status(rowOf("blood_pressure_systolic"), [sys.value, dia.value], Date.parse(sys.measured_at), now);
      if (bp) parts.push(t("sumPressure", { status: t(bp.key).toLowerCase() }));
    }
    const temp = latestOf("body_temperature");
    if (temp && temp.value >= 38 && now - Date.parse(temp.measured_at) < 86400000) {
      parts.push(t("sumFever", { value: formatValues(rowOf("body_temperature"), [temp.value], lang) }));
    }
    if (!parts.length) return t("sumNothing");
    const text = new Intl.ListFormat(lang, { type: "conjunction" }).format(parts);
    return `${text.charAt(0).toUpperCase()}${text.slice(1)}.`;
  });

  const score = $derived.by(() => {
    const value = todayValue("sleep_score");
    if (value != null) return { value: Math.round(value), share: value / 100, label: t("sleepScore") };
    const sleep = todayValue("sleep_session");
    if (sleep != null) return { value: formatValues(rowOf("sleep_session"), [sleep], lang), share: sleep / 480, label: t("lastNight") };
    return null;
  });

  // The latest of the readings people check most, beside the sentence.
  const KEYS = ["blood_pressure", "weight", "temperature", "spo2", "hrv_rmssd", "hrv_sdnn"];
  const keys = $derived(
    KEYS.map((key) => ROWS.find((r) => r.key === key))
      .map((row) => ({ row, ...cell(latest, person.storeId, row, lang) }))
      .filter((k) => k.at)
      .slice(0, 4),
  );

  const PILLS = ["steps", "active_energy", "resting_heart_rate"];
  const pills = $derived(
    PILLS.map((metric) => {
      const value = todayValue(metric);
      if (value == null) return null;
      const mean = today?.means[metric];
      let change = null;
      if (mean) {
        const c = (value - mean) / mean;
        change = Math.abs(c) < 0.03 ? "=" : new Intl.NumberFormat(lang, { style: "percent", maximumFractionDigits: 0, signDisplay: "always" }).format(c);
      }
      return { metric, row: rowOf(metric), value, change };
    }).filter(Boolean),
  );
  const longToday = $derived.by(() => {
    const text = new Date(now).toLocaleDateString(lang, { weekday: "long", day: "numeric", month: "long" });
    return text.charAt(0).toUpperCase() + text.slice(1);
  });
  const R = 42;
  const C = 2 * Math.PI * R;
</script>

{#snippet hero()}
<div class="hero" class:single={!pills.length}>
  <div class="me">
    <div class="text">
      <div class="who">
        <Avatar {person} size={48} />
        <div>
          <h1>{person.name}{#if person.isMe}<span class="you">{t("you")}</span>{/if}</h1>
          <p class="date">{longToday}</p>
        </div>
      </div>
      {#if rows.length}<p class="line">{sentence}</p>{/if}
    </div>
    {#if score}
      <div class="score">
        <div class="ring">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r={R} class="track" />
            <circle cx="50" cy="50" r={R} class="fill" stroke-dasharray="{C * Math.min(score.share, 1)} {C}" />
          </svg>
          <div class="inside">
            <b class:long={String(score.value).length > 3}>{score.value}</b>
            <span>{score.label}</span>
          </div>
        </div>
      </div>
    {/if}
    {#if keys.length}
      <div class="keys n{keys.length}">
        {#each keys as key (key.row.key)}
          <div class="key">
            <Icon row={key.row} size={24} />
            <div>
              <b>{key.value}{#if key.unit}<span class="unit">{key.unit}</span>{/if}</b>
              <span>{t(key.row.key)} · {age(key.at, now, t).text}</span>
            </div>
          </div>
        {/each}
      </div>
    {:else if last}
      <p class="chip">{t("lastReading", { age: age(new Date(last), now, t).text })}</p>
    {/if}
  </div>
  {#if pills.length}
    <div class="today">
      <h2>{t("today")}</h2>
      {#each pills as pill (pill.metric)}
        <div class="pill">
          <Icon row={pill.row} />
          <div>
            <b>{formatValues(pill.row, [pill.value], lang)}{#if pill.row.unit}<span class="unit">{pill.row.unit}</span>{/if}</b>
            <span>{t(pill.metric)}</span>
          </div>
          {#if pill.change}<p class="change">{pill.change}<small>{t("vsWeek")}</small></p>{/if}
        </div>
      {/each}
    </div>
  {/if}
</div>
{/snippet}

{#snippet tile(row, list, i)}
  {@const off = layout.hidden.includes(row.key)}
  {@const n = list.length}
  {@const size = editing ? "" : n === 1 ? "full" : n === 2 ? "half" : i === 0 ? (n >= 5 ? "feature" : "lead") : ""}
  {@const left = editing || n < 3 || i !== n - 1 ? 0 : (n >= 5 ? n + 3 : n + 1) % 4}
  <div class="cell {size}" class:off class:odd={!editing && n > 2 && i === n - 1 && (n - 1) % 2 === 1} style:--last={left ? 5 - left : null}>
    <Tile
      {row}
      personId={person.storeId}
      {latest}
      {points}
      {span}
      {now}
      {t}
      {lang}
      spark={sparkOf(row, points, true, ["feature", "lead", "full"].includes(size) ? 40 : 16)}
      foot={summary(row, points, span, t, lang, true)}
      height={size === "feature" ? 132 : size === "lead" || size === "full" ? 96 : size === "half" ? 72 : 56}
      fill
      onOpen={editing ? null : () => onOpen(row.key)}
    >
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
{/snippet}

<!-- Shown once today is loaded: its column decides the band's layout, which would otherwise jump. -->
{#if !person.storeId || today}
{@render hero()}
{#if rows.length}
  {#if !editing}
    <section>
      <header class="section">
        <h2>{t("sectionDay")}</h2>
        <div class="daynav">
          <button aria-label={t("previousDay")} title={t("previousDay")} onclick={() => shift(-1)}><svg viewBox="0 0 24 24"><path d={mdiChevronLeft} /></svg></button>
          <span>{dateLabel}</span>
          <button aria-label={t("nextDay")} title={t("nextDay")} disabled={shownDate === todayKey} onclick={() => shift(1)}><svg viewBox="0 0 24 24"><path d={mdiChevronRight} /></svg></button>
        </div>
      </header>
      {#if day}<DayView {day} hint={stagesHint} {t} {lang} {onOpen} />{/if}
    </section>
  {/if}

  <section>
    <header class="section">
      <h2>{t("sectionTrends")}</h2>
      {#if !editing}<Ranges bind:days {t} />{/if}
      <button class="edit" class:on={editing} aria-pressed={editing} onclick={() => (editing = !editing)}>
        {#if editing}{t("finish")}{:else}<svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiPencilOutline} /></svg>{t("editCharts")}{/if}
      </button>
    </header>
    {#each groups as group (group.key)}
      <div class="group">
        <h3 class="theme">{t(`group_${group.key}`)}</h3>
        <div class="grid">
          {#each group.rows as row, i (row.key)}{@render tile(row, group.rows, i)}{/each}
        </div>
      </div>
    {/each}
  </section>
{:else}
  <div class="sheet">
    <Empty title={t("personEmptyTitle", { name: person.name })} body={t("personEmptyBody")} />
  </div>
{/if}
{/if}

<style>
  .hero {
    display: grid;
    gap: 12px;
    grid-template-columns: minmax(0, 1fr);
    margin: 4px 0 0;
  }
  @media (min-width: 900px) {
    .hero:not(.single) {
      grid-template-columns: minmax(0, 2fr) minmax(0, 1fr);
    }
  }
  .me {
    position: relative;
    container-type: inline-size;
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 0 20px;
    padding: 24px;
    border-radius: 28px;
    background: var(--lh-hero);
    color: var(--primary-text-color);
    box-shadow: var(--lh-shadow);
  }
  .text {
    flex: 1;
    min-width: 0;
  }
  .who {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  h1 {
    margin: 0;
    font-size: 1.75rem;
    font-weight: 600;
    line-height: 1.15;
    letter-spacing: -0.02em;
  }
  .you {
    margin-left: 10px;
    padding: 2px 8px;
    border-radius: 999px;
    background: var(--lh-veil);
    color: var(--primary-text-color);
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0;
    vertical-align: 5px;
  }
  .date {
    margin: 2px 0 0;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .line {
    max-width: 34ch;
    margin: 20px 0 0;
    font-size: 1.3125rem;
    font-weight: 500;
    line-height: 1.35;
    letter-spacing: -0.01em;
  }
  .chip {
    display: inline-block;
    margin: 16px 0 0;
    padding: 6px 12px;
    border-radius: 999px;
    background: var(--lh-veil);
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  .score {
    grid-column: 2;
  }
  .ring {
    position: relative;
    width: 140px;
    height: 140px;
    container-type: inline-size;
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
  .ring .track {
    stroke: var(--lh-veil);
  }
  .ring .fill {
    stroke: var(--lh-violet);
    stroke-linecap: round;
  }
  /* Sized on the ring's width, so the text stays inside at any ring size. */
  .inside {
    position: absolute;
    inset: 0;
    display: grid;
    place-content: center;
    justify-items: center;
    gap: 2cqi;
    text-align: center;
  }
  .inside b {
    font-size: 28cqi;
    font-weight: 700;
    line-height: 1;
    letter-spacing: -0.03em;
    font-variant-numeric: tabular-nums;
  }
  .inside b.long {
    font-size: 15cqi;
  }
  .inside span {
    max-width: 54cqi;
    font-size: max(9px, 8cqi);
    line-height: 1.15;
    color: var(--secondary-text-color);
    text-wrap: balance;
  }
  /* One row when they all fit, else two by two, else one per line: never a card left alone. */
  .keys {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
    margin-top: 18px;
  }
  @container (min-width: 24rem) {
    .keys.n2,
    .keys.n4 {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
  }
  @container (min-width: 34rem) {
    .keys.n3 {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }
  @container (min-width: 46rem) {
    .keys.n4 {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }
  .key {
    display: flex;
    align-items: center;
    gap: 10px;
    min-width: 0;
    padding: 10px 12px;
    border-radius: 16px;
    background: var(--lh-veil);
  }
  .key div {
    min-width: 0;
  }
  .key b {
    display: block;
    font-size: 1.0625rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .key .unit {
    margin-left: 3px;
    font-size: 0.75rem;
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  .key span:not(.unit) {
    display: block;
    overflow: hidden;
    font-size: 0.75rem;
    color: var(--secondary-text-color);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  @media (max-width: 599px) {
    .me {
      align-items: flex-start;
      padding: 20px;
    }
    .line {
      font-size: 1.125rem;
    }
    .ring {
      width: 100px;
      height: 100px;
    }
  }
  /* Rows share the card's height when the band beside it is taller. */
  .today {
    display: flex;
    flex-direction: column;
    justify-content: space-around;
    padding: 16px 20px;
    border-radius: 28px;
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
  .today h2 {
    margin: 0 0 4px;
    font-size: 1.125rem;
    font-weight: 600;
  }
  .pill {
    display: grid;
    grid-template-columns: auto 1fr auto;
    align-items: center;
    gap: 12px;
    padding: 12px 0;
    border-top: 1px solid var(--divider-color);
  }
  .pill:first-of-type {
    border-top: 0;
  }
  .pill b {
    display: block;
    font-size: 1.25rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
  }
  .pill span {
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  .pill .unit {
    margin-left: 4px;
    font-size: 0.8125rem;
    font-weight: 400;
  }
  .change {
    margin: 0;
    font-size: 0.8125rem;
    font-weight: 600;
    text-align: right;
  }
  .change small {
    display: block;
    font-size: 0.6875rem;
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  section {
    margin-top: 32px;
  }
  .section {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px 12px;
    min-height: 38px;
    margin: 0 4px 12px;
  }
  .section h2 {
    flex: 1;
    white-space: nowrap;
    margin: 0;
    font-size: 1.25rem;
    font-weight: 600;
    letter-spacing: -0.01em;
  }
  .section :global(.ranges) {
    margin: 0;
  }
  .daynav {
    display: flex;
    align-items: center;
    gap: 4px;
    padding: 3px;
    border-radius: 999px;
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
  .daynav span {
    min-width: 8.5rem;
    padding: 0 4px;
    font-size: 0.9375rem;
    font-weight: 500;
    text-align: center;
  }
  .daynav button {
    display: grid;
    place-items: center;
    width: 34px;
    height: 34px;
    border: 0;
    border-radius: 50%;
    background: none;
  }
  .daynav button:hover:not(:disabled) {
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent);
  }
  .daynav button:disabled {
    opacity: 0.3;
    cursor: default;
  }
  .daynav svg {
    width: 20px;
    height: 20px;
    fill: currentColor;
  }
  .group + .group {
    margin-top: 20px;
  }
  .theme {
    margin: 0 4px 10px;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--secondary-text-color);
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
    color: var(--lh-on-primary);
    font-weight: 500;
  }
  .edit svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
  .grid {
    display: grid;
    gap: 12px;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .feature,
  .lead,
  .full,
  .odd {
    grid-column: 1 / -1;
  }
  @media (min-width: 760px) {
    .half,
    .lead {
      grid-column: span 2;
    }
    .odd {
      grid-column: auto;
    }
    .cell[style*="--last"] {
      grid-column: span var(--last);
    }
    .grid {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
    .feature {
      grid-column: span 2;
      grid-row: span 2;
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
  .sheet {
    margin-top: 24px;
    border-radius: var(--lh-radius);
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
</style>
