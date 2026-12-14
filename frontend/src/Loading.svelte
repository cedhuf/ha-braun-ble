<script>
  // Placeholder lines while a page waits for its data; screen readers hear the label.
  let { label, lines = 3 } = $props();
  const WIDTHS = [100, 82, 64, 90, 72];
</script>

<div class="loading" role="status" aria-live="polite">
  <span class="visually-hidden">{label}</span>
  {#each { length: lines } as _, i (i)}
    <span class="bar" style:width="{WIDTHS[i % WIDTHS.length]}%"></span>
  {/each}
</div>

<style>
  .loading {
    display: grid;
    gap: 10px;
    width: 100%;
  }
  .bar {
    display: block;
    height: 0.875rem;
    border-radius: 6px;
    background: linear-gradient(
        90deg,
        transparent 0%,
        color-mix(in srgb, var(--card-background-color) 60%, transparent) 50%,
        transparent 100%
      )
      no-repeat,
      color-mix(in srgb, var(--primary-text-color) 9%, transparent);
    background-size: 40% 100%, auto;
    animation: shimmer 1.4s ease-in-out infinite;
  }
  @keyframes shimmer {
    from {
      background-position: -60% 0, 0 0;
    }
    to {
      background-position: 160% 0, 0 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .bar {
      animation: none;
    }
  }
</style>
