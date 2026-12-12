<script>
  import { untrack } from "svelte";
  import { fly } from "svelte/transition";
  import { cubicOut } from "svelte/easing";
  import { mdiArrowLeft, mdiMenu, mdiTransitConnectionVariant } from "@mdi/js";
  import Empty from "./Empty.svelte";
  import FamilyBoard from "./FamilyBoard.svelte";
  import PersonPage from "./PersonPage.svelte";
  import Sources from "./Sources.svelte";
  import { panel } from "./state.svelte.js";
  import { household } from "./readings.js";
  import { language, t as translate } from "./i18n.js";

  let overview = $state(null);
  let sources = $state([]);
  let failed = $state(false);
  let now = $state(Date.now());
  let root;

  const hass = $derived(panel.hass);
  const lang = $derived(language(hass));
  const t = $derived((key, vars) => translate(hass, key, vars));
  const people = $derived(hass && overview ? household(hass, overview.persons) : []);
  const isAdmin = $derived(Boolean(hass?.user?.is_admin));
  const onSources = $derived(panel.route?.path === "/sources");
  const pending = $derived(sources.some((s) => s.entities.some((e) => !e.person_id)));
  const onboarding = $derived(isAdmin && overview && !overview.latest.length && pending);
  const personKey = $derived(panel.route?.path?.match(/^\/person\/(.+)$/)?.[1] ?? null);
  const person = $derived(personKey ? people.find((p) => p.key === decodeURIComponent(personKey)) : null);
  const motion = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1;

  const conn = $derived(panel.hass?.connection);

  function load() {
    const ask = (type) => conn.sendMessagePromise({ type });
    return Promise.all([ask("local_health/overview"), ask("local_health/sources")])
      .then(([o, s]) => {
        overview = o;
        sources = s;
      })
      .catch(() => (failed = true));
  }

  // Depends on the connection only: hass itself changes on every state change.
  $effect(() => {
    if (!conn) return;
    untrack(load);
    const unsubscribe = conn.subscribeMessage(load, { type: "local_health/subscribe" });
    return () => unsubscribe.then((stop) => stop());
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
    {#if person || onSources}
      <button class="icon" onclick={() => navigate("")} aria-label={t("back")}>
        <svg viewBox="0 0 24 24"><path d={mdiArrowLeft} /></svg>
      </button>
    {:else if panel.narrow}
      <button class="icon" onclick={toggleMenu} aria-label={t("menu")}>
        <svg viewBox="0 0 24 24"><path d={mdiMenu} /></svg>
      </button>
    {/if}
    <span class="title">{onSources ? t("sources") : "Local Health"}</span>
    {#if isAdmin && !onSources}
      <button class="icon end" onclick={() => navigate("/sources")} aria-label={t("sources")} title={t("sources")}>
        <svg viewBox="0 0 24 24"><path d={mdiTransitConnectionVariant} /></svg>
      </button>
    {/if}
  </header>

  <main>
    {#if failed}
      <p class="error" role="alert">{t("error")}</p>
    {:else if overview}
      {#key `${person?.key}${onSources}`}
        <div in:fly={{ y: 8, duration: 260 * motion, easing: cubicOut }}>
          {#if onSources}
            <p class="intro">{isAdmin ? t("sourcesIntro") : t("adminOnly")}</p>
            {#if sources.length}
              <Sources {hass} {sources} {people} {t} onChanged={load} />
            {:else}
              <div class="sheet"><Empty title={t("noSources")} body={t("noSourcesBody")} /></div>
            {/if}
          {:else if person}
            <PersonPage {person} latest={overview.latest} {now} {t} {lang} />
          {:else}
            <FamilyBoard
              {people}
              latest={overview.latest}
              {now}
              {t}
              {lang}
              quiet={onboarding}
              onOpen={(p) => navigate(`/person/${encodeURIComponent(p.key)}`)}
            />
            {#if onboarding}
              <section class="onboarding">
                <h2>{t("foundTitle")}</h2>
                <p>{t("foundBody")}</p>
                <Sources {hass} {sources} {people} {t} onChanged={load} />
              </section>
            {/if}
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
  .end {
    margin: 0 -4px 0 auto;
  }
  .intro {
    max-width: 62ch;
    margin: 4px 4px 20px;
    font-size: 0.9375rem;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  .sheet {
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .onboarding {
    margin-top: 36px;
  }
  .onboarding h2 {
    margin: 0 4px 6px;
    font-size: 1.25rem;
    font-weight: 500;
    color: var(--primary-text-color);
    text-wrap: balance;
  }
  .onboarding p {
    max-width: 62ch;
    margin: 0 4px 18px;
    font-size: 0.9375rem;
    line-height: 1.5;
    color: var(--secondary-text-color);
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
