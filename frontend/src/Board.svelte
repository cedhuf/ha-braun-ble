<script>
  import { untrack } from "svelte";
  import { mdiChevronRight } from "@mdi/js";
  import Avatar from "./Avatar.svelte";
  import Empty from "./Empty.svelte";
  import Icon from "./Icon.svelte";
  import Tile from "./Tile.svelte";
  import { FEVER, ROWS, SOURCE_NAMES, USER_DATA, age, cell, formatValues, metricLabel, rowOf, sortRows } from "./readings.js";

  let { hass, people, overview, devices, sources, isAdmin, now, t, lang, navigate, onChanged } = $props();

  const SHOWN = 4;
  const latest = $derived(overview.latest);

  let layout = $state({ order: [], hidden: [] });
  let points = $state({});
  let stages = $state({});
  let recent = $state([]);
  let busy = $state(null);

  const ws = (message) => untrack(() => hass.connection.sendMessagePromise(message));

  // Per person, the rows with a reading, in the order chosen on the person pages.
  const rowsOf = (p) => (p.storeId ? sortRows(ROWS.filter((row) => cell(latest, p.storeId, row, lang)), layout) : []);
  const active = $derived(people.map((p) => ({ person: p, rows: rowsOf(p) })).filter((x) => x.rows.length));
  const quiet = $derived(people.filter((p) => !rowsOf(p).length));

  $effect(() => {
    ws({ type: "frontend/get_user_data", key: USER_DATA })
      .then(({ value }) => value?.charts && (layout = { order: value.charts.order ?? [], hidden: value.charts.hidden ?? [] }))
      .catch(() => {});
  });

  $effect(() => {
    latest; // a new reading reloads the charts
    for (const { person, rows } of untrack(() => active)) {
      const metrics = rows.flatMap((r) => r.metrics);
      ws({ type: "local_health/series", person_id: person.storeId, metrics, days: 30 }).then((p) => (points = { ...points, [person.storeId]: p }));
      if (rows.some((r) => r.key === "sleep_session")) {
        ws({ type: "local_health/sleep", person_id: person.storeId, days: 2 }).then((n) => (stages = { ...stages, [person.storeId]: n[0] ?? null }));
      }
    }
    ws({ type: "local_health/recent", limit: 30 }).then((r) => (recent = r));
  });

  const byId = $derived(Object.fromEntries(people.filter((p) => p.storeId).map((p) => [p.storeId, p])));

  const fevers = $derived(
    latest
      .filter((r) => r.metric === "body_temperature" && r.value >= FEVER && now - Date.parse(r.measured_at) < 86400000 && byId[r.person_id])
      .map((r) => ({ person: byId[r.person_id], reading: cell(latest, r.person_id, rowOf(r.metric), lang) })),
  );
  const pending = $derived(isAdmin ? devices.paired.flatMap((device) => device.pending.map((record) => ({ device, record }))) : []);

  // Blood pressure halves taken at the same moment from the same origin make one item.
  const feed = $derived.by(() => {
    const items = new Map();
    for (const r of recent) {
      const row = rowOf(r.metric);
      if (!row || !byId[r.person_id]) continue;
      const key = `${r.person_id}|${row.key}|${r.measured_at}|${r.origin}`;
      if (!items.has(key)) items.set(key, { key, row, person: byId[r.person_id], at: new Date(r.measured_at), values: row.metrics.map(() => null) });
      items.get(key).values[row.metrics.indexOf(r.metric)] = r.value;
    }
    return [...items.values()].slice(0, 12);
  });

  const offers = $derived.by(() => {
    if (!isAdmin) return [];
    const dismissed = new Set(overview.dismissed ?? []);
    const found = sources
      .map((s) => ({ s, open: s.entities.filter((e) => !e.person_id && !dismissed.has(e.entity_id)) }))
      .filter(({ open }) => open.length)
      .map(({ s, open }) => ({
        key: s.config_entry_id,
        name: SOURCE_NAMES[s.domain] ?? s.title,
        what: [...new Set(open.map((e) => metricLabel(e.metric, t)))].join(", "),
        ids: open.map((e) => e.entity_id),
        path: `/settings/source/${encodeURIComponent(s.config_entry_id)}`,
      }));
    return [...found, ...devices.nearby.map((d) => ({ key: d.address, name: d.model, what: null, ids: null, path: "/settings" }))];
  });

  async function assign(device, record, personId) {
    busy = record.id;
    try {
      await ws({ type: "local_health/assign", subentry_id: device.subentry_id, record_id: record.id, person_id: personId });
      onChanged();
    } finally {
      busy = null;
    }
  }

  async function dismiss(offer) {
    busy = offer.key;
    try {
      await ws({ type: "local_health/offers/dismiss", entity_ids: offer.ids });
      onChanged();
    } finally {
      busy = null;
    }
  }

  const today = $derived(new Date(now).toLocaleDateString(lang, { weekday: "long", day: "numeric", month: "long" }));
  const last = $derived(latest.reduce((max, r) => Math.max(max, Date.parse(r.measured_at)), 0));
  const open = (person, row) => navigate(`/person/${encodeURIComponent(person.key)}${row ? `/${row.key}` : ""}`);

  function sleepSpark(storeId) {
    const night = stages[storeId];
    if (!night) return null;
    const totals = {};
    for (const [a, b, stage] of night.segments) totals[stage] = (totals[stage] ?? 0) + (b - a) / 60000;
    const order = ["awake", "rem", "core", "asleep", "deep"].filter((s) => totals[s]);
    return { kind: "split", data: order.map((s) => [s, totals[s]]) };
  }
  function sleepFoot(storeId) {
    const deep = stages[storeId]?.segments.filter((s) => s[2] === "deep").reduce((sum, [a, b]) => sum + (b - a) / 60000, 0);
    return deep ? t("deepSleep", { value: formatValues(rowOf("sleep_session"), [deep], lang) }) : null;
  }
