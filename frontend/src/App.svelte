<script>
  import { fly } from "svelte/transition";
  import { cubicOut } from "svelte/easing";
  import { mdiArrowLeft, mdiMenu } from "@mdi/js";
  import FamilyBoard from "./FamilyBoard.svelte";
  import PersonPage from "./PersonPage.svelte";
  import { panel } from "./state.svelte.js";
  import { household } from "./readings.js";
  import { language, t as translate } from "./i18n.js";

  let overview = $state(null);
  let failed = $state(false);
  let now = $state(Date.now());
  let root;

  const hass = $derived(panel.hass);
  const lang = $derived(language(hass));
  const t = $derived((key, vars) => translate(hass, key, vars));
  const people = $derived(hass && overview ? household(hass, overview.persons) : []);
  const personKey = $derived(panel.route?.path?.match(/^\/person\/(.+)$/)?.[1] ?? null);
  const person = $derived(personKey ? people.find((p) => p.key === decodeURIComponent(personKey)) : null);
  const motion = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1;

  let requested = false;
  $effect(() => {
    if (!hass || requested) return;
    requested = true;
    hass.connection
      .sendMessagePromise({ type: "local_health/overview" })
      .then((result) => (overview = result))
      .catch(() => (failed = true));
  });

  $effect(() => {
    const timer = setInterval(() => (now = Date.now()), 30000);
    return () => clearInterval(timer);
  });

  function navigate(path) {
    history.pushState(null, "", `${panel.route?.prefix ?? "/local-health"}${path}`);
    window.dispatchEvent(new CustomEvent("location-changed"));
  }

  function toggleMenu() {
    root.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
  }
</script>

<div class="app" bind:this={root}>
  <header class="toolbar">
    {#if person}
      <button class="icon" onclick={() => navigate("")} aria-label={t("back")}>
        <svg viewBox="0 0 24 24"><path d={mdiArrowLeft} /></svg>
      </button>
    {:else if panel.narrow}
      <button class="icon" onclick={toggleMenu} aria-label={t("menu")}>
        <svg viewBox="0 0 24 24"><path d={mdiMenu} /></svg>
      </button>
    {/if}
    <span class="title">Local Health</span>
  </header>

  <main>
    {#if failed}
      <p class="error" role="alert">{t("error")}</p>
    {:else if overview}
      {#key person?.key}
        <div in:fly={{ y: 8, duration: 260 * motion, easing: cubicOut }}>
          {#if person}
            <PersonPage {person} latest={overview.latest} {now} {t} {lang} />
          {:else}
            <FamilyBoard {people} latest={overview.latest} {now} {t} {lang} onOpen={(p) => navigate(`/person/${encodeURIComponent(p.key)}`)} />
          {/if}
        </div>
      {/key}
    {/if}
  </main>
</div>

<style>
  :global(:host) {
    display: block;
    height: 100%;
    background: var(--primary-background-color);
    color: var(--primary-text-color);
    font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, Roboto, system-ui, sans-serif));
    -webkit-font-smoothing: antialiased;
  }
  :global(::selection) {
    background: color-mix(in srgb, var(--primary-color) 28%, transparent);
  }
  :global(:focus-visible) {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  :global(.visually-hidden) {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
  .app {
    min-height: 100%;
  }
  .toolbar {
    position: sticky;
    top: 0;
    z-index: 2;
    display: flex;
    align-items: center;
    gap: 4px;
    height: var(--header-height, 56px);
    padding: 0 12px 0 16px;
    background: var(--app-header-background-color, var(--primary-background-color));
    color: var(--app-header-text-color, var(--primary-text-color));
    border-bottom: var(--app-header-border-bottom, 1px solid var(--divider-color));
  }
  .icon {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    margin-left: -8px;
    border: 0;
    border-radius: 50%;
    background: none;
    color: inherit;
    cursor: pointer;
  }
  .icon:hover {
    background: color-mix(in srgb, currentColor 10%, transparent);
  }
  .icon svg {
    width: 24px;
    height: 24px;
    fill: currentColor;
  }
  .title {
    font-size: 1.25rem;
    font-weight: 400;
  }
  main {
    max-width: 72rem;
    margin: 0 auto;
    padding: 20px 16px 48px;
  }
  .error {
    margin: 24px 4px;
    max-width: 60ch;
    line-height: 1.5;
    color: var(--error-color, var(--primary-text-color));
  }
  @media (max-width: 600px) {
    main {
      padding: 12px 8px 32px;
    }
  }
</style>
