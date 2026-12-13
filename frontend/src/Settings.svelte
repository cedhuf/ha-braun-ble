<script>
  import {
    mdiBluetooth,
    mdiChevronRight,
    mdiDatabaseExportOutline,
    mdiFileImportOutline,
    mdiPlus,
    mdiSortVariant,
    mdiTransitConnectionVariant,
  } from "@mdi/js";
  import FlowDialog from "./FlowDialog.svelte";
  import { age, SOURCE_NAMES as NAMES } from "./readings.js";

  let { hass, sources, devices, imports, now, lang, t, onOpen, onChanged } = $props();

  const appleStatus = $derived.by(() => {
    const last = imports?.apple_health;
    if (!last) return t("neverImported");
    const n = Object.values(last.counts).reduce((a, b) => a + b, 0);
    const date = new Date(last.at).toLocaleDateString(lang, { day: "numeric", month: "short", year: "numeric" });
    return t("importedOn", { date, n: new Intl.NumberFormat(lang).format(n) });
  });

  // { address? } while the add dialog is open
  let flow = $state(null);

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
    <button class="primary" onclick={() => (flow = { address: found.address })}>{t("add")}</button>
  </div>
{/each}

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
  <li>
    <button class="row" onclick={() => onOpen("/settings/import")}>
      <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiFileImportOutline} /></svg></span>
      <span class="body">
        <span class="name">{t("importApple")}</span>
        <span class="meta">{appleStatus}</span>
      </span>
      <svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
    </button>
  </li>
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
        <span class="name">{t("export")}</span>
        <span class="meta">{t("exportMeta")}</span>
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
  .primary {
    flex: none;
    min-height: 36px;
    padding: 0 18px;
    border: 0;
    border-radius: 999px;
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font: inherit;
    font-size: 0.875rem;
    font-weight: 500;
    cursor: pointer;
  }
</style>
