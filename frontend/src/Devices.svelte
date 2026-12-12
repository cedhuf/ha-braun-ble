<script>
  import { mdiBluetooth, mdiPlus } from "@mdi/js";
  import FlowDialog from "./FlowDialog.svelte";
  import { age } from "./readings.js";

  let { hass, devices, now, t, onChanged } = $props();

  const isAdmin = $derived(Boolean(hass?.user?.is_admin));
  // { subentryId?, address? } while the add or edit dialog is open
  let flow = $state(null);
  let busy = $state(null);

  const ws = (message) => hass.connection.sendMessagePromise(message);

  async function act(key, message) {
    busy = key;
    try {
      await ws(message);
      onChanged();
    } finally {
      busy = null;
    }
  }

  function remove(device) {
    if (!confirm(t("removeConfirm", { name: device.title }))) return;
    act(device.subentry_id, { type: "config_entries/subentries/delete", entry_id: devices.entry_id, subentry_id: device.subentry_id });
  }

  function status(device) {
    if (device.disabled) return t("disabledDevice");
    const parts = [device.last_synced ? t("lastSynced", { age: age(new Date(device.last_synced), now, t).text }) : t("neverSynced")];
    if (device.battery != null) parts.push(t("battery", { n: device.battery }));
    if (device.pending.length) parts.push(t("toAttributeCount", { n: device.pending.length }));
    return parts.join(", ");
  }
</script>

<div class="devices">
  {#if !devices.paired.length && !devices.nearby.length}
    <p class="none">{t("noDevices")}</p>
  {/if}

  {#each devices.paired as device (device.subentry_id)}
    <article class:off={device.disabled}>
      <div class="head">
        <span class="glyph" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiBluetooth} /></svg></span>
        <div class="body">
          <span class="name">{device.title}</span>
          <span class="meta">{device.people.map((p) => p.name).join(", ") || device.model}</span>
          <span class="meta">{status(device)}</span>
        </div>
      </div>

      {#if isAdmin}
        <div class="actions">
          <button class="flat" onclick={() => (flow = { subentryId: device.subentry_id })}>{t("edit")}</button>
          <button
            class="flat"
            disabled={busy === device.subentry_id}
            onclick={() => act(device.subentry_id, { type: "local_health/enable", subentry_id: device.subentry_id, enabled: device.disabled })}
          >
            {device.disabled ? t("enable") : t("disable")}
          </button>
          <button class="flat danger" disabled={busy === device.subentry_id} onclick={() => remove(device)}>{t("remove")}</button>
        </div>
      {/if}
    </article>
  {/each}

  {#each devices.nearby as found (found.address)}
    <article class="found">
      <div class="head">
        <span class="glyph live" aria-hidden="true"><svg viewBox="0 0 24 24"><path d={mdiBluetooth} /></svg></span>
        <div class="body">
          <span class="name">{found.model}</span>
          <span class="meta">{t("inRange")}, {found.name}</span>
        </div>
        {#if isAdmin}
          <button class="primary" onclick={() => (flow = { address: found.address })}>{t("add")}</button>
        {/if}
      </div>
    </article>
  {/each}

  {#if isAdmin}
    <div class="foot">
      <button class="flat add" onclick={() => (flow = {})}>
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiPlus} /></svg>{t("addDevice")}
      </button>
      <span class="supported">{t("supported", { models: devices.supported.join(", ") })}</span>
    </div>
  {/if}
</div>

{#if flow}
  <FlowDialog
    {hass}
    {t}
    entryId={devices.entry_id}
    subentryId={flow.subentryId}
    address={flow.address}
    onClose={(changed) => {
      flow = null;
      if (changed) onChanged();
    }}
  />
{/if}

<style>
  .devices {
    display: grid;
  }
  .none {
    margin: 8px 4px;
    font-size: 0.875rem;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  article {
    padding: 12px 4px;
  }
  article + article {
    border-top: 1px solid var(--divider-color);
  }
  .off .name,
  .off .glyph {
    opacity: 0.55;
  }
  .head {
    display: flex;
    align-items: center;
    gap: 14px;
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
  .meta,
  .supported {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: 2px;
    margin: 6px 0 0 40px;
  }
  .foot {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px 16px;
    padding: 10px 0 4px;
    border-top: 1px solid var(--divider-color);
  }
  button {
    font: inherit;
    cursor: pointer;
  }
  button:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .flat {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 6px 10px;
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
  .flat svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
  .danger {
    color: var(--error-color, #db4437);
  }
  .danger:hover {
    background: color-mix(in srgb, var(--error-color, #db4437) 10%, transparent);
  }
  .primary {
    min-height: 36px;
    padding: 0 18px;
    border: 0;
    border-radius: 999px;
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
    font-size: 0.875rem;
    font-weight: 500;
  }
</style>
