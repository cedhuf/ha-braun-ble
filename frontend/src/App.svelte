<script>
  import { tick, untrack } from "svelte";
  import { fly } from "svelte/transition";
  import { cubicOut } from "svelte/easing";
  import { mdiArrowLeft, mdiMenu, mdiCogOutline } from "@mdi/js";
  import Board from "./Board.svelte";
  import DeviceDetail from "./DeviceDetail.svelte";
  import Onboarding from "./Onboarding.svelte";
  import Data from "./Data.svelte";
  import Import from "./Import.svelte";
  import MetricPage from "./MetricPage.svelte";
  import PersonPage from "./PersonPage.svelte";
  import PersonSettings from "./PersonSettings.svelte";
  import Settings from "./Settings.svelte";
  import Priority from "./Priority.svelte";
  import Sources from "./Sources.svelte";
  import { panel } from "./state.svelte.js";
  import { household, IMPORTS, ROWS, SOURCE_NAMES as NAMES } from "./readings.js";
  import { language, t as translate } from "./i18n.js";

  let overview = $state(null);
  let sources = $state([]);
  let devices = $state({ entry_id: null, paired: [], nearby: [], supported: [] });
  let ready = $state({ sources: false, devices: false });
  let failed = $state(false);
  let now = $state(Date.now());
  let root;
  let scroller;

  const hass = $derived(panel.hass);
  const lang = $derived(language(hass));
  const t = $derived((key, vars) => translate(hass, key, vars));
  const people = $derived(hass && overview ? household(hass, overview.persons) : []);
  const isAdmin = $derived(Boolean(hass?.user?.is_admin));
  const path = $derived(panel.route?.path ?? "");
  $effect(() => {
    path;
    if (scroller) scroller.scrollTop = 0;
  });
  const onSettings = $derived(path === "/settings" || path.startsWith("/settings/"));
  const detail = $derived(
    path.match(/^\/settings\/(source|device|import|person)\/(.+)$/) ?? path.match(/^\/settings\/(export|priority)$/),
  );
  const openSource = $derived(
    detail?.[1] === "source" ? sources.find((s) => s.config_entry_id === decodeURIComponent(detail[2])) : null,
  );
  const openDevice = $derived(
    detail?.[1] === "device" ? devices.paired.find((d) => d.subentry_id === decodeURIComponent(detail[2])) : null,
  );
  const openPerson = $derived(
    detail?.[1] === "person" ? people.find((p) => p.key === decodeURIComponent(detail[2])) : null,
  );
  const title = $derived(
    metricRow && person
      ? `${t(metricRow.key)}, ${person.name}`
      : allData && person
      ? `${t("allData")}, ${person.name}`
      : openSource
      ? [NAMES[openSource.domain] ?? openSource.domain, openSource.title].filter((v, i, a) => a.indexOf(v) === i).join(", ")
      : openDevice
        ? openDevice.title
        : openPerson
        ? openPerson.name
        : detail?.[1] === "import"
          ? t(IMPORTS[detail[2]] ?? detail[2])
          : detail?.[1] === "export"
            ? t("data")
            : detail?.[1] === "priority"
            ? t(detail[1])
          : onSettings
            ? t("settings")
          : "Local Health",
  );
  const onboarding = $derived(isAdmin && overview && !overview.onboarded && !onSettings);
  const personMatch = $derived(panel.route?.path?.match(/^\/person\/([^/]+)(?:\/([^/]+))?$/));
  const personKey = $derived(personMatch?.[1] ?? null);
  const metricRow = $derived(personMatch?.[2] ? ROWS.find((r) => r.key === personMatch[2]) : null);
  const allData = $derived(personMatch?.[2] === "all");
  const person = $derived(personKey ? people.find((p) => p.key === decodeURIComponent(personKey)) : null);
  const motion = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1;

  const conn = $derived(panel.hass?.connection);

  // Each answer shows as it comes, unless a newer load has started since. A device added or
  // removed reloads the integration; the first answers can come during the reload.
  let generation = 0;
  function load(attempt = 0) {
    const mine = ++generation;
    const ask = (type, apply) =>
      conn.sendMessagePromise({ type }).then((answer) => mine === generation && apply(answer));
    return Promise.all([
      ask("local_health/overview", (o) => {
        Object.assign(NAMES, o.names);
        overview = o;
      }),
      ask("local_health/sources", (s) => {
        sources = s;
        ready.sources = true;
      }),
      ask("local_health/devices", (d) => {
        devices = d;
        ready.devices = true;
      }),
    ])
      .then(() => (failed = false))
      .catch(() => {
        if (mine !== generation) return;
        if (attempt < 5) setTimeout(() => load(attempt + 1), 1000);
        else failed = true;
      });
  }

  // Depends on the connection only: hass itself changes on every state change.
  // Updates come in bursts (a scale's stored weighings, a poll of several sensors): reload once, after the last.
  $effect(() => {
    if (!conn) return;
    untrack(() => load());
    let timer;
    const unsubscribe = conn.subscribeMessage(
      () => {
        clearTimeout(timer);
        timer = setTimeout(() => load(), 1000);
      },
      { type: "local_health/subscribe" },
    );
    return () => {
      clearTimeout(timer);
      unsubscribe.then((stop) => stop());
    };
  });

  $effect(() => {
    const timer = setInterval(() => (now = Date.now()), 30000);
    return () => clearInterval(timer);
  });

  // The browser fades the old page into the new one where it can (View Transitions).
  const fades = Boolean(document.startViewTransition) && motion;

  function navigate(path) {
    const go = () => {
      history.pushState(null, "", `${panel.route?.prefix ?? "/local-health"}${path}`);
      window.dispatchEvent(new CustomEvent("location-changed"));
      // HA hands the route over a moment later: the fade waits for the page it ends on.
      return new Promise((resolve) => {
        const until = performance.now() + 300;
        const check = () =>
          panel.route?.path === path || performance.now() > until ? tick().then(resolve) : setTimeout(check, 10);
        check();
      });
    };
    if (fades) document.startViewTransition(go);
    else go();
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
        onclick={() => navigate(detail ? "/settings" : metricRow || allData ? `/person/${personKey}` : "")}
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

  <div class="scroller" bind:this={scroller}>
  <main>
    {#if failed}
      <p class="error" role="alert">{t("error")}</p>
    {:else if overview && (detail?.[1] !== "source" || ready.sources) && (detail?.[1] !== "device" || ready.devices)}
      {#key `${person?.key}${path}${onboarding}`}
        <div in:fly={{ y: 8, duration: fades ? 0 : 260 * motion, easing: cubicOut }}>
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
          {:else if openPerson}
            <div class="narrow">{#key openPerson.key}<PersonSettings
              person={openPerson}
              {people}
              {devices}
              {sources}
              {t}
              onOpen={navigate}
              onChanged={() => load()}
              onRemoved={() => {
                navigate("/settings");
                load();
              }}
            />{/key}</div>
          {:else if detail?.[1] === "priority"}
            <div class="narrow"><Priority {people} {t} {lang} /></div>
          {:else if detail?.[1] === "export"}
            <div class="narrow"><Data {hass} {people} {t} {lang} onChanged={() => load()} /></div>
          {:else if detail?.[1] === "import"}
            <div class="narrow">{#key detail[2]}<Import {hass} {people} format={detail[2]} {lang} {t} onChanged={() => load()} />{/key}</div>
          {:else if onSettings}
            <div class="narrow">
              <Settings {hass} {people} {sources} {devices} imports={overview.imports} {now} {lang} {t} onOpen={navigate} onChanged={() => load()} />
            </div>
          {:else if onboarding}
            <Onboarding {hass} {sources} {devices} {people} {now} {t} onChanged={() => load()} onDone={() => load()} />
          {:else if person && metricRow}
            <div class="narrow"><MetricPage {person} row={metricRow} latest={overview.latest} {isAdmin} {t} {lang} /></div>
          {:else if person}
            {#key person.key}
            <PersonPage
              {person}
              latest={overview.latest}
              {sources}
              {now}
              {t}
              {lang}
              all={allData}
              onOpen={(key) => navigate(`/person/${encodeURIComponent(person.key)}/${key}`)}
            />
            {/key}
          {:else}
            <Board {people} {overview} {devices} {sources} {isAdmin} {now} {t} {lang} {navigate} onChanged={() => load()} />
          {/if}
        </div>
      {/key}
    {/if}
  </main>
  </div>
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
  :global(:host) {
    --lh-radius: 20px;
    --lh-shadow: 0 1px 2px rgba(16, 24, 40, 0.06);
    --lh-red: #e03131;
    --lh-pink: #d6336c;
    --lh-orange: #e8590c;
    --lh-amber: #e67700;
    --lh-green: #2f9e44;
    --lh-teal: #0c8599;
    --lh-cyan: #1098ad;
    --lh-blue: #1c7ed6;
    --lh-violet: #6741d9;
    --lh-awake: #ffa94d;
    --lh-rem: #74c0fc;
    --lh-core: #4c6ef5;
    --lh-asleep: #4c6ef5;
    --lh-deep: #b197fc;
    --lh-error: var(--error-color, #db4437);
    --lh-on-primary: var(--text-primary-color, #fff);
    /* The night card stays dark in every theme. */
    --lh-night: #1f1640;
    --lh-night-text: #fff;
    --lh-night-muted: #b5abd8;
    --lh-night-accent: #d0bfff;
    --lh-hero: linear-gradient(
      135deg,
      color-mix(in srgb, var(--lh-blue) 16%, var(--card-background-color)) 0%,
      color-mix(in srgb, var(--lh-violet) 12%, var(--card-background-color)) 55%,
      color-mix(in srgb, var(--lh-deep) 14%, var(--card-background-color)) 100%
    );
    --lh-veil: color-mix(in srgb, var(--card-background-color) 70%, transparent);
  }
  /* Shared controls of the settings pages: one place to change a button or a card. */
  :global(.lh-card) {
    padding: 16px 20px 20px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  :global(.lh-button),
  :global(.lh-danger) {
    min-height: 36px;
    padding: 0 18px;
    font: inherit;
    font-size: 0.875rem;
    font-weight: 500;
    border-radius: 999px;
    cursor: pointer;
  }
  :global(.lh-button) {
    display: inline-flex;
    align-items: center;
    color: var(--lh-on-primary);
    background: var(--primary-color);
    border: 0;
  }
  :global(.lh-danger) {
    color: var(--lh-error);
    background: none;
    border: 1px solid color-mix(in srgb, var(--lh-error) 45%, transparent);
  }
  :global(.lh-danger:hover:not(:disabled)) {
    background: color-mix(in srgb, var(--lh-error) 8%, transparent);
  }
  :global(.lh-button:disabled),
  :global(.lh-danger:disabled) {
    opacity: 0.4;
    cursor: default;
  }
  :global(.lh-select) {
    min-height: 36px;
    padding: 0 10px;
    font: inherit;
    color: var(--primary-text-color);
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: 8px;
  }
  :global(.lh-error) {
    color: var(--lh-error);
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
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  .scroller {
    flex: 1;
    min-height: 0;
    overflow: auto;
    overscroll-behavior: contain;
  }
  .toolbar {
    flex: none;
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
    --lh-gutter: 16px;
    max-width: 72rem;
    margin: 0 auto;
    padding: 20px var(--lh-gutter) 48px;
  }
  .error {
    margin: 24px 4px;
    max-width: 60ch;
    line-height: 1.5;
    color: var(--error-color, var(--primary-text-color));
  }
  @media (max-width: 600px) {
    main {
      --lh-gutter: 8px;
      padding: 12px var(--lh-gutter) 32px;
    }
  }
</style>
