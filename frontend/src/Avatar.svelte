<script>
  let { person, size = 40 } = $props();
  const initials = $derived(
    person.name
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0])
      .join("")
      .toUpperCase(),
  );
</script>

<span class="avatar" style:--size="{size}px" aria-hidden="true">
  {#if person.picture}
    <img src={person.picture} alt="" />
  {:else}
    {initials}
  {/if}
</span>

<style>
  .avatar {
    display: inline-grid;
    place-items: center;
    flex: none;
    width: var(--size);
    height: var(--size);
    border-radius: 50%;
    overflow: hidden;
    background: color-mix(in srgb, var(--primary-color) 14%, var(--card-background-color));
    color: var(--primary-color);
    font-size: calc(var(--size) * 0.38);
    font-weight: 600;
    letter-spacing: 0.02em;
  }
  img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
</style>
