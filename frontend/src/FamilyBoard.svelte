<script>
  import Avatar from "./Avatar.svelte";
  import Empty from "./Empty.svelte";
  import Reading from "./Reading.svelte";
  import { ROWS, cell } from "./readings.js";

  let { people, latest, now, t, lang, onOpen, quiet = false } = $props();

  const rows = $derived(
    ROWS.map((row) => ({ row, cells: people.map((p) => p.storeId && cell(latest, p.storeId, row, lang)) })).filter(
      ({ cells }) => cells.some(Boolean),
    ),
  );
</script>

{#if people.length === 0}
  <div class="sheet"><Empty title={t("noPersons")} body={t("noPersonsBody")} /></div>
{:else}
  <div class="sheet">
    <div class="scroller">
      <table style:--people={people.length}>
        <caption class="visually-hidden">{t("household")}</caption>
        <thead>
          <tr>
            <td class="corner"></td>
            {#each people as person (person.key)}
              <th scope="col">
                <button class="person" onclick={() => onOpen(person)}>
                  <Avatar {person} />
                  <span class="name">{person.name}</span>
                  {#if person.isMe}<span class="me">{t("you")}</span>{/if}
                </button>
              </th>
            {/each}
          </tr>
        </thead>
        {#if rows.length}
          <tbody>
            {#each rows as { row, cells } (row.key)}
              <tr>
                <th scope="row">{t(row.key)}</th>
                {#each cells as reading, i (people[i].key)}
                  <td>
                    {#if reading}<Reading {reading} {now} {t} />{:else}<span class="none">–</span>{/if}
                  </td>
                {/each}
              </tr>
            {/each}
          </tbody>
        {/if}
      </table>
    </div>
    {#if !rows.length && !quiet}
      <Empty title={t("emptyTitle")} body={t("emptyBody")} />
    {/if}
  </div>
{/if}

<style>
  .sheet {
    width: fit-content;
    min-width: min(100%, 36rem);
    max-width: 100%;
    background: var(--card-background-color);
    border: 1px solid var(--divider-color);
    border-radius: var(--ha-card-border-radius, 12px);
    overflow: hidden;
  }
  .scroller {
    overflow-x: auto;
    scrollbar-width: thin;
    scrollbar-color: var(--divider-color) transparent;
  }
  table {
    border-collapse: collapse;
  }
  th,
  td {
    padding: 14px 16px;
    text-align: left;
    vertical-align: top;
  }
  thead th {
    width: 12rem;
    padding: 16px 8px 14px;
  }
  tbody th,
  tbody td {
    border-top: 1px solid var(--divider-color);
  }
  .corner,
  tbody th {
    position: sticky;
    left: 0;
    z-index: 1;
    background: var(--card-background-color);
  }
  tbody th {
    padding-top: 18px;
    font-size: 0.875rem;
    font-weight: 400;
    color: var(--secondary-text-color);
    white-space: nowrap;
  }
  .person {
    display: flex;
    align-items: center;
    gap: 10px;
    width: 100%;
    padding: 6px 8px;
    border: 0;
    border-radius: 10px;
    background: none;
    color: var(--primary-text-color);
    font: inherit;
    text-align: left;
    cursor: pointer;
    transition: background-color 160ms cubic-bezier(0.16, 1, 0.3, 1);
  }
  .person:hover {
    background: color-mix(in srgb, var(--primary-text-color) 6%, transparent);
  }
  .name {
    font-size: 0.9375rem;
    font-weight: 500;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .me {
    flex: none;
    padding: 2px 8px;
    border-radius: 999px;
    background: color-mix(in srgb, var(--primary-color) 14%, transparent);
    color: var(--primary-color);
    font-size: 0.75rem;
    font-weight: 500;
  }
  @media (max-width: 600px) {
    thead th {
      width: 9rem;
      padding: 12px 4px 10px;
    }
    th,
    td {
      padding: 12px 10px;
    }
    tbody th {
      padding-top: 15px;
      font-size: 0.8125rem;
    }
    .person {
      flex-direction: column;
      align-items: flex-start;
      gap: 6px;
    }
  }
  .none {
    color: var(--disabled-text-color, var(--secondary-text-color));
  }
</style>
