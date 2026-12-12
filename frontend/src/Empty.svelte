<script>
  import { mdiHeartPulse } from "@mdi/js";
  let { title, body } = $props();
</script>

<div class="empty">
  <svg viewBox="0 0 24 24" aria-hidden="true"><path d={mdiHeartPulse} /></svg>
  <p class="title">{title}</p>
  <p class="body">{body}</p>
</div>

<style>
  .empty {
    display: grid;
    justify-items: center;
    gap: 6px;
    padding: 40px 24px 44px;
    text-align: center;
  }
  svg {
    width: 32px;
    height: 32px;
    margin-bottom: 6px;
    fill: color-mix(in srgb, var(--primary-color) 70%, var(--secondary-text-color));
  }
  .title {
    margin: 0;
    font-size: 1.0625rem;
    font-weight: 500;
    color: var(--primary-text-color);
    text-wrap: balance;
  }
  .body {
    margin: 0;
    max-width: 44ch;
    font-size: 0.9375rem;
    line-height: 1.5;
    color: var(--secondary-text-color);
    text-wrap: pretty;
  }
</style>