</script>

<header class="head">
  <h1>{today}</h1>
  {#if last}<p>{t("householdLine", { n: people.length, age: age(new Date(last), now, t).text })}</p>{/if}
</header>

{#if people.length === 0}
  <div class="sheet"><Empty title={t("noPersons")} body={t("noPersonsBody")} /></div>
{:else}
  {#if fevers.length || pending.length}
    <h2 class="label">{t("toWatch")}</h2>
    <div class="strip">
      {#each fevers as { person, reading } (person.key)}
        <button class="pill alert" onclick={() => open(person, rowOf("body_temperature"))}>
          <Avatar {person} size={36} />
          <span class="text"><b>{t("hasFever", { name: person.name, value: `${reading.value} ${reading.unit}` })}</b><small>{age(reading.at, now, t).text}</small></span>
        </button>
      {/each}
      {#each pending as { device, record } (record.id)}
        <div class="pill">
          <span class="text">{record.text}<small>{device.title} · {t("whose")}</small></span>
          {#each device.people as p (p.id)}
            <button class="btn" disabled={busy === record.id} onclick={() => assign(device, record, p.id)}>{p.name}</button>
          {/each}
          <button class="btn muted" disabled={busy === record.id} onclick={() => assign(device, record, null)}>{t("ignore")}</button>
        </div>
      {/each}
    </div>
  {/if}

  {#if feed.length}
    <h2 class="label">{t("recently")}</h2>
    <div class="strip">
      {#each feed as item (item.key)}
        <button class="pill" onclick={() => open(item.person, item.row)}>
          <Icon row={item.row} size={32} />
          <span class="text">{item.person.name}<small>{age(item.at, now, t).text}</small></span>
          <span class="value">{formatValues(item.row, item.values, lang)}{#if item.row.unit && !item.row.duration}<span class="unit">{item.row.unit}</span>{/if}</span>
        </button>
      {/each}
    </div>
  {/if}

  {#each active as { person, rows } (person.key)}
    <section class="person">
      <button class="who" onclick={() => open(person)}>
        <Avatar {person} size={36} />
        <span class="name">{person.name}{#if person.isMe}<span class="me">{t("you")}</span>{/if}</span>
        <span class="all">{t("seeAll")}<svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg></span>
      </button>
      <div class="grid">
        {#each rows.slice(0, SHOWN) as row (row.key)}
          <Tile
            {row}
            personId={person.storeId}
            {latest}
            points={points[person.storeId] ?? {}}
            span={t("span30")}
            {now}
            {t}
            {lang}
            spark={row.key === "sleep_session" ? sleepSpark(person.storeId) : null}
            foot={row.key === "sleep_session" ? sleepFoot(person.storeId) : null}
            onOpen={() => open(person, row)}
          />
        {/each}
      </div>
    </section>
  {/each}

  {#if quiet.length}
    <div class="quiet">
      {#each quiet as person (person.key)}<Avatar {person} size={28} />{/each}
      <span><b>{quiet.map((p) => p.name).join(", ")}</b> · {t("noReadingYet")}</span>
    </div>
  {/if}
  {#if !active.length}
    <div class="sheet"><Empty title={t("emptyTitle")} body={t("emptyBody")} /></div>
  {/if}

  {#each offers as offer (offer.key)}
    <div class="offer">
      <span>{#if offer.what}<b>{offer.name}</b> {t("offers", { what: offer.what })}{:else}<b>{offer.name}</b> · {t("inRange")}{/if}</span>
      <span class="actions">
        <button class="btn dark" onclick={() => navigate(offer.path)}>{t("add")}</button>
        {#if offer.ids}<button class="btn" disabled={busy === offer.key} onclick={() => dismiss(offer)}>{t("noThanks")}</button>{/if}
      </span>
    </div>
  {/each}
{/if}

<style>
  .head {
    margin: 4px 4px 24px;
  }
  h1 {
    margin: 0;
    font-size: 1.75rem;
    font-weight: 600;
    letter-spacing: -0.02em;
    line-height: 1.15;
  }
  h1::first-letter {
    text-transform: uppercase;
  }
  .head p {
    margin: 4px 0 0;
    color: var(--secondary-text-color);
  }
  .label {
    margin: 0 4px 10px;
    font-size: 0.9375rem;
    font-weight: 600;
  }
  .strip {
    display: flex;
    gap: 10px;
    margin: 0 -16px 24px;
    padding: 0 16px 4px;
    overflow-x: auto;
    scroll-snap-type: x mandatory;
    scroll-padding-inline: 16px;
    scrollbar-width: none;
  }
  button {
    font: inherit;
    color: inherit;
    cursor: pointer;
  }
  .pill {
    flex: none;
    display: flex;
    align-items: center;
    gap: 12px;
    height: 72px;
    padding: 0 16px 0 14px;
    border: 0;
    border-radius: 18px;
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
    text-align: left;
    scroll-snap-align: start;
  }
  .pill.alert {
    background: color-mix(in srgb, var(--lh-orange) 10%, var(--card-background-color));
  }
  .alert b {
    color: var(--lh-orange);
    font-weight: 600;
  }
  .text {
    display: grid;
    font-size: 0.875rem;
    line-height: 1.3;
    white-space: nowrap;
  }
  small {
    font-size: 0.75rem;
    color: var(--secondary-text-color);
  }
  .pill .value {
    margin-left: 4px;
    font-size: 1.0625rem;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
  }
  .unit {
    margin-left: 3px;
    font-size: 0.75rem;
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  .btn {
    flex: none;
    height: 32px;
    padding: 0 12px;
    border: 0;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-text-color) 7%, transparent);
    font-size: 0.8125rem;
    font-weight: 500;
  }
  .btn.muted {
    color: var(--secondary-text-color);
  }
  .btn.dark {
    background: var(--primary-text-color);
    color: var(--card-background-color);
  }
  .btn:disabled {
    opacity: 0.5;
  }
  .person {
    margin-top: 28px;
  }
  .who {
    display: flex;
    align-items: center;
    gap: 12px;
    width: 100%;
    margin-bottom: 12px;
    padding: 4px;
    border: 0;
    border-radius: 12px;
    background: none;
    text-align: left;
  }
  .who:hover .all {
    color: var(--primary-text-color);
  }
  .name {
    flex: 1;
    font-size: 1.0625rem;
    font-weight: 600;
  }
  .me {
    margin-left: 8px;
    padding: 2px 8px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-color) 12%, transparent);
    color: var(--primary-color);
    font-size: 0.75rem;
    font-weight: 600;
    vertical-align: 2px;
  }
  .all {
    display: inline-flex;
    align-items: center;
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  .all svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
  .grid {
    display: grid;
    gap: 12px;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  @media (min-width: 760px) {
    .grid {
      grid-template-columns: repeat(4, minmax(0, 1fr));
    }
  }
  .quiet,
  .offer,
  .sheet {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 28px;
    padding: 14px 16px;
    border-radius: var(--lh-radius);
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .quiet,
  .sheet {
    background: var(--card-background-color);
    box-shadow: var(--lh-shadow);
  }
  .quiet b,
  .offer b {
    color: var(--primary-text-color);
    font-weight: 500;
  }
  .offer {
    flex-wrap: wrap;
    margin-top: 16px;
    border: 1.5px dashed var(--divider-color);
  }
  .offer > span:first-child {
    flex: 1 1 16rem;
  }
  .actions {
    display: flex;
    gap: 8px;
  }
  .quiet :global(.avatar + .avatar) {
    margin-left: -18px;
    box-shadow: 0 0 0 2px var(--card-background-color);
  }
</style>
