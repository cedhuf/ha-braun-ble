<script>
  import { mdiCheck } from "@mdi/js";
  import { SvelteSet } from "svelte/reactivity";
  import { SOURCE_NAMES as NAMES } from "./readings.js";

  let { hass, sources, people, t, onChanged, flat = false, titled = true } = $props();
  const choosable = $derived(people.filter((p) => p.haPerson));
  const me = $derived(choosable.find((p) => p.isMe) ?? choosable[0]);

  const fold = (text) => text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
  const words = (text) => fold(text).split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  // An account titled after a person (Google Health names it after its owner) belongs to that person.
  const owner = (title) => {
    const titleWords = words(title);
    return choosable.find((p) => fold(p.name) === fold(title) || titleWords.includes(words(p.name)[0]));
  };

  // Per source: ticked entities, chosen person, progress and outcome.
  let picks = $state({});
  $effect(() => {
    for (const source of sources) {
      picks[source.config_entry_id] ??= {
        ticked: new SvelteSet(source.entities.filter((e) => !e.person_id).map((e) => e.entity_id)),
        person: (owner(source.title) ?? me)?.haPerson,
        busy: false,
        added: null,
      };
    }
  });

  const personName = (id) => people.find((p) => p.storeId === id)?.name ?? "";

  async function link(source) {
    const pick = picks[source.config_entry_id];
    pick.busy = true;
    try {
      const { added } = await hass.connection.sendMessagePromise({
        type: "local_health/link",
        entity_ids: [...pick.ticked],
        ha_person: pick.person,
      });
      pick.added = added;
      pick.ticked.clear();
      onChanged();
    } finally {
      pick.busy = false;
    }
  }

  async function unlink(entities) {
    const entity_ids = entities.map((e) => e.entity_id);
    await hass.connection.sendMessagePromise({ type: "local_health/unlink", entity_ids });
    onChanged();
  }
</script>

