<script>
  import { untrack } from "svelte";
  import { fly } from "svelte/transition";
  import { cubicOut } from "svelte/easing";
  import { mdiArrowLeft, mdiMenu, mdiCogOutline } from "@mdi/js";
  import AddData from "./AddData.svelte";
  import DeviceDetail from "./DeviceDetail.svelte";
  import Onboarding from "./Onboarding.svelte";
  import FamilyBoard from "./FamilyBoard.svelte";
  import Cleanup from "./Cleanup.svelte";
  import Export from "./Export.svelte";
  import Import from "./Import.svelte";
  import MetricPage from "./MetricPage.svelte";
  import Pending from "./Pending.svelte";
  import PersonPage from "./PersonPage.svelte";
  import Settings from "./Settings.svelte";
  import Sources from "./Sources.svelte";
  import { panel } from "./state.svelte.js";
  import { household, ROWS, SOURCE_NAMES as NAMES } from "./readings.js";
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
  const path = $derived(panel.route?.path ?? "");
  const onSettings = $derived(path === "/settings" || path.startsWith("/settings/"));
  const detail = $derived(path.match(/^\/settings\/(source|device)\/(.+)$/) ?? path.match(/^\/settings\/(import|export|cleanup)$/));
  const openSource = $derived(
    detail?.[1] === "source" ? sources.find((s) => s.config_entry_id === decodeURIComponent(detail[2])) : null,
  );
  const openDevice = $derived(
    detail?.[1] === "device" ? devices.paired.find((d) => d.subentry_id === decodeURIComponent(detail[2])) : null,
  );
  const title = $derived(
    metricRow && person
      ? `${t(metricRow.key)}, ${person.name}`
      : openSource
      ? [NAMES[openSource.domain] ?? openSource.domain, openSource.title].filter((v, i, a) => a.indexOf(v) === i).join(", ")
      : openDevice
        ? openDevice.title
        : detail?.[1] === "import"
          ? t("importApple")
          : detail?.[1] === "export" || detail?.[1] === "cleanup"
            ? t(detail[1])
          : onSettings
            ? t("settings")
          : "Local Health",
  );
  const onboarding = $derived(isAdmin && overview && !overview.onboarded && !onSettings);
  const offers = $derived([
    ...sources
      .map((s) => ({ s, open: s.entities.filter((e) => !e.person_id).length }))
      .filter(({ open }) => open)
      .map(({ s, open }) => ({
        key: s.config_entry_id,
        name: [NAMES[s.domain] ?? s.domain, s.title].filter((v, i, a) => a.indexOf(v) === i).join(", "),
        what: t("available", { n: open }),
      })),
    ...devices.nearby.map((d) => ({ key: d.address, name: d.model, what: t("inRange") })),
  ]);
  const personMatch = $derived(panel.route?.path?.match(/^\/person\/([^/]+)(?:\/([^/]+))?$/));
  const personKey = $derived(personMatch?.[1] ?? null);
  const metricRow = $derived(personMatch?.[2] ? ROWS.find((r) => r.key === personMatch[2]) : null);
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
    {#if person || onSettings}
      <button
        class="icon"
        onclick={() => navigate(detail ? "/settings" : metricRow ? `/person/${personKey}` : "")}
        aria-label={t("back")}
      >
        <svg viewBox="0 0 24 24"><path d={mdiArrowLeft} /></svg>
      </button>
    {:else if panel.narrow}
      <button class="icon" onclick={toggleMenu} aria-label={t("menu")}>
        <svg viewBox="0 0 24 24"><path d={mdiMenu} /></svg>
      </button>
    {/if}
    <span class="title">{title}</span>
    {#if isAdmin && !onSettings && !onboarding}
      <button class="icon end" onclick={() => navigate("/settings")} aria-label={t("settings")} title={t("settings")}>
        <svg viewBox="0 0 24 24"><path d={mdiCogOutline} /></svg>
      </button>
    {/if}
  </header>

  <main>
    {#if failed}
      <p class="error" role="alert">{t("error")}</p>
    {:else if overview}
      {#key `${person?.key}${path}${onboarding}`}
        <div in:fly={{ y: 8, duration: 260 * motion, easing: cubicOut }}>
          {#if onSettings && !isAdmin}
            <p class="intro">{t("adminOnly")}</p>
          {:else if openSource}
            <div class="narrow"><Sources {hass} sources={[openSource]} {people} {t} titled={false} onChanged={() => load()} /></div>
          {:else if openDevice}
            <div class="narrow"><DeviceDetail
              {hass}
              device={openDevice}
              entryId={devices.entry_id}
              {now}
              {t}
              onChanged={() => load()}
              onRemoved={() => {
                navigate("/settings");
                load();
              }}
            /></div>
          {:else if detail?.[1] === "cleanup"}
            <div class="narrow"><Cleanup {hass} {people} {lang} {t} onChanged={() => load()} /></div>
          {:else if detail?.[1] === "export"}
            <div class="narrow"><Export {hass} {people} {t} /></div>
          {:else if detail?.[1] === "import"}
            <div class="narrow"><Import {hass} {people} {lang} {t} onChanged={() => load()} /></div>
          {:else if onSettings}
            <div class="narrow">
              <Settings {hass} {sources} {devices} imports={overview.imports} {now} {lang} {t} onOpen={navigate} onChanged={() => load()} />
            </div>
          {:else if onboarding}
            <Onboarding {hass} {sources} {devices} {people} {now} {t} onChanged={() => load()} onDone={() => load()} />
          {:else if person && metricRow}
            <div class="narrow"><MetricPage {hass} {person} row={metricRow} latest={overview.latest} {isAdmin} {t} {lang} /></div>
          {:else if person}
            <PersonPage
              {hass}
              {person}
              latest={overview.latest}
              {now}
              {t}
              {lang}
              onOpen={(key) => navigate(`/person/${encodeURIComponent(person.key)}/${key}`)}
            />
          {:else}
            {#if isAdmin}
              <Pending {hass} {devices} {t} onChanged={() => load()} />
            {/if}
            <FamilyBoard
              {people}
              latest={overview.latest}
              {now}
              {t}
              {lang}
              onOpen={(p) => navigate(`/person/${encodeURIComponent(p.key)}`)}
            />
            {#if isAdmin && offers.length}
              <AddData {offers} {t} onOpen={() => navigate("/settings")} />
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
  .narrow {
    max-width: 40rem;
    margin-inline: auto;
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
