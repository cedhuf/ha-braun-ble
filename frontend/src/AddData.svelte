<script>
  import { mdiChevronRight } from "@mdi/js";

  let { offers, t, onOpen } = $props();
</script>

<section class="add">
  <h2>{t("addTitle")}</h2>
  <ul>
    {#each offers as offer (offer.key)}
      <li><span class="name">{offer.name}</span><span class="what">{offer.what}</span></li>
    {/each}
  </ul>
  <button onclick={onOpen}>
    {t("manage")}
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiChevronRight} /></svg>
  </button>
</section>

<style>
  .add {
    max-width: 640px;
    margin-top: 24px;
    padding: 16px 20px 12px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  h2 {
    margin: 0 0 8px;
    font-size: 1.0625rem;
    font-weight: 500;
    color: var(--primary-text-color);
  }
  ul {
    display: grid;
    gap: 6px;
    margin: 0 0 8px;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 10px;
    font-size: 0.875rem;
  }
  .name {
    color: var(--primary-text-color);
  }
  .what {
    color: var(--secondary-text-color);
  }
  button {
    display: inline-flex;
    align-items: center;
    gap: 2px;
    margin-left: -10px;
    padding: 6px 6px 6px 10px;
    border: 0;
    border-radius: 8px;
    background: none;
    color: var(--primary-color);
    font: inherit;
    font-size: 0.875rem;
    font-weight: 500;
    cursor: pointer;
  }
  button:hover {
    background: color-mix(in srgb, var(--primary-color) 10%, transparent);
  }
  svg {
    width: 18px;
    height: 18px;
    fill: currentColor;
  }
</style>
