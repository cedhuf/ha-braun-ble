<script>
  let { days = $bindable(), t } = $props();

  const RANGES = [
    { days: 7, key: "range7" },
    { days: 30, key: "range30" },
    { days: 365, key: "range365" },
    { days: null, key: "rangeAll" },
  ];
</script>

<div class="ranges" role="radiogroup" aria-label={t("period")}>
  {#each RANGES as range (range.key)}
    <button role="radio" aria-checked={days === range.days} class:active={days === range.days} onclick={() => (days = range.days)}>
      {t(range.key)}
    </button>
  {/each}
</div>

<style>
  .ranges {
    display: inline-flex;
    gap: 2px;
    margin: 0 0 16px;
    padding: 3px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-text-color) 6%, transparent);
  }
  button {
    min-height: 32px;
    padding: 0 14px;
    border: 0;
    border-radius: 999px;
    background: none;
    color: var(--secondary-text-color);
    font: inherit;
    font-size: 0.875rem;
    font-variant-numeric: tabular-nums;
    cursor: pointer;
  }
  button.active {
    background: var(--card-background-color);
    color: var(--primary-text-color);
    font-weight: 500;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.12);
  }
</style>
