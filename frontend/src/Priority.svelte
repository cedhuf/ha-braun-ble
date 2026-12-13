<script>
  import { mdiArrowDown, mdiArrowUp } from "@mdi/js";
  import { metricLabel, SOURCE_NAMES } from "./readings.js";

  let { hass, people, t, lang } = $props();

  const ws = (message) => hass.connection.sendMessagePromise(message);
  const stored = $derived(people.filter((p) => p.storeId));
  let who = $state(people.find((p) => p.storeId)?.storeId ?? "");
  // { conflicts, order } of the chosen person
  let data = $state(null);
  let saving = $state(null);
  let error = $state(null);

  $effect(() => {
    const person = who;
    data = null;
    error = null;
    if (person)
      ws({ type: "local_health/priority", person_id: person })
        .then((result) => who === person && (data = result))
        .catch((e) => (error = e.message));
  });

  const count = (n) => new Intl.NumberFormat(lang).format(n);
  const KINDS = ["device", "phone", "app"];
  const names = (family) => SOURCE_NAMES[family] ?? family;

  async function setKind(family, kind) {
    saving = family.family;
    error = null;
    try {
      await ws({ type: "local_health/sources/kind", family: family.family, origins: family.origins, kind });
      data = await ws({ type: "local_health/priority", person_id: who });
    } catch (e) {
      error = e.message;
    } finally {
      saving = null;
    }
  }

  async function move(conflict, index, by) {
    const families = conflict.families.slice();
    [families[index], families[index + by]] = [families[index + by], families[index]];
    const order = { ...data.order, [conflict.metric]: families.map((f) => f.family) };
    saving = conflict.metric;
    error = null;
    try {
      await ws({ type: "local_health/priority/set", person_id: who, order });
      data.order = order;
      conflict.families = families;
    } catch (e) {
      error = e.message;
    } finally {
      saving = null;
    }
  }
</script>

<p class="intro">{t("priorityIntro")}</p>

{#if stored.length > 1}
  <label class="who">
    <span>{t("priorityWho")}</span>
    <select bind:value={who}>
      {#each stored as p (p.storeId)}
        <option value={p.storeId}>{p.name}</option>
      {/each}
    </select>
  </label>
{/if}

{#if error}
  <p class="error" role="alert">{error}</p>
{/if}

{#if data}
  {#each data.conflicts as conflict (conflict.metric)}
    <section class="card" aria-busy={saving === conflict.metric}>
      <h2>{metricLabel(conflict.metric, t)}</h2>
      <p class="meta">
        {t(conflict.unit === "hour" ? "priorityHours" : "priorityDays", { n: count(conflict.shared) })}
      </p>
      <ol>
        {#each conflict.families as family, i (family.family)}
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
                  onchange={(e) => setKind(family, e.currentTarget.value)}
                >
                  {#each KINDS as kind (kind)}<option value={kind}>{t(`kind_${kind}`)}</option>{/each}
                </select>
                · {t(conflict.unit === "hour" ? "priorityHoursOf" : "priorityDaysOf", { n: count(family.count) })}
              </span>
            </span>
            <button
              class="icon"
              disabled={i === 0 || saving}
              onclick={() => move(conflict, i, -1)}
              aria-label={t("priorityUp", { name: names(family.family) })}
              title={t("priorityUp", { name: names(family.family) })}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiArrowUp} /></svg>
            </button>
            <button
              class="icon"
              disabled={i === conflict.families.length - 1 || saving}
              onclick={() => move(conflict, i, 1)}
              aria-label={t("priorityDown", { name: names(family.family) })}
              title={t("priorityDown", { name: names(family.family) })}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiArrowDown} /></svg>
            </button>
          </li>
        {/each}
      </ol>
    </section>
  {:else}
    <p class="intro">{t("priorityNone")}</p>
  {/each}
{:else if !error && who}
  <p class="intro" aria-live="polite">{t("loading")}</p>
{/if}

<style>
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
  select {
    padding: 8px 10px;
    font: inherit;
    font-size: 0.9375rem;
    color: var(--primary-text-color);
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: 8px;
  }
  .card {
    margin-bottom: 16px;
    padding: 16px 20px 12px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .card[aria-busy="true"] {
    opacity: 0.6;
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
  .error {
    color: var(--error-color);
  }
</style>
