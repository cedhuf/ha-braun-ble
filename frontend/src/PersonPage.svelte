<script>
  import { untrack } from "svelte";
  import { mdiArrowDown, mdiArrowUp, mdiEyeOffOutline, mdiEyeOutline, mdiPencilOutline } from "@mdi/js";
  import Avatar from "./Avatar.svelte";
  import Chart from "./Chart.svelte";
  import Empty from "./Empty.svelte";
  import Reading from "./Reading.svelte";
  import { ROWS, cell } from "./readings.js";

  let { hass, person, latest, now, t, lang } = $props();

  const RANGES = [
    { days: 7, key: "range7" },
    { days: 30, key: "range30" },
    { days: 365, key: "range365" },
    { days: null, key: "rangeAll" },
  ];
  const USER_DATA = "local_health";

  let days = $state(30);
  let points = $state({});
  let editing = $state(false);
  // Shared by every person: which charts come first, which are hidden.
  let layout = $state({ order: [], hidden: [] });

  // hass changes on every state change in the house; requests must not depend on it.
  const ws = (message) => untrack(() => hass.connection.sendMessagePromise(message));

  const readings = $derived(
    person.storeId
      ? ROWS.map((row) => ({ row, reading: cell(latest, person.storeId, row, lang) })).filter((r) => r.reading)
      : [],
  );
  const rank = (key) => {
    const i = layout.order.indexOf(key);
    return i === -1 ? layout.order.length + ROWS.findIndex((r) => r.key === key) : i;
  };
  const ordered = $derived([...readings].sort((a, b) => rank(a.row.key) - rank(b.row.key)));
  const shown = $derived(editing ? ordered : ordered.filter((r) => !layout.hidden.includes(r.row.key)));

  $effect(() => {
    ws({ type: "frontend/get_user_data", key: USER_DATA })
      .then(({ value }) => value?.charts && (layout = { order: value.charts.order ?? [], hidden: value.charts.hidden ?? [] }))
      .catch(() => {});
  });

  $effect(() => {
    const metrics = readings.flatMap((r) => r.row.metrics);
    if (!person.storeId || !metrics.length) return;
    latest; // a new reading reloads the charts
    ws({ type: "local_health/series", person_id: person.storeId, metrics, ...(days ? { days } : {}) }).then((p) => (points = p));
  });

  function save(next) {
    layout = next;
    ws({ type: "frontend/set_user_data", key: USER_DATA, value: { charts: next } }).catch(() => {});
  }

  function move(key, step) {
    const keys = ordered.map((r) => r.row.key);
    const i = keys.indexOf(key);
    [keys[i], keys[i + step]] = [keys[i + step], keys[i]];
    save({ ...layout, order: [...keys, ...layout.order.filter((k) => !keys.includes(k))] });
  }

  function toggle(key) {
    const hidden = layout.hidden.includes(key) ? layout.hidden.filter((k) => k !== key) : [...layout.hidden, key];
    save({ ...layout, hidden });
  }

  const empty = (row) => row.metrics.every((m) => !points[m]?.length);
</script>

