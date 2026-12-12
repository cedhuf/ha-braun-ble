<script>
  let { hass, devices, t, onChanged } = $props();

  let busy = $state(null);
  const items = $derived(devices.paired.flatMap((device) => device.pending.map((record) => ({ device, record }))));

  async function assign(device, record, personId) {
    busy = record.id;
    try {
      await hass.connection.sendMessagePromise({
        type: "local_health/assign",
        subentry_id: device.subentry_id,
        record_id: record.id,
        person_id: personId,
      });
      onChanged();
    } finally {
      busy = null;
    }
  }
</script>

{#if items.length}
  <section class="pending" aria-labelledby="pending-title">
    <h2 id="pending-title">{t("toAttributeCount", { n: items.length })}</h2>
    <ul>
      {#each items as { device, record } (record.id)}
        <li>
          <span class="value">{record.text}</span>
          <span class="from">{device.title}</span>
          <div class="who">
            {#each device.people as person (person.id)}
              <button class="chip" disabled={busy === record.id} onclick={() => assign(device, record, person.id)}>{person.name}</button>
            {/each}
            <button class="chip quiet" disabled={busy === record.id} onclick={() => assign(device, record, null)}>{t("ignore")}</button>
          </div>
        </li>
      {/each}
    </ul>
  </section>
{/if}

<style>
  .pending {
    max-width: 640px;
    margin-bottom: 24px;
    padding: 16px 20px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  h2 {
    margin: 0 0 12px;
    font-size: 1.0625rem;
    font-weight: 500;
    color: var(--primary-text-color);
  }
  ul {
    display: grid;
    gap: 16px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: grid;
    gap: 2px;
  }
  .value {
    font-size: 0.9375rem;
    font-variant-numeric: tabular-nums;
    color: var(--primary-text-color);
  }
  .from {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  .who {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 6px;
  }
  .chip {
    min-height: 32px;
    padding: 0 14px;
    border: 1px solid var(--divider-color);
    border-radius: 999px;
    background: none;
    color: var(--primary-text-color);
    font: inherit;
    font-size: 0.875rem;
    cursor: pointer;
  }
  .chip:hover {
    border-color: var(--primary-color);
    color: var(--primary-color);
  }
  .chip.quiet {
    color: var(--secondary-text-color);
  }
  .chip:disabled {
    opacity: 0.5;
    cursor: default;
  }
</style>
