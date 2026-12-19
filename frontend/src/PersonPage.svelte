<script>
  import { ws } from "./state.svelte.js";
  import { mdiArrowBottomRight, mdiArrowTopRight, mdiChevronLeft, mdiChevronRight, mdiPin, mdiPinOutline } from "@mdi/js";
  import Avatar from "./Avatar.svelte";
  import DayView from "./DayView.svelte";
  import Empty from "./Empty.svelte";
  import Icon from "./Icon.svelte";
  import Ranges from "./Ranges.svelte";
  import Tile from "./Tile.svelte";
  import { DEFAULT_PINS, GROUPS, ROWS, SOURCE_NAMES, USER_DATA, age, cell, formatValues, localDay, rowOf, sparkOf, status, summary } from "./readings.js";

  // all: every chart of the person, each with a pin, instead of the person's page.
  let { person, latest, sources = [], now, t, lang, all = false, onOpen } = $props();

  let days = $state(30);
  let points = $state({});
  // Shared by every person: the charts shown on the person pages.
  let pins = $state(DEFAULT_PINS);
  // {metric: 1 or -1}: metrics whose last measurements all left the range of the ones before.
  let moves = $state({});
  const todayKey = $derived(localDay(now));
  let date = $state(null);
  const shownDate = $derived(date ?? todayKey);
  const isToday = $derived(shownDate === todayKey);
  // The chosen day drives the whole page: band, sentence, score and the day's detail.
  let day = $state(null);


  const rows = $derived(person.storeId ? ROWS.filter((row) => cell(latest, person.storeId, row, lang)) : []);
  const moveOf = (row) => row.metrics.map((m) => moves[m]).find(Boolean) ?? 0;
  const shown = $derived(all ? rows : rows.filter((r) => pins.includes(r.key)));
  const trending = $derived(all ? [] : rows.filter((r) => moveOf(r)));
  const byGroup = (list) =>
    GROUPS.map((g) => ({ ...g, rows: list.filter((r) => g.rows.includes(r.key)) })).filter((g) => g.rows.length);
  const groups = $derived(byGroup(shown));
  const trendGroups = $derived(byGroup(trending));
  const span = $derived(t(days ? `span${days}` : "spanAll"));
  const last = $derived(
    latest.filter((r) => r.person_id === person.storeId).reduce((max, r) => Math.max(max, Date.parse(r.measured_at)), 0),
  );

  $effect(() => {
    ws({ type: "frontend/get_user_data", key: USER_DATA })
      .then(({ value }) => value?.charts?.pins && (pins = value.charts.pins))
      .catch(() => {});
  });

  $effect(() => {
    const metrics = [...new Set([...shown, ...trending].flatMap((r) => r.metrics))];
    if (!person.storeId || !metrics.length) return;
    latest; // a new reading reloads the charts
    ws({ type: "local_health/series", person_id: person.storeId, metrics, ...(days ? { days } : {}) }).then((p) => (points = p));
  });

  $effect(() => {
    latest;
    const id = person.storeId;
    if (!id) return;
    ws({ type: "local_health/trends", person_id: id })
      .then((found) => (moves = Object.fromEntries(found.map((f) => [f.metric, f.direction]))))
      .catch(() => {});
  });

  $effect(() => {
    latest;
    const id = person.storeId;
    const selected = shownDate;
    if (!id || all) return;
    ws({ type: "local_health/day", person_id: id, date: selected })
      .then((d) => selected === shownDate && (day = d))
      .catch(() => (day ??= { readings: [], means: {} }));
  });

  function shift(step) {
    const [y, m, d] = shownDate.split("-").map(Number);
    const next = localDay(new Date(y, m - 1, d + step));
    date = next >= todayKey ? null : next;
  }
  const longDate = $derived.by(() => {
    const [y, m, d] = shownDate.split("-").map(Number);
    const text = new Date(y, m - 1, d).toLocaleDateString(lang, { weekday: "long", day: "numeric", month: "long" });
    return text.charAt(0).toUpperCase() + text.slice(1);
  });
  const dateLabel = $derived(isToday ? t("today") : longDate);

  function pin(key) {
    pins = pins.includes(key) ? pins.filter((k) => k !== key) : [...pins, key];
    ws({ type: "frontend/set_user_data", key: USER_DATA, value: { charts: { pins } } }).catch(() => {});
  }

  // Unlinked stage sensors: last night's card points to them.
  const STAGE_METRICS = ["sleep_deep", "sleep_light", "sleep_rem", "sleep_awake"];
  const stagesSource = $derived(sources.find((s) => s.entities.some((e) => STAGE_METRICS.includes(e.metric) && !e.person_id)));
  const stagesHint = $derived(stagesSource && t("stagesAvailable", { source: SOURCE_NAMES[stagesSource.domain] ?? stagesSource.title }));

  // The personal band: the day in one sentence, its night's score, the day against the week before.
  const todayValue = (metric) => day?.readings.findLast((r) => r.metric === metric)?.value ?? null;
  // Today, the latest reading of the last days; another day, that day's own.
  const latestOf = (metric) => {
    if (!isToday) {
      const r = day?.readings.findLast((r) => r.metric === metric);
      if (r) return { value: r.value, measured_at: new Date(r.measured_at).toISOString() };
      const dense = day?.dense?.[metric];
      return dense && { value: dense[1], measured_at: new Date(dense[0]).toISOString() };
    }
    return latest.find((r) => r.person_id === person.storeId && r.metric === metric);
  };
  const ref = $derived(isToday ? now : Date.parse(latestOf("blood_pressure_systolic")?.measured_at ?? 0) || now);

  const sentence = $derived.by(() => {
    const parts = [];
    const sleep = todayValue("sleep_session");
    if (sleep != null) {
      const d = formatValues(rowOf("sleep_session"), [sleep], lang);
      parts.push(t(sleep >= 420 ? "sumNightGood" : sleep < 360 ? "sumNightShort" : "sumNight", { d }));
    }
    const steps = todayValue("steps");
    const usual = day?.means.steps;
    if (steps != null && usual) {
      if (steps >= usual * 1.1) parts.push(t("sumMoreActive"));
      else if (steps <= usual * 0.9 && (!isToday || new Date(now).getHours() >= 20)) parts.push(t("sumLessActive"));
    }
    const sys = latestOf("blood_pressure_systolic");
    const dia = latestOf("blood_pressure_diastolic");
    if (sys && dia && ref - Date.parse(sys.measured_at) < 7 * 86400000) {
      const bp = status(rowOf("blood_pressure_systolic"), [sys.value, dia.value], Date.parse(sys.measured_at), ref);
      if (bp) parts.push(t("sumPressure", { status: t(bp.key).toLowerCase() }));
    }
    const temp = latestOf("body_temperature");
    if (temp && temp.value >= 38 && (!isToday || now - Date.parse(temp.measured_at) < 86400000)) {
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
      const mean = day?.means[metric];
      let change = null;
      if (mean) {
        const c = (value - mean) / mean;
        change = Math.abs(c) < 0.03 ? "=" : new Intl.NumberFormat(lang, { style: "percent", maximumFractionDigits: 0, signDisplay: "always" }).format(c);
      }
      return { metric, row: rowOf(metric), value, change };
    }).filter(Boolean),
  );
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
          <p class="date">{longDate}</p>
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
      <h2>{dateLabel}</h2>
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
  {@const n = list.length}
  {@const size = n === 1 ? "full" : n === 2 ? "half" : i === 0 ? (n >= 5 ? "feature" : "lead") : ""}
  {@const left = n < 3 || i !== n - 1 ? 0 : (n >= 5 ? n + 3 : n + 1) % 4}
  {@const pinned = pins.includes(row.key)}
  <div class="cell {size}" class:odd={n > 2 && i === n - 1 && (n - 1) % 2 === 1} style:--last={left ? 5 - left : null}>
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
      onOpen={() => onOpen(row.key)}
    >
      {#snippet action()}
        {#if moveOf(row)}
          <span class="move" title={t(moveOf(row) > 0 ? "trendUp" : "trendDown")}>
            <svg viewBox="0 0 24 24" role="img" aria-label={t(moveOf(row) > 0 ? "trendUp" : "trendDown")}><path d={moveOf(row) > 0 ? mdiArrowTopRight : mdiArrowBottomRight} /></svg>
          </span>
        {/if}
        {#if all}
          <button class="pin" class:on={pinned} aria-pressed={pinned} aria-label={t(pinned ? "unpin" : "pin", { name: t(row.key) })} title={t(pinned ? "unpin" : "pin", { name: t(row.key) })} onclick={() => pin(row.key)}>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d={pinned ? mdiPin : mdiPinOutline} /></svg>
          </button>
        {/if}
      {/snippet}
    </Tile>
  </div>
{/snippet}

{#snippet charts(groups)}
  {#each groups as group (group.key)}
    <div class="group">
      <h3 class="theme">{t(`group_${group.key}`)}</h3>
      <div class="grid">
        {#each group.rows as row, i (row.key)}{@render tile(row, group.rows, i)}{/each}
      </div>
    </div>
  {/each}
{/snippet}

{#if all}
  <section class="first">
    <header class="section">
      <h2>{t("allData")}</h2>
      <Ranges bind:days {t} />
    </header>
    <p class="hint">{t("pinHint")}</p>
    {@render charts(groups)}
  </section>
<!-- Shown once the day is loaded: its column decides the band's layout, which would otherwise jump. -->
{:else if !person.storeId || day}
{#if rows.length}
  <div class="daynav">
    <button aria-label={t("previousDay")} title={t("previousDay")} onclick={() => shift(-1)}><svg viewBox="0 0 24 24"><path d={mdiChevronLeft} /></svg></button>
    <span>{dateLabel}</span>
    <button aria-label={t("nextDay")} title={t("nextDay")} disabled={isToday} onclick={() => shift(1)}><svg viewBox="0 0 24 24"><path d={mdiChevronRight} /></svg></button>
  </div>
{/if}
{@render hero()}
{#if rows.length}
  <section>
    <header class="section"><h2>{t("sectionDay")}</h2></header>
    <DayView {day} hint={stagesHint} {t} {lang} {onOpen} />
  </section>

  {#if trending.length}
    <section>
      <header class="section"><h2>{t("sectionTrends")}</h2></header>
      {@render charts(trendGroups)}
    </section>
  {/if}

  <section>
    <header class="section">
      <h2>{t("sectionPinned")}</h2>
      {#if shown.length}<Ranges bind:days {t} />{/if}
      <button class="more" onclick={() => onOpen("all")}>{t("allData")}<svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg></button>
    </header>
    {#if shown.length}{@render charts(groups)}{:else}<p class="hint">{t("noPins")}</p>{/if}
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
    --ring: 140px;
    grid-template-columns: minmax(0, 1fr) auto;
    /* Top-aligned, at the ring's height even without it: a one-line sentence or a day without a
       score moves nothing. */
    align-items: start;
    gap: 0 20px;
    padding: 24px;
    border-radius: 28px;
    background: var(--lh-hero);
    color: var(--primary-text-color);
    box-shadow: var(--lh-shadow);
  }
  .text {
    min-width: 0;
    min-height: var(--ring);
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
    width: var(--ring);
    height: var(--ring);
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
      --ring: 100px;
      padding: 20px;
    }
    .line {
      font-size: 1.125rem;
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
  /* A fixed width: the arrows stay put whatever the date's length. */
  .daynav {
    display: grid;
    grid-template-columns: auto 13.5rem auto;
    width: fit-content;
    margin: 4px 0 12px auto;
    align-items: center;
    gap: 4px;
    padding: 3px;
    border-radius: 999px;
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
  .daynav span {
    overflow: hidden;
    padding: 0 4px;
    white-space: nowrap;
    text-overflow: ellipsis;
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
  .more {
    display: inline-flex;
    align-items: center;
    gap: 2px;
    min-height: 38px;
    padding: 0 8px 0 14px;
    border: 0;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent);
    font-size: 0.875rem;
  }
  .more svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
  .first {
    margin-top: 8px;
  }
  .hint {
    margin: 0 4px 16px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  /* Above the tile's own open button. */
  .pin {
    position: relative;
    z-index: 2;
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    margin: -4px -6px -4px 0;
    border: 0;
    border-radius: 50%;
    background: none;
    color: var(--secondary-text-color);
  }
  .pin:hover {
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent);
  }
  .move {
    display: grid;
    place-items: center;
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: color-mix(in srgb, var(--primary-color) 14%, transparent);
    color: var(--primary-color);
  }
  .move svg {
    width: 16px;
    height: 16px;
    fill: currentColor;
  }
  .pin.on {
    color: var(--primary-color);
  }
  .pin svg {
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
  .sheet {
    margin-top: 24px;
    border-radius: var(--lh-radius);
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
</style>
