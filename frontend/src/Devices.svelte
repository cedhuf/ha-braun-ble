<script>
  import { mdiBluetooth } from "@mdi/js";

  let { drivers, t } = $props();
</script>

<ul class="devices">
  {#each drivers as driver (driver.id)}
    <li>
      <span class="glyph" class:live={driver.nearby.length} aria-hidden="true">
        <svg viewBox="0 0 24 24"><path d={mdiBluetooth} /></svg>
      </span>
      <div class="body">
        <span class="name">{driver.name}</span>
        <span class="models">{driver.models.join(", ")}</span>
        <span class="state">
          {driver.nearby.length ? t("nearby", { names: driver.nearby.join(", ") }) : t("notSeen")}
        </span>
        {#if !driver.ready}
          <span class="note">{driver.legacy ? t("legacy") : t("soon")}</span>
        {/if}
      </div>
    </li>
  {/each}
</ul>

<style>
  .devices {
    display: grid;
    gap: 4px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    gap: 14px;
    padding: 12px 4px;
  }
  .glyph {
    display: grid;
    place-items: center;
    flex: none;
    width: 36px;
    height: 36px;
    border-radius: 50%;
    background: color-mix(in srgb, var(--secondary-text-color) 12%, transparent);
  }
  .glyph svg {
    width: 20px;
    height: 20px;
    fill: var(--secondary-text-color);
  }
  .glyph.live {
    background: color-mix(in srgb, var(--primary-color) 14%, transparent);
  }
  .glyph.live svg {
    fill: var(--primary-color);
  }
  .body {
    display: grid;
    gap: 2px;
    min-width: 0;
  }
  .name {
    font-size: 0.9375rem;
    color: var(--primary-text-color);
  }
  .models,
  .state {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  .note {
    margin-top: 6px;
    max-width: 52ch;
    font-size: 0.8125rem;
    line-height: 1.45;
    color: var(--secondary-text-color);
  }
</style>
