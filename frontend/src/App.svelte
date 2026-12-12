<script>
  import { untrack } from "svelte";
  import { fly } from "svelte/transition";
  import { cubicOut } from "svelte/easing";
  import { mdiArrowLeft, mdiMenu, mdiTransitConnectionVariant } from "@mdi/js";
  import AddData from "./AddData.svelte";
  import Devices from "./Devices.svelte";
  import Empty from "./Empty.svelte";
  import Onboarding from "./Onboarding.svelte";
  import FamilyBoard from "./FamilyBoard.svelte";
  import PersonPage from "./PersonPage.svelte";
  import Sources from "./Sources.svelte";
  import { panel } from "./state.svelte.js";
  import { household, SOURCE_NAMES as NAMES } from "./readings.js";
  import { language, t as translate } from "./i18n.js";

  let overview = $state(null);
  let sources = $state([]);
  let devices = $state({ entry_id: null, paired: [], nearby: [], supported: [] });
  let failed = $state(false);
  let now = $state(Date.now());
  let root;

  const hass = $derived(panel.hass);
  const lang = $derived(language(hass));
  const t = $derived((key, vars) => translate(hass, key, vars));
  const people = $derived(hass && overview ? household(hass, overview.persons) : []);
  const isAdmin = $derived(Boolean(hass?.user?.is_admin));
  const onSources = $derived(panel.route?.path === "/sources");
  const onboarding = $derived(isAdmin && overview && !overview.onboarded && !onSources);
  const offers = $derived([
    ...sources
      .map((s) => ({ s, open: s.entities.filter((e) => !e.person_id).length }))
      .filter(({ open }) => open)
      .map(({ s, open }) => ({
        key: s.config_entry_id,
        name: [NAMES[s.domain] ?? s.domain, s.title].filter((v, i, a) => a.indexOf(v) === i).join(", "),
        what: t("available", { n: open }),
      })),
    ...devices.paired
      .filter((d) => d.pending.length)
      .map((d) => ({ key: d.subentry_id, name: d.title, what: t("toAttributeCount", { n: d.pending.length }) })),
    ...devices.nearby.map((d) => ({ key: d.address, name: d.model, what: t("inRange") })),
  ]);
  const personKey = $derived(panel.route?.path?.match(/^\/person\/(.+)$/)?.[1] ?? null);
  const person = $derived(personKey ? people.find((p) => p.key === decodeURIComponent(personKey)) : null);
  const motion = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1;

  const conn = $derived(panel.hass?.connection);

  // A device added or removed reloads the integration; the first answers can come during the reload.
  function load(attempt = 0) {
    const ask = (type) => conn.sendMessagePromise({ type });
    return Promise.all([ask("local_health/overview"), ask("local_health/sources"), ask("local_health/devices")])
      .then(([o, s, d]) => {
        overview = o;
        sources = s;
        devices = d;
        failed = false;
      })
      .catch(() => (attempt < 5 ? setTimeout(() => load(attempt + 1), 1000) : (failed = true)));
  }

  // Depends on the connection only: hass itself changes on every state change.
  $effect(() => {
    if (!conn) return;
    untrack(() => load());
    const unsubscribe = conn.subscribeMessage(() => load(), { type: "local_health/subscribe" });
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
    {#if isAdmin && !onSources && !onboarding}
      <button class="icon end" onclick={() => navigate("/sources")} aria-label={t("sources")} title={t("sources")}>
        <svg viewBox="0 0 24 24"><path d={mdiTransitConnectionVariant} /></svg>
      </button>
    {/if}
  </header>

  <main>
    {#if failed}
      <p class="error" role="alert">{t("error")}</p>
    {:else if overview}
      {#key `${person?.key}${onSources}${onboarding}`}
        <div in:fly={{ y: 8, duration: 260 * motion, easing: cubicOut }}>
          {#if onSources}
            <p class="intro">{isAdmin ? t("sourcesIntro") : t("adminOnly")}</p>
            {#if sources.length}
              <Sources {hass} {sources} {people} {t} onChanged={() => load()} />
            {:else}
              <div class="sheet"><Empty title={t("noSources")} body={t("noSourcesBody")} /></div>
            {/if}
            <h2 class="section">{t("devicesTitle")}</h2>
            <div class="sheet pad"><Devices {hass} {devices} {now} {t} onChanged={() => load()} /></div>
          {:else if onboarding}
            <Onboarding {hass} {sources} {devices} {people} {now} {t} onChanged={() => load()} onDone={() => load()} />
          {:else if person}
            <PersonPage {person} latest={overview.latest} {now} {t} {lang} />
          {:else}
            <FamilyBoard
              {people}
              latest={overview.latest}
              {now}
              {t}
              {lang}
              onOpen={(p) => navigate(`/person/${encodeURIComponent(p.key)}`)}
            />
            {#if isAdmin && offers.length}
              <AddData {offers} {t} onOpen={() => navigate("/sources")} />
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
    box-sizing: border-box;
    height: calc(var(--header-height, 56px) + var(--safe-area-inset-top, 0px));
    padding: var(--safe-area-inset-top, 0px) 12px 0 12px;
    background: var(--app-header-background-color, var(--primary-background-color));
    color: var(--app-header-text-color, var(--primary-text-color));
    border-bottom: var(--app-header-border-bottom, none);
  }
  .icon {
    display: grid;
    place-items: center;
    width: 48px;
    height: 48px;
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
    padding-inline-start: 12px;
    font-size: var(--ha-font-size-xl, 1.25rem);
    font-weight: 400;
  }
  .end {
    margin-left: auto;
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
  .section {
    margin: 28px 4px 10px;
    font-size: 1.0625rem;
    font-weight: 500;
    color: var(--primary-text-color);
  }
  .pad {
    padding: 4px 16px;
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
