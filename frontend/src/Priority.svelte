<script>
  import { ws } from "./state.svelte.js";
  import { mdiArrowDown, mdiArrowUp, mdiChevronDown, mdiTrashCanOutline } from "@mdi/js";
  import { metricLabel, SOURCE_NAMES } from "./readings.js";
  import Loading from "./Loading.svelte";

  let { people, t, lang } = $props();

  const stored = $derived(people.filter((p) => p.storeId));
  let who = $state(people.find((p) => p.storeId)?.storeId ?? "");
  // { metrics: [{ metric, families }], order } of the chosen person
  let data = $state(null);
  // { metric: conflict, or null while loading or when no hour is shared } of the open metrics
  let open = $state({});
  let saving = $state(null);
  let error = $state(null);

  const load = (person) =>
    ws({ type: "local_health/priority", person_id: person }).then((result) => who === person && (data = result));

  $effect(() => {
    const person = who;
    data = null;
    open = {};
    error = null;
    if (person) load(person).catch((e) => (error = e.message));
  });

  const count = (n) => new Intl.NumberFormat(lang).format(n);
  const KINDS = ["device", "phone", "app"];
  const names = (family) => SOURCE_NAMES[family] ?? family;

  async function detail(metric) {
    const person = who;
    open[metric] = null;
    const found = await ws({ type: "local_health/priority", person_id: person, metric });
    if (who === person && metric in open) open[metric] = found ?? false;
  }

  function toggle(metric) {
    if (metric in open) delete open[metric];
    else detail(metric).catch((e) => (error = e.message));
  }

  async function run(key, work) {
    saving = key;
    error = null;
    try {
      await work();
    } catch (e) {
      error = e.message;
    } finally {
      saving = null;
    }
  }

  const setKind = (item, family, kind) =>
    run(item.metric, async () => {
      await ws({ type: "local_health/sources/kind", family: family.family, origins: family.origins, kind });
      await load(who);
      await Promise.all(Object.keys(open).map(detail));
    });

  const move = (item, families, index, by) =>
    run(item.metric, async () => {
      const list = families.slice();
      [list[index], list[index + by]] = [list[index + by], list[index]];
      const order = { ...data.order, [item.metric]: list.map((f) => f.family) };
      await ws({ type: "local_health/priority/set", person_id: who, order });
      data.order = order;
      const rank = (f) => order[item.metric].indexOf(f.family);
      item.families.sort((a, b) => rank(a) - rank(b));
      open[item.metric]?.families.sort((a, b) => rank(a) - rank(b));
    });

  function remove(item, family) {
    const name = names(family.family);
    if (!confirm(t("priorityDeleteConfirm", { name, metric: metricLabel(item.metric, t) }))) return;
    run(item.metric, async () => {
      await ws({ type: "local_health/priority/delete", person_id: who, metric: item.metric, origins: family.origins });
      await load(who);
      if (data.metrics.some((m) => m.metric === item.metric)) await detail(item.metric);
      else delete open[item.metric];
    });
  }
</script>

<p class="intro">{t("priorityIntro")}</p>

