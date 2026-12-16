<script>
  import {
    mdiBluetooth,
    mdiChevronRight,
    mdiDatabaseExportOutline,
    mdiFileImportOutline,
    mdiPlus,
    mdiAccountPlusOutline,
    mdiSortVariant,
    mdiTransitConnectionVariant,
  } from "@mdi/js";
  import Avatar from "./Avatar.svelte";
  import FlowDialog from "./FlowDialog.svelte";
  import { ws } from "./state.svelte.js";
  import { age, IMPORTS, SOURCE_NAMES as NAMES } from "./readings.js";

  let { hass, people, sources, devices, imports, now, lang, t, onOpen, onChanged } = $props();

  function importStatus(format) {
    const last = imports?.[format];
    if (!last) return t("neverImported");
    const n = Object.values(last.counts).reduce((a, b) => a + b, 0);
    const date = new Date(last.at).toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" });
    return t("importedOn", { date, n: new Intl.NumberFormat(lang).format(n) });
  }

  // { address? } while the add dialog is open
  let flow = $state(null);

  // The guest name being typed, or null while the add row is closed.
  let guest = $state(null);
  let adding = $state(false);

  async function addGuest(event) {
    event.preventDefault();
    if (!guest?.trim()) return;
    adding = true;
    try {
      const { person_id } = await ws({ type: "local_health/person/add", name: guest.trim() });
      guest = null;
      onChanged();
      onOpen(`/settings/person/${encodeURIComponent(person_id)}`);
    } finally {
      adding = false;
    }
  }

  function personStatus(person) {
    const parts = [person.haPerson ? t("haAccount") : t("guest")];
    const body = person.body ?? {};
    if (!person.storeId) parts.push(t("notFollowed"));
    else if (!(body.height && body.birth_date && body.sex)) parts.push(t("noBodyProfile"));
    return parts.join(" · ");
  }

  function sourceStatus(source) {
    const kept = source.entities.filter((e) => e.person_id).length;
    const open = source.entities.length - kept;
    return [kept && t("keptCount", { n: kept }), open && t("available", { n: open })].filter(Boolean).join(", ");
  }

  function deviceStatus(device) {
    if (device.disabled) return t("disabledDevice");
    const parts = [device.last_synced ? t("lastSynced", { age: age(new Date(device.last_synced), now, t).text }) : t("neverSynced")];
    if (device.pending.length) parts.push(t("toAttributeCount", { n: device.pending.length }));
    return parts.join(", ");
  }
</script>

{#each devices.nearby as found (found.address)}
  <div class="found" role="status">
    <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiBluetooth} /></svg></span>
    <span class="text"><strong>{found.model}</strong> {t("isInRange")}</span>
    <button class="lh-button" onclick={() => (flow = { address: found.address })}>{t("add")}</button>
  </div>
{/each}

<h2>{t("people")}</h2>
<ul class="list">
  {#each people as person (person.key)}
    <li>
      <button class="row" onclick={() => onOpen(`/settings/person/${encodeURIComponent(person.key)}`)}>
        <Avatar {person} size={36} />
        <span class="body">
          <span class="name">{person.name}</span>
          <span class="meta">{personStatus(person)}</span>
        </span>
        <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
      </button>
    </li>
  {/each}
  <li>
    {#if guest === null}
      <button class="row add" onclick={() => (guest = "")}>
        <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiAccountPlusOutline} /></svg></span>
        <span class="body"><span class="name">{t("addGuest")}</span></span>
      </button>
    {:else}
      <form class="row guest" onsubmit={addGuest}>
        <!-- svelte-ignore a11y_autofocus -->
        <input class="lh-select" bind:value={guest} placeholder={t("guestName")} aria-label={t("guestName")} autofocus disabled={adding} />
        <button class="lh-button" type="submit" disabled={adding || !guest.trim()}>{t("add")}</button>
        <button class="cancel" type="button" onclick={() => (guest = null)}>{t("cancel")}</button>
      </form>
    {/if}
  </li>
</ul>

<h2>{t("integrations")}</h2>
<ul class="list">
  {#each sources as source (source.config_entry_id)}
    {@const name = NAMES[source.domain] ?? source.domain}
    <li>
      <button class="row" onclick={() => onOpen(`/settings/source/${encodeURIComponent(source.config_entry_id)}`)}>
        <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiTransitConnectionVariant} /></svg></span>
        <span class="body">
          <span class="name">{name}{#if source.title !== name}<span class="account">{source.title}</span>{/if}</span>
          <span class="meta">{sourceStatus(source)}</span>
        </span>
        <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
      </button>
    </li>
  {:else}
    <li class="none">{t("noSourcesBody")}</li>
  {/each}
</ul>

<h2>{t("devices")}</h2>
<ul class="list">
  {#each devices.paired as device (device.subentry_id)}
    <li>
      <button class="row" onclick={() => onOpen(`/settings/device/${encodeURIComponent(device.subentry_id)}`)}>
        <span class="glyph" class:off={device.disabled} aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiBluetooth} /></svg></span>
        <span class="body">
          <span class="name">{device.title}</span>
          <span class="meta">{[device.people.map((p) => p.name).join(", "), deviceStatus(device)].filter(Boolean).join(" · ")}</span>
        </span>
        <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
      </button>
    </li>
  {/each}
  <li>
    <button class="row add" onclick={() => (flow = {})}>
      <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiPlus} /></svg></span>
      <span class="body"><span class="name">{t("addDevice")}</span></span>
    </button>
  </li>
</ul>

<h2>{t("importedFiles")}</h2>
<ul class="list">
  {#each Object.entries(IMPORTS) as [format, name] (format)}
    <li>
      <button class="row" onclick={() => onOpen(`/settings/import/${format}`)}>
        <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiFileImportOutline} /></svg></span>
        <span class="body">
          <span class="name">{t(name)}</span>
          <span class="meta">{importStatus(format)}</span>
        </span>
        <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
      </button>
    </li>
  {/each}
</ul>

<h2>{t("yourData")}</h2>
<ul class="list">
  <li>
    <button class="row" onclick={() => onOpen("/settings/priority")}>
      <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiSortVariant} /></svg></span>
      <span class="body">
        <span class="name">{t("priority")}</span>
        <span class="meta">{t("priorityMeta")}</span>
      </span>
      <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
    </button>
  </li>
  <li>
    <button class="row" onclick={() => onOpen("/settings/export")}>
      <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiDatabaseExportOutline} /></svg></span>
      <span class="body">
        <span class="name">{t("data")}</span>
        <span class="meta">{t("dataMeta")}</span>
      </span>
      <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
    </button>
  </li>