<header class="who">
  <Avatar {person} size={56} />
  <div class="name">
    <h1>{person.name}</h1>
    {#if person.isMe}<span class="me">{t("you")}</span>{/if}
  </div>
  {#if readings.length}
    <button class="edit" class:on={editing} aria-pressed={editing} onclick={() => (editing = !editing)}>
      {#if editing}{t("finish")}{:else}<svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiPencilOutline} /></svg>{t("editCharts")}{/if}
    </button>
  {/if}
</header>

{#if readings.length}
  <div class="ranges" hidden={editing} role="radiogroup" aria-label={t("period")}>
    {#each RANGES as range (range.key)}
      <button role="radio" aria-checked={days === range.days} class:active={days === range.days} onclick={() => (days = range.days)}>
        {t(range.key)}
      </button>
    {/each}
  </div>

  <div class="charts">
    {#each shown as { row, reading }, i (row.key)}
      {@const off = layout.hidden.includes(row.key)}
      <section class="card" class:off class:editing>
        <header>
          <h2>{t(row.key)}{#if editing && off}<span class="state"> · {t("hidden")}</span>{/if}</h2>
          {#if editing}
            <div class="tools">
              <button class="tool" disabled={i === 0} aria-label={t("moveUp")} title={t("moveUp")} onclick={() => move(row.key, -1)}>
                <svg viewBox="0 0 24 24"><path d={mdiArrowUp} /></svg>
              </button>
              <button class="tool" disabled={i === shown.length - 1} aria-label={t("moveDown")} title={t("moveDown")} onclick={() => move(row.key, 1)}>
                <svg viewBox="0 0 24 24"><path d={mdiArrowDown} /></svg>
              </button>
              <button class="tool" aria-label={off ? t("showChart") : t("hideChart")} title={off ? t("showChart") : t("hideChart")} onclick={() => toggle(row.key)}>
                <svg viewBox="0 0 24 24"><path d={off ? mdiEyeOffOutline : mdiEyeOutline} /></svg>
              </button>
            </div>
          {:else}
            <Reading {reading} {now} {t} />
          {/if}
        </header>
        {#if !editing}
          {#if empty(row)}
            <p class="none">{t("noPeriod")}</p>
          {:else}
            <Chart {row} {points} {days} {t} {lang} />
          {/if}
        {/if}
      </section>
    {/each}
  </div>
{:else}
  <div class="sheet">
    <Empty title={t("personEmptyTitle", { name: person.name })} body={t("personEmptyBody")} />
  </div>
{/if}

<style>
  .who {
    display: flex;
    align-items: center;
    gap: 16px;
    margin: 8px 4px 20px;
  }
  .name {
    flex: 1;
    min-width: 0;
  }
  h1 {
    margin: 0;
    font-size: 1.5rem;
    font-weight: 500;
    line-height: 1.2;
    color: var(--primary-text-color);
  }
  .me {
    display: inline-block;
    margin-top: 4px;
    font-size: 0.8125rem;
    color: var(--primary-color);
    font-weight: 500;
  }
  button {
    font: inherit;
    cursor: pointer;
  }
  .edit {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 36px;
    padding: 0 14px;
    border: 1px solid var(--divider-color);
    border-radius: 999px;
    background: none;
    color: var(--primary-text-color);
    font-size: 0.875rem;
  }
  .edit.on {
    border-color: transparent;
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font-weight: 500;
  }
  .edit svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
  .ranges[hidden] {
    display: none;
  }
  .ranges {
    display: inline-flex;
    gap: 2px;
    margin: 0 0 16px;
    padding: 3px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-text-color) 6%, transparent);
  }
  .ranges button {
    min-height: 32px;
    padding: 0 14px;
    border: 0;
    border-radius: 999px;
    background: none;
    color: var(--secondary-text-color);
    font-size: 0.875rem;
    font-variant-numeric: tabular-nums;
  }
  .ranges button.active {
    background: var(--card-background-color);
    color: var(--primary-text-color);
    font-weight: 500;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12);
  }
  .charts {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, 26rem), 1fr));
    gap: 12px;
  }
  .card,
  .sheet {
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .card {
    padding: 14px 16px 12px;
  }
  .card.editing {
    padding-block: 10px;
  }
  .card.editing header {
    align-items: center;
    margin-bottom: 0;
  }
  .card.editing h2 {
    margin: 0;
  }
  .card.off header {
    opacity: 0.55;
  }
  .card header {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 8px;
  }
  h2 {
    margin: 4px 0 0;
    font-size: 0.9375rem;
    font-weight: 500;
    color: var(--secondary-text-color);
  }
  .tools {
    display: flex;
    gap: 2px;
  }
  .tool {
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    border: 0;
    border-radius: 50%;
    background: none;
    color: var(--primary-text-color);
  }
  .tool:hover:not(:disabled) {
    background: color-mix(in srgb, currentColor 10%, transparent);
  }
  .tool:disabled {
    opacity: 0.3;
    cursor: default;
  }
  .tool svg {
    width: 20px;
    height: 20px;
    fill: currentColor;
  }
  .none {
    margin: 0;
    padding: 24px 0 28px;
    font-size: 0.875rem;
    text-align: center;
    color: var(--secondary-text-color);
  }
</style>
