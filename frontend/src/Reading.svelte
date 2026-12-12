<script>
  import { age } from "./readings.js";
  let { reading, now, t, large = false } = $props();
  const when = $derived(age(reading.at, now, t));
</script>

<span class="reading {when.freshness}" class:large>
  <span class="value">{reading.value}<span class="unit">{reading.unit}</span></span>
  <time datetime={reading.at.toISOString()} title={reading.at.toLocaleString()}>{when.text}</time>
</span>

<style>
  .reading {
    display: inline-grid;
    gap: 2px;
  }
  .value {
    font-size: 1.25rem;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    color: var(--primary-text-color);
    white-space: nowrap;
  }
  .large .value {
    font-size: 1.75rem;
  }
  .unit {
    margin-left: 3px;
    font-size: 0.75em;
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  time {
    font-size: 0.8125rem;
    color: var(--secondary-text-color);
  }
  /* Age as ink: an old reading recedes, the freshest reads first. */
  .recent .value {
    font-weight: 400;
  }
  .stale .value {
    font-weight: 400;
    color: var(--secondary-text-color);
  }
  .fresh time {
    color: var(--primary-color);
    font-weight: 500;
  }
</style>