</ul>

{#if flow}
  <FlowDialog
    {hass}
    {t}
    entryId={devices.entry_id}
    address={flow.address}
    note={t("supported", { models: devices.supported.join(", ") })}
    onClose={(changed) => {
      flow = null;
      if (changed) onChanged();
    }}
  />
{/if}

<style>
  .lh-button {
    flex: none;
  }
  h2 {
    margin: 28px 4px 8px;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--secondary-text-color);
  }
  .found + h2,
  h2:first-child {
    margin-top: 8px;
  }
  .found {
    display: flex;
    align-items: center;
    gap: 14px;
    margin-bottom: 12px;
    padding: 12px 12px 12px 16px;
    background: color-mix(in srgb, var(--primary-color) 8%, var(--card-background-color));
    border: 1px solid color-mix(in srgb, var(--primary-color) 30%, transparent);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .found .text {
    flex: 1;
    min-width: 0;
    font-size: 0.9375rem;
    color: var(--primary-text-color);
  }
  .found strong {
    font-weight: 500;
  }
  .list {
    margin: 0;
    padding: 0;
    list-style: none;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
    overflow: hidden;
  }
  li + li {
    border-top: 1px solid var(--divider-color);
  }
  .none {
    padding: 16px;
    font-size: 0.875rem;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  .row {
    display: flex;
    align-items: center;
    gap: 14px;
    width: 100%;
    min-height: 64px;
    padding: 10px 12px 10px 16px;
    border: 0;
    background: none;
    color: inherit;
    font: inherit;
    text-align: left;
    cursor: pointer;
  }
  .guest {
    gap: 10px;
    cursor: default;
  }
  .guest input {
    flex: 1;
    min-width: 0;
  }
  .cancel {
    padding: 8px 10px;
    border: 0;
    border-radius: 8px;
    background: none;
    color: var(--primary-color);
    font: inherit;
    font-size: 0.875rem;
    font-weight: 500;
    cursor: pointer;
  }
  .row:hover {
    background: color-mix(in srgb, var(--primary-text-color) 4%, transparent);
  }
  .glyph {
    display: grid;
    place-items: center;
    flex: none;
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: color-mix(in srgb, var(--primary-color) 12%, transparent);
  }
  .glyph svg {
    width: 20px;
    height: 20px;
    fill: var(--primary-color);
  }
  .glyph.off {
    background: color-mix(in srgb, var(--secondary-text-color) 12%, transparent);
  }
  .glyph.off svg {
    fill: var(--secondary-text-color);
  }
  .body {
    display: grid;
    flex: 1;
    gap: 2px;
    min-width: 0;
  }
  .name {
    font-size: 0.9375rem;
    color: var(--primary-text-color);
  }
  .account {
    margin-left: 8px;
    color: var(--secondary-text-color);
  }
  .meta {
    overflow: hidden;
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .add .name {
    color: var(--primary-color);
    font-weight: 500;
  }
  .add .glyph {
    background: none;
  }
  .chevron {
    flex: none;
    width: 22px;
    height: 22px;
    fill: var(--secondary-text-color);
  }
</style>
