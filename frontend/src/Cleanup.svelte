<script>
  import { onMount } from "svelte";
  import { metricLabel, originLabel } from "./readings.js";

  let { hass, people, lang, t, onChanged } = $props();

  let result = $state(null);
  let busy = $state(false);
  // { items, dropCount, dropName } waiting for confirmation, per card key
  let pending = $state({});

  const top = (origin) => origin.split("/")[0];
  const personName = (id) => people.find((p) => p.storeId === id)?.name ?? "";
  const number = $derived(new Intl.NumberFormat(lang));
  const day = (ms) => new Date(ms).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" });

  // One card per person and pair of sources, so "keep all from Withings" covers every metric at once.
  const cards = $derived.by(() => {
    const byKey = new Map();
    for (const g of result?.groups ?? []) {
      const sides = top(g.origin_a) === top(g.origin_b) ? [g.origin_a, g.origin_b] : [top(g.origin_a), top(g.origin_b)];
      const key = `${g.person_id}|${sides.join("|")}`;
      if (!byKey.has(key)) byKey.set(key, { key, person_id: g.person_id, sides, groups: [] });
      byKey.get(key).groups.push(g);
    }
    return [...byKey.values()];
  });
  const several = $derived(new Set(cards.map((c) => c.person_id)).size > 1);

  async function load() {
    result = await hass.connection.sendMessagePromise({ type: "local_health/duplicates" });
  }
  onMount(load);

  const side = (card, origin) => card.sides.find((s) => origin === s || top(origin) === s);
  const label = (side) => originLabel(side, t);

  function ask(card, groups, keepSide) {
    const items = groups.map((g) => ({
      person_id: g.person_id,
      metric: g.metric,
      origin_a: g.origin_a,
      origin_b: g.origin_b,
      preferred: keepSide ? (side(card, g.origin_a) === keepSide ? g.origin_a : g.origin_b) : null,
    }));
    if (!keepSide) return settle(items);
    const other = card.sides.find((s) => s !== keepSide);
    pending[card.key] = {
      items,
      dropCount: groups.reduce((n, g) => n + g.count, 0),
      dropName: label(other),
    };
  }

  async function settle(items, key) {
    busy = true;
    try {
      await hass.connection.sendMessagePromise({ type: "local_health/duplicates/settle", items });
      if (key) delete pending[key];
      await load();
      onChanged();
    } finally {
      busy = false;
    }
  }

  async function unsettle(rule) {
    busy = true;
    try {
      const { person_id, metric, origin_a, origin_b } = rule;
      await hass.connection.sendMessagePromise({ type: "local_health/duplicates/unsettle", person_id, metric, origin_a, origin_b });
      await load();
    } finally {
      busy = false;
    }
  }
</script>

<p class="intro">{t("cleanupIntro")}</p>

