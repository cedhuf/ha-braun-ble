<script>
  import Avatar from "./Avatar.svelte";
  import Empty from "./Empty.svelte";
  import Reading from "./Reading.svelte";
  import { ROWS, cell } from "./readings.js";

  let { person, latest, now, t, lang } = $props();

  const readings = $derived(
    person.storeId
      ? ROWS.map((row) => ({ row, reading: cell(latest, person.storeId, row, lang) })).filter((r) => r.reading)
      : [],
  );
</script>

<header class="who">
  <Avatar {person} size={56} />
  <div>
    <h1>{person.name}</h1>
    {#if person.isMe}<span class="me">{t("you")}</span>{/if}
  </div>
</header>

<div class="sheet">
  {#if readings.length}
    <ul class="latest">
      {#each readings as { row, reading } (row.key)}
        <li>
          <span class="label">{t(row.key)}</span>
          <Reading {reading} {now} {t} large />
        </li>
      {/each}
    </ul>
  {:else}
    <Empty title={t("personEmptyTitle", { name: person.name })} body={t("personEmptyBody")} />
  {/if}
</div>

<style>
  .who {
    display: flex;
    align-items: center;
    gap: 16px;
    margin: 8px 4px 20px;
  }
  h1 {
    margin: 0;
    font-size: 1.5rem;
    font-weight: 500;
    line-height: 1.2;
    color: var(--primary-text-color);
  }
  .me {
    display: inline-block;
    margin-top: 4px;
    font-size: 0.8125rem;
    color: var(--primary-color);
    font-weight: 500;
  }
  .sheet {
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
  }
  .latest {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr));
    gap: 20px 8px;
    margin: 0;
    padding: 20px;
    list-style: none;
  }
  li {
    display: grid;
    gap: 6px;
  }
  .label {
    font-size: 0.875rem;
    color: var(--secondary-text-color);
  }
</style>
