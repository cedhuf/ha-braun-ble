<script>
  import Devices from "./Devices.svelte";
  import Sources from "./Sources.svelte";

  let { hass, sources, devices, people, now, t, onChanged, onDone } = $props();

  const kept = $derived(sources.some((s) => s.entities.some((e) => e.person_id)));
  let closing = $state(false);

  async function done() {
    closing = true;
    await hass.connection.sendMessagePromise({ type: "local_health/onboarded" });
    onDone();
  }
</script>

<section class="card" aria-labelledby="welcome">
  <div class="head">
    <h1 id="welcome">{t("welcomeTitle")}</h1>
    <p>{t("welcomeBody")}</p>
  </div>

  <h2>{t("integrationsTitle")}</h2>
  {#if sources.length}
    <Sources {hass} {sources} {people} {t} {onChanged} flat />
  {:else}
    <p class="none">{t("noSourcesBody")}</p>
  {/if}

  <h2>{t("devicesTitle")}</h2>
  <Devices {hass} {devices} {now} {t} {onChanged} />

  <footer>
    <button class:primary={kept} class:text={!kept} disabled={closing} onclick={done}>
      {kept ? t("finish") : t("later")}
    </button>
  </footer>
</section>

<style>
  .card {
    max-width: 640px;
    margin: 8px auto 32px;
    padding: 28px 24px 20px;
    background: var(--ha-dialog-surface-background, var(--card-background-color));
    border-radius: var(--ha-dialog-border-radius, 28px);
    box-shadow: var(--ha-card-box-shadow, 0 1px 2px rgb(0 0 0 / 0.08), 0 8px 32px rgb(0 0 0 / 0.08));
  }
  .head {
    padding: 0 4px 8px;
  }
  h1 {
    margin: 0 0 8px;
    font-size: 1.5rem;
    font-weight: 400;
    color: var(--primary-text-color);
    text-wrap: balance;
  }
  .head p,
  .none {
    margin: 0;
    font-size: 0.9375rem;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  .none {
    padding: 0 4px;
  }
  h2 {
    margin: 24px 4px 4px;
    font-size: 0.8125rem;
    font-weight: 500;
    letter-spacing: 0.02em;
    color: var(--secondary-text-color);
  }
  footer {
    display: flex;
    justify-content: flex-end;
    margin-top: 16px;
    padding-top: 16px;
    border-top: 1px solid var(--divider-color);
  }
  button {
    min-height: 40px;
    padding: 0 20px;
    border: 0;
    border-radius: 999px;
    font: inherit;
    font-weight: 500;
    cursor: pointer;
  }
  .primary {
    background: var(--primary-color);
    color: var(--text-primary-color, #fff);
  }
  .text {
    background: none;
    color: var(--primary-color);
  }
  .text:hover {
    background: color-mix(in srgb, var(--primary-color) 10%, transparent);
  }
  @media (max-width: 600px) {
    .card {
      margin: 0 0 24px;
      padding: 22px 16px 16px;
      border-radius: var(--ha-card-border-radius, 16px);
    }
  }
</style>
