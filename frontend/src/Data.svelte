<script>
  import Export from "./Export.svelte";
  import { metricLabel } from "./readings.js";

  let { hass, people, t, lang } = $props();

  const ws = (message) => hass.connection.sendMessagePromise(message);
  const stored = $derived(people.filter((p) => p.storeId));
  const names = $derived(Object.fromEntries(stored.map((p) => [p.storeId, p.name])));

  let usage = $state(null);
  let months = $state(12);
  let preview = $state(null);
  let who = $state(people.find((p) => p.storeId)?.storeId ?? "");
  let busy = $state(null);
  let error = $state(null);
  let done = $state(null);

  const mb = (bytes) => `${new Intl.NumberFormat(lang, { maximumFractionDigits: 1 }).format(bytes / 1e6)} ${t("mb")}`;
  const day = (ms) => new Date(ms).toLocaleDateString(lang, { day: "numeric", month: "long", year: "numeric" });

  async function load() {
    try {
      usage = await ws({ type: "local_health/data" });
    } catch (e) {
      error = e.message;
    }
  }
  load();

  $effect(() => {
    const m = months;
    preview = null;
    ws({ type: "local_health/data/compress", months: m }).then((r) => months === m && (preview = r));
  });

  const byPerson = $derived(sum(usage?.parts ?? [], (p) => p.person_id ?? ""));
  const byMetric = $derived(sum(usage?.parts ?? [], (p) => p.metric).slice(0, 6));
  const perYear = $derived((usage?.parts ?? []).reduce((a, p) => a + p.recent, 0));

  function sum(parts, key) {
    const out = {};
    for (const p of parts) out[key(p)] = (out[key(p)] ?? 0) + p.bytes;
    return Object.entries(out).sort((a, b) => b[1] - a[1]);
  }

  async function act(kind, run) {
    busy = kind;
    error = null;
    done = null;
    try {
      done = await run();
      await load();
    } catch (e) {
      error = e.code === "in_use" ? t("deleteInUse", { devices: e.message }) : e.message;
    } finally {
      busy = null;
    }
  }

  function compress() {
    if (!confirm(t("compressConfirm", { months, size: mb(preview.bytes) }))) return;
    act("compress", async () => {
      await ws({ type: "local_health/data/compress", months, apply: true });
      return t("compressDone");
    });
  }

  function remove() {
    const name = who ? names[who] : null;
    if (!confirm(name ? t("deletePersonConfirm", { name }) : t("deleteAllConfirm"))) return;
    act("delete", async () => {
      await ws({ type: "local_health/data/delete", ...(who ? { person_id: who } : {}) });
      who = "";
      return t("deleteDone");
    });
  }

  function restore(event) {
    const file = event.currentTarget.files[0];
    event.currentTarget.value = "";
    if (!file || !confirm(t("restoreConfirm", { name: file.name }))) return;
    act("restore", async () => {
      if (hass.auth.expired) await hass.auth.refreshAccessToken();
      const response = await fetch("/api/local_health/restore", {
        method: "POST",
        headers: { Authorization: `Bearer ${hass.auth.data.access_token}` },
        body: file,
      });
      const body = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(t("restoreFailed", { error: body.message ?? response.statusText }));
      return t("restoreDone", { persons: body.persons.join(", ") || "-" });
    });
  }
</script>

<Export {hass} {people} {t} />

