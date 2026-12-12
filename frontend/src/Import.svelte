<script>
  import { onMount } from "svelte";
  import { metricLabel } from "./readings.js";

  let { hass, people, lang, t, onChanged } = $props();

  let personKey = $state(people.find((p) => p.isMe)?.key ?? people[0]?.key);
  let file = $state(null);
  // { phase: "sending" | "reading" | "done" | "failed", progress, counts, error }
  let status = $state(null);
  let started = false;

  const busy = $derived(status?.phase === "sending" || status?.phase === "reading");
  const number = $derived(new Intl.NumberFormat(lang));

  onMount(() => {
    const unsubscribe = hass.connection.subscribeMessage(
      (job) => {
        if (!job || (!started && job.state !== "running")) return;
        status =
          job.state === "running"
            ? { phase: "reading", progress: job.progress }
            : job.state === "done"
              ? { phase: "done", counts: job.counts, skipped: job.skipped ?? {} }
              : { phase: "failed", error: job.error };
        if (job.state !== "running") onChanged();
      },
      { type: "local_health/import/subscribe" },
    );
    return () => unsubscribe.then((stop) => stop());
  });

  async function start() {
    const person = people.find((p) => p.key === personKey);
    const query = person.storeId ? `person_id=${person.storeId}` : `ha_person=${encodeURIComponent(person.haPerson)}`;
    if (hass.auth.expired) await hass.auth.refreshAccessToken();
    started = true;
    status = { phase: "sending", progress: 0 };
    // XMLHttpRequest, not fetch: only it reports upload progress.
    const request = new XMLHttpRequest();
    request.open("POST", `/api/local_health/import?${query}`);
    request.setRequestHeader("Authorization", `Bearer ${hass.auth.data.access_token}`);
    request.upload.onprogress = (e) => (status = { phase: "sending", progress: e.loaded / e.total });
    request.onload = () => {
      if (request.status >= 300) {
        let error = request.statusText;
        try {
          error = JSON.parse(request.responseText).message ?? error;
        } catch {}
        status = { phase: "failed", error };
      } else if (status.phase === "sending") status = { phase: "reading", progress: 0 };
    };
    request.onerror = () => (status = { phase: "failed", error: t("error") });
    request.send(file);
  }
</script>

<section class="card">
  <p>{t("importIntro")}</p>
  <p>{t("importHow")}</p>
  <p class="muted">{t("importWhat")}</p>

  <div class="fields">
    <label>
      <span>{t("importFor")}</span>
      <select bind:value={personKey} disabled={busy}>
        {#each people as p (p.key)}
          <option value={p.key}>{p.name}</option>
        {/each}
      </select>
    </label>
    <label>
      <span>{t("importFile")}</span>
      <input type="file" accept=".zip,application/zip" disabled={busy} onchange={(e) => (file = e.currentTarget.files[0] ?? null)} />
    </label>
  </div>

  <div class="actions">
    <button class="primary" disabled={!file || !personKey || busy} onclick={start}>{t("importStart")}</button>
  </div>

  {#if status}
    <div class="status" role="status">
      {#if busy}
        <p>{t(status.phase === "sending" ? "importSending" : "importReading", { n: Math.round(status.progress * 100) })}</p>
        <div class="bar" aria-hidden="true"><span style:width="{status.progress * 100}%"></span></div>
      {:else if status.phase === "failed"}
        <p class="error">{t("importFailed", { error: status.error })}</p>
      {:else}
        {@const counts = Object.entries(status.counts).filter(([, n]) => n)}
        <p><strong>{t("importDone")}</strong></p>
        {#if counts.length}
          <ul>
            {#each counts as [metric, n] (metric)}
              <li><span>{metricLabel(metric, t)}</span><span>{number.format(n)}</span></li>
            {/each}
          </ul>
        {:else}
          <p>{t("importNothing")}</p>
        {/if}
        {@const skipped = Object.entries(status.skipped)}
        {#if skipped.length}
          <details>
            <summary>{t("importSkipped", { n: skipped.length })}</summary>
            <p class="muted">{t("importSkippedNote")}</p>
            <ul>
              {#each skipped as [name, n] (name)}
                <li><span>{name.replace(/([a-z])(?=[A-Z])|([A-Z])(?=[A-Z][a-z])/g, "$1$2 ")}</span><span>{number.format(n)}</span></li>
              {/each}
            </ul>
          </details>
        {/if}
      {/if}
    </div>
  {/if}
</section>

<style>
  .card {
    padding: 16px 20px 20px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  p {
    margin: 0 0 10px;
    line-height: 1.5;
    color: var(--primary-text-color);
  }
  .muted {
    color: var(--secondary-text-color);
    font-size: 0.875rem;
  }
  .fields {
    display: grid;
    gap: 14px;
    margin-top: 16px;
  }
  label {
    display: grid;
    gap: 6px;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  select,
  input {
    font: inherit;
    font-size: 0.9375rem;
    color: var(--primary-text-color);
  }
  select {
    padding: 8px 10px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: 8px;
  }
  .actions {
    margin-top: 18px;
  }
  .primary {
    padding: 8px 20px;
    font: inherit;
    font-weight: 500;
    color: var(--text-primary-color, #fff);
    background: var(--primary-color);
    border: 0;
    border-radius: 999px;
    cursor: pointer;
  }
  .primary:disabled {
    opacity: 0.4;
    cursor: default;
  }
  .status {
    margin-top: 18px;
    padding-top: 16px;
    border-top: 1px solid var(--divider-color);
  }
  .bar {
    height: 6px;
    overflow: hidden;
    background: color-mix(in srgb, var(--primary-color) 15%, transparent);
    border-radius: 3px;
  }
  .bar span {
    display: block;
    height: 100%;
    background: var(--primary-color);
    transition: width 0.3s;
  }
  details {
    margin-top: 16px;
  }
  summary {
    cursor: pointer;
    font-size: 0.875rem;
    font-weight: 500;
  }
  .error {
    color: var(--error-color);
  }
  ul {
    display: grid;
    gap: 6px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  li {
    display: flex;
    justify-content: space-between;
    font-size: 0.9375rem;
  }
  li span:last-child {
    font-variant-numeric: tabular-nums;
    color: var(--secondary-text-color);
  }
</style>
