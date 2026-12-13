<script>
  let { hass, people, t } = $props();

  const stored = $derived(people.filter((p) => p.storeId));
  let who = $state("");
  // the format being prepared, or an error message
  let busy = $state(null);
  let error = $state(null);

  async function download(format) {
    busy = format;
    error = null;
    try {
      if (hass.auth.expired) await hass.auth.refreshAccessToken();
      const query = new URLSearchParams({ format, ...(format === "csv" && who ? { person_id: who } : {}) });
      const response = await fetch(`/api/local_health/export?${query}`, {
        headers: { Authorization: `Bearer ${hass.auth.data.access_token}` },
      });
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).message ?? response.statusText);
      const name = response.headers.get("Content-Disposition")?.match(/filename="(.+)"/)?.[1] ?? "local-health";
      const url = URL.createObjectURL(await response.blob());
      const link = Object.assign(document.createElement("a"), { href: url, download: name });
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) {
      error = t("exportFailed", { error: e.message });
    } finally {
      busy = null;
    }
  }
</script>

<section class="lh-card">
  <h2>{t("exportOpen")}</h2>
  <p>{t("exportOpenBody")}</p>
  <label>
    <span>{t("exportWho")}</span>
    <select class="lh-select" bind:value={who} disabled={busy}>
      <option value="">{t("everyone")}</option>
      {#each stored as p (p.storeId)}
        <option value={p.storeId}>{p.name}</option>
      {/each}
    </select>
  </label>
  <button class="lh-button" disabled={busy} onclick={() => download("csv")}>
    {busy === "csv" ? t("exportPreparing") : t("exportCsv")}
  </button>
</section>

<section class="lh-card">
  <h2>{t("exportBackup")}</h2>
  <p>{t("exportBackupBody")}</p>
  <button class="lh-button" disabled={busy} onclick={() => download("sqlite")}>
    {busy === "sqlite" ? t("exportPreparing") : t("exportSqlite")}
  </button>
</section>

{#if error}
  <p class="lh-error" role="alert">{error}</p>
{/if}

<style>
  .lh-card {
    display: grid;
    gap: 12px;
    justify-items: start;
    margin-bottom: 16px;
  }
  h2 {
    margin: 0;
    font-size: 1.125rem;
    font-weight: 500;
  }
  p {
    margin: 0;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  label {
    display: grid;
    gap: 6px;
    width: 100%;
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
</style>
