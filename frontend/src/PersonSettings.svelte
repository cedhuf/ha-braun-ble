<script>
  import { ws } from "./state.svelte.js";
  import Avatar from "./Avatar.svelte";

  let { person, people, devices, sources, t, onChanged, onOpen, onRemoved } = $props();

  const body = $derived(person.body ?? {});
  // Edited values; null fields take the stored ones.
  let name = $state(null);
  let haPerson = $state(undefined);
  let height = $state(null);
  let birthDate = $state(null);
  let sex = $state(null);
  let busy = $state(false);
  let error = $state(null);

  const freeHa = $derived(people.filter((p) => p.haPerson && (!p.storeId || p.key === person.key)));
  const feeds = $derived([
    ...devices.paired
      .filter((d) => person.storeId && d.people.some((p) => p.person_id === person.storeId))
      .map((d) => ({ label: d.title, path: `/settings/device/${encodeURIComponent(d.subentry_id)}` })),
    ...sources
      .filter((s) => person.storeId && s.entities.some((e) => e.person_id === person.storeId))
      .map((s) => ({ label: s.title, path: `/settings/source/${encodeURIComponent(s.config_entry_id)}` })),
  ]);

  async function save() {
    busy = true;
    error = null;
    try {
      let id = person.storeId;
      if (!id) id = (await ws({ type: "local_health/person/add", ha_person: person.haPerson })).person_id;
      const update = { type: "local_health/person/update", person_id: id };
      if (name !== null && name.trim() && name.trim() !== person.name) update.name = name.trim();
      if (haPerson !== undefined && haPerson !== person.haPerson) update.ha_person = haPerson || null;
      update.height = Number(height ?? body.height) || null;
      update.birth_date = (birthDate ?? body.birth_date) || null;
      update.sex = (sex ?? body.sex) || null;
      await ws(update);
      onChanged();
    } catch (e) {
      error = e.code === "already_followed" ? t("alreadyFollowed") : e.message;
    } finally {
      busy = false;
    }
  }

  async function remove() {
    if (!confirm(t("deletePersonConfirm", { name: person.name }))) return;
    busy = true;
    error = null;
    try {
      await ws({ type: "local_health/data/delete", person_id: person.storeId });
      onRemoved();
    } catch (e) {
      error = e.code === "import_running" ? t("deleteImportRunning") : e.message;
      busy = false;
    }
  }
</script>

<div class="detail">
  <section class="lh-card who">
    <Avatar {person} size={48} />
    <div>
      <p class="name">{person.name}</p>
      <p class="meta">{person.haPerson ? t("haAccount") : t("guest")}</p>
    </div>
  </section>

  <h2>{t("identity")}</h2>
  <section class="lh-card form">
    {#if !person.haPerson}
      <label>
        <span>{t("name")}</span>
        <input class="lh-select" value={name ?? person.name} oninput={(e) => (name = e.currentTarget.value)} disabled={busy} />
      </label>
    {/if}
    <label>
      <span>{t("haPerson")}</span>
      <select class="lh-select" value={haPerson ?? person.haPerson ?? ""} onchange={(e) => (haPerson = e.currentTarget.value)} disabled={busy}>
        <option value="">{t("noHaPerson")}</option>
        {#each freeHa as p (p.key)}
          <option value={p.haPerson}>{p.name}</option>
        {/each}
      </select>
    </label>
  </section>

  <h2>{t("bodyProfile")}</h2>
  <section class="lh-card form">
    <p class="hint">{t("bodyProfileHint")}</p>
    <label>
      <span>{t("height")}</span>
      <span class="unit">
        <input class="lh-select" type="number" min="50" max="250" step="1" value={height ?? body.height ?? ""} oninput={(e) => (height = e.currentTarget.value)} disabled={busy} />
        cm
      </span>
    </label>
    <label>
      <span>{t("birthDate")}</span>
      <input class="lh-select" type="date" value={birthDate ?? body.birth_date ?? ""} oninput={(e) => (birthDate = e.currentTarget.value)} disabled={busy} />
    </label>
    <label>
      <span>{t("sex")}</span>
      <select class="lh-select" value={sex ?? body.sex ?? ""} onchange={(e) => (sex = e.currentTarget.value)} disabled={busy}>
        <option value="">{t("notSet")}</option>
        <option value="female">{t("female")}</option>
        <option value="male">{t("male")}</option>
      </select>
    </label>
  </section>

  <button class="lh-button save" disabled={busy} onclick={save}>{busy ? t("working") : t("save")}</button>
  {#if error}
    <p class="lh-error" role="alert">{error}</p>
  {/if}

  {#if feeds.length}
    <h2>{t("feeds")}</h2>
    <ul class="lh-card feeds">
      {#each feeds as feed (feed.path)}
        <li><button class="flat" onclick={() => onOpen(feed.path)}>{feed.label}</button></li>
      {/each}
    </ul>
  {/if}

  {#if person.storeId}
    <h2>{t("deleteData")}</h2>
    <section class="lh-card form">
      <p class="hint">{t("deletePersonBody")}</p>
      <div class="actions">
        <button class="flat" onclick={() => onOpen("/settings/export")}>{t("exportFirst")}</button>
        <button class="lh-danger" disabled={busy} onclick={remove}>{t("deletePerson", { name: person.name })}</button>
      </div>
    </section>
  {/if}
</div>

<style>
  .detail {
    display: grid;
  }
  h2 {
    margin: 28px 4px 8px;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--secondary-text-color);
  }
  .who {
    display: flex;
    align-items: center;
    gap: 16px;
  }
  .name {
    margin: 0;
    font-size: 1.125rem;
    font-weight: 500;
  }
  .meta,
  .hint {
    margin: 2px 0 0;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  .form {
    display: grid;
    gap: 14px;
  }
  label {
    display: grid;
    gap: 6px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  label input,
  label select {
    max-width: 280px;
  }
  .unit {
    display: flex;
    align-items: center;
    gap: 8px;
    color: var(--primary-text-color);
  }
  .unit input {
    width: 96px;
    font-variant-numeric: tabular-nums;
  }
  .save {
    justify-self: start;
    margin-top: 16px;
  }
  .feeds {
    margin: 0;
    padding: 4px 8px;
    list-style: none;
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 12px;
  }
  button {
    font: inherit;
    cursor: pointer;
  }
  .flat {
    padding: 8px 10px;
    border: 0;
    border-radius: 8px;
    background: none;
    color: var(--primary-color);
    font-size: 0.875rem;
    font-weight: 500;
  }
  .flat:hover {
    background: color-mix(in srgb, var(--primary-color) 10%, transparent);
  }
</style>