{#if result}
  {#each cards as card (card.key)}
    {@const confirm = pending[card.key]}
    <section class="card">
      <header>
        <h2>{card.sides.map(label).join(" · ")}</h2>
        {#if several}<span class="who">{personName(card.person_id)}</span>{/if}
      </header>
      <div class="all">
        {#each card.sides as s (s)}
          <button class="primary" disabled={busy} onclick={() => ask(card, card.groups, s)}>{t("keepAllFrom", { name: label(s) })}</button>
        {/each}
      </div>
      {#if confirm}
        <div class="confirm" role="alert">
          <p>{t("confirmDrop", { n: number.format(confirm.dropCount), name: confirm.dropName })}</p>
          <div class="actions">
            <button class="primary" disabled={busy} onclick={() => settle(confirm.items, card.key)}>{t("confirm")}</button>
            <button class="text" disabled={busy} onclick={() => delete pending[card.key]}>{t("cancel")}</button>
          </div>
        </div>
      {/if}
      <ul>
        {#each card.groups as g (`${g.metric}|${g.origin_a}|${g.origin_b}`)}
          <li>
            <div class="line">
              <span class="metric">{metricLabel(g.metric, t)}</span>
              <span class="count">{t("duplicateCount", { n: number.format(g.count) })}</span>
            </div>
            <details>
              <summary>{t("examples")}</summary>
              <table>
                <thead><tr><th></th><th>{originLabel(g.origin_a, t)}</th><th>{originLabel(g.origin_b, t)}</th></tr></thead>
                <tbody>
                  {#each g.examples as e (e.at)}
                    <tr><td>{day(e.at)}</td><td>{number.format(e.a)}</td><td>{number.format(e.b)}</td></tr>
                  {/each}
                </tbody>
              </table>
            </details>
            <div class="choice" role="group" aria-label={metricLabel(g.metric, t)}>
              {#each card.sides as s (s)}
                <button disabled={busy} onclick={() => ask(card, [g], s)}>{label(s)}</button>
              {/each}
              <button disabled={busy} onclick={() => ask(card, [g], null)}>{t("keepBoth")}</button>
            </div>
          </li>
        {/each}
      </ul>
    </section>
  {:else}
    <p class="none">{t("noDuplicates")}</p>
  {/each}

  {#if result.rules.length}
    <h2 class="section">{t("rulesTitle")}</h2>
    <ul class="rules">
      {#each result.rules as r (`${r.person_id}|${r.metric}|${r.origin_a}|${r.origin_b}`)}
        {@const metric = metricLabel(r.metric, t)}
        <li>
          <span>
            {r.preferred
              ? t("ruleKeep", { metric, keep: originLabel(r.preferred, t), other: originLabel(r.preferred === r.origin_a ? r.origin_b : r.origin_a, t) })
              : t("ruleBoth", { metric, a: originLabel(r.origin_a, t), b: originLabel(r.origin_b, t) })}
            {#if several}<span class="who">{personName(r.person_id)}</span>{/if}
          </span>
          <button class="text" disabled={busy} onclick={() => unsettle(r)}>{t("removeRule")}</button>
        </li>
      {/each}
    </ul>
  {/if}
{/if}

<style>
  .intro {
    margin: 0 4px 16px;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  .card {
    margin-bottom: 16px;
    padding: 16px 20px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  header {
    display: flex;
    align-items: baseline;
    gap: 10px;
  }
  h2 {
    margin: 0;
    font-size: 1.0625rem;
    font-weight: 500;
  }
  .who {
    margin-left: 6px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .all {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 12px;
  }
  .confirm {
    margin-top: 12px;
    padding: 12px 14px;
    background: color-mix(in srgb, var(--warning-color, #f4b400) 12%, transparent);
    border-radius: 8px;
  }
  .confirm p {
    margin: 0 0 10px;
    line-height: 1.45;
  }
  .actions {
    display: flex;
    gap: 8px;
  }
  ul {
    margin: 12px 0 0;
    padding: 0;
    list-style: none;
  }
  li {
    padding: 12px 0;
    border-top: 1px solid var(--divider-color);
  }
  .line {
    display: flex;
    justify-content: space-between;
    gap: 12px;
  }
  .metric {
    font-size: 0.9375rem;
  }
  .count {
    font-size: 0.875rem;
    font-variant-numeric: tabular-nums;
    color: var(--secondary-text-color);
  }
  details {
    margin-top: 6px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  summary {
    cursor: pointer;
  }
  table {
    width: 100%;
    margin-top: 6px;
    border-collapse: collapse;
    font-variant-numeric: tabular-nums;
  }
  th,
  td {
    padding: 3px 4px;
    text-align: right;
    font-weight: 400;
  }
  th:first-child,
  td:first-child {
    text-align: left;
  }
  .choice {
    display: inline-flex;
    flex-wrap: wrap;
    margin-top: 10px;
    border: 1px solid var(--divider-color);
    border-radius: 999px;
    overflow: hidden;
  }
  .choice button {
    padding: 6px 12px;
    font: inherit;
    font-size: 0.8125rem;
    color: var(--primary-text-color);
    background: none;
    border: 0;
    cursor: pointer;
  }
  .choice button + button {
    border-left: 1px solid var(--divider-color);
  }
  .choice button:hover {
    background: color-mix(in srgb, var(--primary-color) 10%, transparent);
  }
  .primary {
    padding: 8px 16px;
    font: inherit;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--text-primary-color, #fff);
    background: var(--primary-color);
    border: 0;
    border-radius: 999px;
    cursor: pointer;
  }
  .text {
    padding: 8px 12px;
    font: inherit;
    font-size: 0.875rem;
    color: var(--primary-color);
    background: none;
    border: 0;
    cursor: pointer;
  }
  button:disabled {
    opacity: 0.4;
    cursor: default;
  }
  .none {
    margin: 0 4px;
    color: var(--secondary-text-color);
  }
  .section {
    margin: 28px 4px 8px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .rules {
    margin: 0;
    padding: 0 16px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .rules li {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    font-size: 0.9375rem;
  }
  .rules li:first-child {
    border-top: 0;
  }
</style>