{#if stored.length > 1}
  <label class="who">
    <span>{t("priorityWho")}</span>
    <select class="lh-select" bind:value={who}>
      {#each stored as p (p.storeId)}
        <option value={p.storeId}>{p.name}</option>
      {/each}
    </select>
  </label>
{/if}

{#if error}
  <p class="lh-error" role="alert">{error}</p>
{/if}

{#if data}
  {#each data.metrics as item (item.metric)}
    {@const shown = item.metric in open}
    {@const conflict = open[item.metric]}
    {@const families = conflict?.families ?? item.families}
    <section class="lh-card" aria-busy={saving === item.metric}>
      <button class="head" aria-expanded={shown} onclick={() => toggle(item.metric)}>
        <span class="body">
          <h2>{metricLabel(item.metric, t)}</h2>
          <span class="meta">
            {#if shown && conflict}
              {t(conflict.unit === "hour" ? "priorityHours" : "priorityDays", { n: count(conflict.shared) })}
            {:else if shown && conflict === false}
              {t("priorityNoShared")}
            {:else}
              {t("priorityFirst", { name: names(item.families[0].family), n: item.families.length })}
            {/if}
          </span>
        </span>
        <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronDown} /></svg>
      </button>
      {#if shown && conflict === null}
        <Loading label={t("loading")} lines={item.families.length} />
      {:else if shown}
        <ol>
          {#each families as family, i (family.family)}
            <li class:first={i === 0}>
              <span class="rank">{i + 1}</span>
              <span class="body">
                <span class="name">{names(family.family)}</span>
                <span class="meta">
                  <select
                    class="kind"
                    value={family.kind}
                    disabled={saving}
                    aria-label={t("priorityKind", { name: names(family.family) })}
                    onchange={(e) => setKind(item, family, e.currentTarget.value)}
                  >
                    {#each KINDS as kind (kind)}<option value={kind}>{t(`kind_${kind}`)}</option>{/each}
                  </select>
                  {#if family.count != null}
                    · {t(conflict.unit === "hour" ? "priorityHoursOf" : "priorityDaysOf", { n: count(family.count) })}
                  {/if}
                </span>
              </span>
              <button
                class="icon"
                disabled={i === 0 || saving}
                onclick={() => move(item, families, i, -1)}
                aria-label={t("priorityUp", { name: names(family.family) })}
                title={t("priorityUp", { name: names(family.family) })}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiArrowUp} /></svg>
              </button>
              <button
                class="icon"
                disabled={i === families.length - 1 || saving}
                onclick={() => move(item, families, i, 1)}
                aria-label={t("priorityDown", { name: names(family.family) })}
                title={t("priorityDown", { name: names(family.family) })}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiArrowDown} /></svg>
              </button>
              <button
                class="icon"
                disabled={saving}
                onclick={() => remove(item, family)}
                aria-label={t("priorityDelete", { name: names(family.family) })}
                title={t("priorityDelete", { name: names(family.family) })}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiTrashCanOutline} /></svg>
              </button>
            </li>
          {/each}
        </ol>
      {/if}
    </section>
  {:else}
    <p class="intro">{t("priorityNone")}</p>
  {/each}
{:else if !error && who}
  <div class="lh-card"><Loading label={t("loading")} lines={4} /></div>
{/if}

<style>
  .lh-card {
    margin-bottom: 16px;
    padding-bottom: 12px;
  }
  .intro {
    margin: 0 0 16px;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  .who {
    display: grid;
    gap: 6px;
    margin-bottom: 16px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .lh-card[aria-busy="true"] {
    opacity: 0.6;
  }
  .head {
    display: flex;
    gap: 12px;
    align-items: center;
    width: 100%;
    padding: 0;
    font: inherit;
    color: inherit;
    text-align: start;
    background: none;
    border: 0;
    cursor: pointer;
  }
  .chevron {
    width: 24px;
    height: 24px;
    fill: var(--secondary-text-color);
    transition: transform 0.2s;
  }
  .head[aria-expanded="true"] .chevron {
    transform: rotate(180deg);
  }
  h2 {
    margin: 0;
    font-size: 1.125rem;
    font-weight: 500;
  }
  .meta {
    margin: 2px 0 0;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  ol {
    margin: 12px 0 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    gap: 12px;
    align-items: center;
    padding: 8px 0;
    border-top: 1px solid var(--divider-color);
  }
  .rank {
    width: 1.5em;
    font-variant-numeric: tabular-nums;
    color: var(--secondary-text-color);
    text-align: center;
  }
  .first .rank {
    font-weight: 600;
    color: var(--primary-color);
  }
  .body {
    display: grid;
    flex: 1;
    min-width: 0;
  }
  .name {
    overflow-wrap: anywhere;
  }
  .icon {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    padding: 0;
    color: var(--primary-text-color);
    background: none;
    border: 0;
    border-radius: 50%;
    cursor: pointer;
  }
  .icon:hover:not(:disabled) {
    background: var(--secondary-background-color);
  }
  .icon:disabled {
    opacity: 0.25;
    cursor: default;
  }
  .icon svg {
    width: 20px;
    height: 20px;
    fill: currentColor;
  }
  .kind {
    padding: 0 2px;
    font: inherit;
    color: inherit;
    background: none;
    border: 0;
    border-bottom: 1px dashed var(--divider-color);
    cursor: pointer;
  }
</style>
