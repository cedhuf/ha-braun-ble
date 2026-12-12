<script>
  import FlowDialog from "./FlowDialog.svelte";
  import { age } from "./readings.js";

  let { hass, device, entryId, now, t, onChanged, onRemoved } = $props();

  let editing = $state(false);
  let busy = $state(false);

  const ws = (message) => hass.connection.sendMessagePromise(message);

  async function setEnabled(enabled) {
    busy = true;
    try {
      await ws({ type: "local_health/enable", subentry_id: device.subentry_id, enabled });
      onChanged();
    } finally {
      busy = false;
    }
  }

  async function remove() {
    if (!confirm(t("removeConfirm", { name: device.title }))) return;
    busy = true;
    try {
      await ws({ type: "config_entries/subentries/delete", entry_id: entryId, subentry_id: device.subentry_id });
      onRemoved();
    } finally {
      busy = false;
    }
  }

  const synced = $derived(
    device.last_synced ? t("lastSynced", { age: age(new Date(device.last_synced), now, t).text }) : t("neverSynced"),
  );
</script>

<div class="detail">
  <section class="card">
    <dl>
      <dt>{t("model")}</dt>
      <dd>{device.model}</dd>
      <dt>{t("address")}</dt>
      <dd class="mono">{device.address}</dd>
      {#if !device.disabled}
        <dt>{t("sync")}</dt>
        <dd>{synced}</dd>
        {#if device.battery != null}
          <dt>{t("batteryLabel")}</dt>
          <dd>{device.battery} %</dd>
        {/if}
      {/if}
    </dl>
    <label class="switch">
      <span>{t("enabled")}</span>
      <input type="checkbox" role="switch" checked={!device.disabled} disabled={busy} onchange={(e) => setEnabled(e.currentTarget.checked)} />
    </label>
  </section>

  <h2>{t("people")}</h2>
  <section class="card">
    <p class="people">{device.people.map((p) => p.name).join(", ") || t("nobody")}</p>
    <button class="flat" onclick={() => (editing = true)}>{t("edit")}</button>
  </section>

  <button class="danger" disabled={busy} onclick={remove}>{t("removeDevice")}</button>
</div>

{#if editing}
  <FlowDialog
    {hass}
    {t}
    {entryId}
    subentryId={device.subentry_id}
    onClose={(changed) => {
      editing = false;
      if (changed) onChanged();
    }}
  />
{/if}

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
  .card {
    padding: 8px 16px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  dl {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: 10px 24px;
    margin: 8px 0 12px;
    font-size: 0.9375rem;
  }
  dt {
    color: var(--secondary-text-color);
  }
  dd {
    margin: 0;
    color: var(--primary-text-color);
    font-variant-numeric: tabular-nums;
  }
  .mono {
    font-family: var(--ha-font-family-code, ui-monospace, monospace);
    font-size: 0.875rem;
  }
  .switch {
    display: flex;
    align-items: center;
    justify-content: space-between;
    min-height: 52px;
    border-top: 1px solid var(--divider-color);
    font-size: 0.9375rem;
    color: var(--primary-text-color);
    cursor: pointer;
  }
  .switch input {
    appearance: none;
    position: relative;
    width: 40px;
    height: 22px;
    margin: 0;
    border-radius: 999px;
    background: color-mix(in srgb, var(--secondary-text-color) 40%, transparent);
    cursor: pointer;
    transition: background 160ms cubic-bezier(0.16, 1, 0.3, 1);
  }
  .switch input::after {
    content: "";
    position: absolute;
    top: 3px;
    left: 3px;
    width: 16px;
    height: 16px;
    border-radius: 50%;
    background: #fff;
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.25);
    transition: transform 160ms cubic-bezier(0.16, 1, 0.3, 1);
  }
  .switch input:checked {
    background: var(--primary-color);
  }
  .switch input:checked::after {
    transform: translateX(18px);
  }
  .switch input:disabled {
    opacity: 0.5;
  }
  .people {
    margin: 8px 0 4px;
    font-size: 0.9375rem;
    color: var(--primary-text-color);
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
    margin: 0 0 4px -10px;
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
  .danger {
    justify-self: start;
    margin-top: 32px;
    padding: 10px 16px;
    border: 1px solid color-mix(in srgb, var(--error-color, #db4437) 45%, transparent);
    border-radius: 999px;
    background: none;
    color: var(--error-color, #db4437);
    font-size: 0.875rem;
    font-weight: 500;
  }
  .danger:hover {
    background: color-mix(in srgb, var(--error-color, #db4437) 8%, transparent);
  }
</style>