<section class="card">
  <h2>{t("dataSize")}</h2>
  {#if usage}
    <p>{t("dataSizeBody", { size: mb(usage.file), year: mb(perYear) })}</p>
    {#if usage.free > 1e6}
      <p>{t("dataFree", { size: mb(usage.free) })}</p>
    {/if}
    <dl>
      {#each byPerson as [id, bytes] (id)}
        <dt>{names[id] ?? t("unassigned")}</dt>
        <dd>{mb(bytes)}</dd>
      {/each}
    </dl>
    <h3>{t("dataLargest")}</h3>
    <dl>
      {#each byMetric as [metric, bytes] (metric)}
        <dt>{metricLabel(metric, t)}</dt>
        <dd>{mb(bytes)}</dd>
      {/each}
    </dl>
  {:else if !error}
    <p aria-live="polite">{t("loading")}</p>
  {/if}
</section>

<section class="card">
  <h2>{t("compress")}</h2>
  <p>{t("compressBody")}</p>
  {#if usage?.compressed_before}
    <p>{t("compressedBefore", { date: day(usage.compressed_before) })}</p>
  {/if}
  <label>
    <span>{t("compressKeep")}</span>
    <select bind:value={months} disabled={busy}>
      {#each [6, 12, 24, 36] as m (m)}
        <option value={m}>{t("compressMonths", { n: m })}</option>
      {/each}
    </select>
  </label>
  <p aria-live="polite">
    {preview ? (preview.hours ? t("compressPreview", { size: mb(preview.bytes) }) : t("compressNothing")) : t("loading")}
  </p>
  <button class="primary" disabled={busy || !preview?.hours} onclick={compress}>
    {busy === "compress" ? t("working") : t("compressDo")}
  </button>
</section>

<section class="card">
  <h2>{t("restore")}</h2>
  <p>{t("restoreBody")}</p>
  <label class="file">
    <input type="file" accept=".db,.sqlite,application/octet-stream" disabled={busy} onchange={restore} />
    <span class="primary">{busy === "restore" ? t("working") : t("restoreChoose")}</span>
  </label>
</section>

<section class="card">
  <h2>{t("deleteData")}</h2>
  <p>{t("deleteDataBody")}</p>
  <label>
    <span>{t("deleteWho")}</span>
    <select bind:value={who} disabled={busy}>
      {#each stored as p (p.storeId)}
        <option value={p.storeId}>{p.name}</option>
      {/each}
      <option value="">{t("everything")}</option>
    </select>
  </label>
  <button class="danger" disabled={busy} onclick={remove}>
    {busy === "delete" ? t("working") : who ? t("deletePerson", { name: names[who] }) : t("deleteAll")}
  </button>
</section>

{#if error}
  <p class="error" role="alert">{error}</p>
{/if}
{#if done}
  <p class="done" role="status">{done}</p>
{/if}

<style>
  .card {
    display: grid;
    gap: 12px;
    justify-items: start;
    margin-bottom: 16px;
    padding: 16px 20px 20px;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  h2 {
    margin: 0;
    font-size: 1.125rem;
    font-weight: 500;
  }
  h3 {
    margin: 4px 0 0;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--secondary-text-color);
  }
  p {
    margin: 0;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  dl {
    display: grid;
    grid-template-columns: 1fr auto;
    gap: 6px 24px;
    width: 100%;
    margin: 0;
  }
  dd {
    margin: 0;
    font-variant-numeric: tabular-nums;
    text-align: end;
  }
  label {
    display: grid;
    gap: 6px;
    width: 100%;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
  select {
    padding: 8px 10px;
    font: inherit;
    font-size: 0.9375rem;
    color: var(--primary-text-color);
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: 8px;
  }
  .primary {
    margin-top: 4px;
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
  .file {
    width: auto;
  }
  .file input {
    position: absolute;
    width: 1px;
    height: 1px;
    opacity: 0;
  }
  .file:focus-within .primary {
    outline: 2px solid var(--primary-color);
    outline-offset: 2px;
  }
  .danger {
    margin-top: 4px;
    padding: 8px 16px;
    font: inherit;
    font-size: 0.875rem;
    font-weight: 500;
    color: var(--error-color, #db4437);
    background: none;
    border: 1px solid color-mix(in srgb, var(--error-color, #db4437) 45%, transparent);
    border-radius: 999px;
    cursor: pointer;
  }
  .danger:hover:not(:disabled) {
    background: color-mix(in srgb, var(--error-color, #db4437) 8%, transparent);
  }
  .danger:disabled {
    opacity: 0.4;
    cursor: default;
  }
  .error {
    color: var(--error-color);
  }
  .done {
    color: var(--primary-text-color);
  }
</style>