<div class="sources" class:flat>
  {#each sources as source (source.config_entry_id)}
    {@const pick = picks[source.config_entry_id]}
    {#if pick}
      {@const open = source.entities.filter((e) => !e.person_id)}
      {@const kept = source.entities.filter((e) => e.person_id)}
      <section class="source">
        <header class:bare={!titled}>
          {#if titled}
            <h2>{NAMES[source.domain] ?? source.domain}</h2>
            {#if source.title !== NAMES[source.domain]}<span class="account">{source.title}</span>{/if}
          {/if}
          {#if kept.length > 1}
            <button class="text end" onclick={() => unlink(kept)}>{t("stopAll")}</button>
          {/if}
        </header>

        {#if open.length}
          <div class="for">
              <label class="person">
                <span>{t("forPerson")}</span>
                <select bind:value={pick.person} disabled={pick.busy}>
                  {#each choosable as person (person.key)}
                    <option value={person.haPerson}>{person.name}</option>
                  {/each}
                </select>
              </label>
          </div>
        {/if}

        <ul>
          {#each source.entities as entity (entity.entity_id)}
            <li class:linked={entity.person_id}>
              {#if entity.person_id}
                <span class="mark" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiCheck} /></svg></span>
              {:else}
                <input
                  type="checkbox"
                  id="pick-{entity.entity_id}"
                  checked={pick.ticked.has(entity.entity_id)}
                  disabled={pick.busy}
                  onchange={(e) => (e.currentTarget.checked ? pick.ticked.add(entity.entity_id) : pick.ticked.delete(entity.entity_id))}
                />
              {/if}
              <label for="pick-{entity.entity_id}">
                <span class="metric">{t(entity.metric)}</span>
                <span class="entity">{entity.name}{entity.daily ? `, ${t("daily")}` : ""}</span>
              </label>
              {#if entity.person_id}
                <span class="who">{personName(entity.person_id)}</span>
                <button class="text" onclick={() => unlink([entity])}>{t("unlink")}</button>
              {/if}
            </li>
          {/each}
        </ul>

        {#if open.length}
          <footer>
            <button class="primary" disabled={pick.busy || !pick.ticked.size || !pick.person} onclick={() => link(source)}>
              {#if pick.busy}{t("linking")}...{:else if pick.ticked.size === 1}{t("linkOne")}{:else}{t("link", { n: pick.ticked.size })}{/if}
            </button>
          </footer>
        {/if}
        {#if pick.added !== null}
          <p class="added" role="status">{t("added", { n: pick.added })}</p>
        {/if}
      </section>
    {/if}
  {/each}
</div>

<style>
  .sources {
    display: grid;
    gap: 16px;
  }
  .flat {
    gap: 0;
  }
  .flat .source {
    border: 0;
    border-radius: 0;
    background: none;
  }
  .flat .source + .source {
    border-top: 1px solid var(--divider-color);
  }
  .flat header,
  .flat footer {
    padding-inline: 4px;
  }
  .flat ul {
    padding: 0;
  }
  .flat footer {
    border-top: 0;
  }
  .end {
    margin-left: auto;
  }
  .source {
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
    overflow: hidden;
  }
  header {
    display: flex;
    align-items: baseline;
    gap: 10px;
    padding: 16px 20px 8px;
  }
  h2 {
    margin: 0;
    font-size: 1.0625rem;
    font-weight: 500;
    color: var(--primary-text-color);
  }
  header.bare {
    padding-bottom: 0;
  }
  .account {
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  ul {
    margin: 0;
    padding: 0 8px;
    list-style: none;
  }
  li {
    display: flex;
    align-items: center;
    gap: 12px;
    min-height: 52px;
    padding: 4px 12px;
    border-radius: 8px;
  }
  li:not(.linked):hover {
    background: color-mix(in srgb, var(--primary-text-color) 4%, transparent);
  }
  input[type="checkbox"] {
    flex: none;
    width: 18px;
    height: 18px;
    margin: 0;
    accent-color: var(--primary-color);
    cursor: pointer;
  }
  .mark {
    display: grid;
    place-items: center;
    flex: none;
    width: 18px;
    height: 18px;
  }
  .mark svg {
    width: 18px;
    height: 18px;
    fill: var(--primary-color);
  }
  label {
    display: grid;
    flex: 1;
    min-width: 0;
    gap: 1px;
    cursor: pointer;
  }
  .linked label {
    cursor: default;
  }
  .metric {
    font-size: 0.9375rem;
    color: var(--primary-text-color);
  }
  .entity {
    overflow: hidden;
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .who {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
    white-space: nowrap;
  }
  footer {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: 12px;
    margin-top: 8px;
    padding: 14px 20px 16px;
    border-top: 1px solid var(--divider-color);
  }
  .for {
    padding: 0 20px 8px;
  }
  .flat .for {
    padding-inline: 4px;
  }
  .person {
    display: flex;
    flex: none;
    align-items: center;
    gap: 8px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
    cursor: default;
  }
  select {
    min-height: 36px;
    padding: 0 10px;
    border: 1px solid var(--divider-color);
    border-radius: 8px;
    background: var(--card-background-color);
    color: var(--primary-text-color);
    font: inherit;
  }
  button {
    font: inherit;
    cursor: pointer;
  }
  .primary {
    min-height: 40px;
    padding: 0 20px;
    border: 0;
    border-radius: 999px;
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font-weight: 500;
    transition: opacity 160ms cubic-bezier(0.16, 1, 0.3, 1);
  }
  .primary:disabled {
    opacity: 0.45;
    cursor: default;
  }
  .text {
    padding: 6px 10px;
    border: 0;
    border-radius: 8px;
    background: none;
    color: var(--primary-color);
    font-size: 0.875rem;
    font-weight: 500;
  }
  .text:hover {
    background: color-mix(in srgb, var(--primary-color) 10%, transparent);
  }
  .added {
    margin: 0;
    padding: 0 20px 16px;
    font-size: 0.875rem;
    color: var(--primary-color);
  }
</style>
