<script>
  import { onMount } from "svelte";

  // A Home Assistant subentry flow (add or reconfigure a device), rendered from its data schema.
  let { hass, entryId, subentryId = null, address = null, note = null, t, onClose } = $props();

  const BASE = "config/config_entries/subentries/flow";
  let dialog;
  let step = $state(null);
  let values = $state({});
  let custom = $state({});
  let busy = $state(true);
  let localize = $state(() => "");
  let flowId = null;
  let finished = false;

  const key = (path) => `component.local_health.config_subentries.device.${path}`;
  const say = (path, vars) => localize(key(path), vars) || "";

  onMount(() => {
    dialog.showModal();
    start();
    return () => flowId && !finished && hass.callApi("DELETE", `${BASE}/${flowId}`).catch(() => {});
  });

  async function start() {
    localize = await hass.loadBackendTranslation("config_subentries", "local_health");
    const body = { handler: [entryId, "device"], ...(subentryId ? { subentry_id: subentryId } : {}) };
    show(await hass.callApi("POST", BASE, body));
  }

  function show(result) {
    flowId = result.flow_id;
    // Started from a device in range: its choice on the first step is already known.
    if (address && result.type === "form" && result.step_id === "user") {
      const offered = result.data_schema[0]?.options?.some(([value]) => value === address);
      if (offered) return submit({ address });
    }
    finished = result.type !== "form";
    step = result;
    values = {};
    custom = {};
    for (const field of result.data_schema ?? []) {
      values[field.name] = field.description?.suggested_value ?? field.default ?? (isMulti(field) ? [] : field.type === "boolean" ? false : "");
    }
    busy = false;
  }

  async function submit(input = values) {
    busy = true;
    input = Object.fromEntries(Object.entries(input).filter(([, value]) => value !== ""));
    try {
      show(await hass.callApi("POST", `${BASE}/${flowId}`, input));
    } catch (err) {
      step = { type: "abort", reason: "unknown", message: err?.body?.message ?? String(err) };
      finished = true;
      busy = false;
    }
  }

  function close() {
    dialog.close();
    onClose(step?.type === "create_entry" || step?.reason === "reconfigure_successful");
  }

  const options = (field) =>
    field.options?.map(([value, label]) => ({ value, label })) ?? field.selector?.select?.options ?? [];
  const isMulti = (field) => Boolean(field.selector?.select?.multiple);
  const canType = (field) => Boolean(field.selector?.select?.custom_value);
  const label = (field) => say(`step.${step.step_id}.data.${field.name}`) || field.name;
  const help = (field) => say(`step.${step.step_id}.data_description.${field.name}`);
  const optionLabel = (field, value) => options(field).find((o) => o.value === value)?.label ?? value;

  // Enough Markdown for the flow texts: bold, numbered and bulleted lines, paragraphs.
  function markdown(text) {
    const escape = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    return escape(text)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.+?)\*/g, "<em>$1</em>")
      .split(/\n{2,}/)
      .map((block) => {
        const lines = block.split("\n");
        const list = lines.every((l) => /^- /.test(l)) ? "ul" : lines.every((l) => /^\d+\. /.test(l)) ? "ol" : null;
        if (!list) return `<p>${lines.join("<br>")}</p>`;
        return `<${list}>${lines.map((l) => `<li>${l.replace(/^(- |\d+\. )/, "")}</li>`).join("")}</${list}>`;
      })
      .join("");
  }

  function toggle(field, value, on) {
    const list = values[field.name];
    values[field.name] = on ? [...list, value] : list.filter((v) => v !== value);
  }

  function addCustom(field) {
    const name = (custom[field.name] ?? "").trim();
    if (!name) return;
    if (isMulti(field)) values[field.name] = [...values[field.name], name];
    else values[field.name] = name;
    custom[field.name] = "";
  }
</script>

<dialog bind:this={dialog} oncancel={(e) => (e.preventDefault(), close())}>
  {#if !step}
    <p class="wait">{t("working")}...</p>
  {:else if step.type === "form"}
    <form
      onsubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <h2>{say(`step.${step.step_id}.title`, step.description_placeholders) || t("addDevice")}</h2>
      {#if say(`step.${step.step_id}.description`)}
        <div class="text">{@html markdown(say(`step.${step.step_id}.description`, step.description_placeholders))}</div>
      {/if}
      {#if note && step.step_id === "user"}<p class="help">{note}</p>{/if}
      {#if step.errors?.base}
        <p class="error" role="alert">{say(`error.${step.errors.base}`) || step.errors.base}</p>
      {/if}

      {#each step.data_schema as field (field.name)}
        {@const id = `f-${field.name}`}
        <div class="field">
          {#if field.type === "boolean"}
            <label class="check"><input type="checkbox" {id} bind:checked={values[field.name]} disabled={busy} /> {label(field)}</label>
          {:else if isMulti(field)}
            <span class="label">{label(field)}</span>
            <div class="choices">
              {#each [...options(field).map((o) => o.value), ...values[field.name].filter((v) => !options(field).some((o) => o.value === v))] as value (value)}
                <label class="check">
                  <input
                    type="checkbox"
                    checked={values[field.name].includes(value)}
                    disabled={busy}
                    onchange={(e) => toggle(field, value, e.currentTarget.checked)}
                  />
                  {optionLabel(field, value)}
                </label>
              {/each}
            </div>
            {#if canType(field)}
              <div class="row">
                <input type="text" placeholder={t("typeName")} bind:value={custom[field.name]} disabled={busy} />
                <button type="button" class="flat" onclick={() => addCustom(field)}>{t("addName")}</button>
              </div>
            {/if}
          {:else if options(field).length || canType(field)}
            <label class="label" for={id}>{label(field)}</label>
            <select {id} bind:value={values[field.name]} disabled={busy}>
              {#if !field.required}<option value="">-</option>{/if}
              {#each options(field) as option (option.value)}
                <option value={option.value}>{option.label}</option>
              {/each}
              {#if values[field.name] && !options(field).some((o) => o.value === values[field.name])}
                <option value={values[field.name]}>{values[field.name]}</option>
              {/if}
            </select>
            {#if canType(field)}
              <div class="row">
                <input type="text" placeholder={t("newPerson")} bind:value={custom[field.name]} disabled={busy} />
                <button type="button" class="flat" onclick={() => addCustom(field)}>{t("addName")}</button>
              </div>
            {/if}
          {:else}
            <label class="label" for={id}>{label(field)}</label>
            <input {id} type="text" bind:value={values[field.name]} required={field.required} disabled={busy} autocomplete="off" />
          {/if}
          {#if help(field)}<p class="help">{help(field)}</p>{/if}
        </div>
      {/each}

      <footer>
        <button type="button" class="flat" onclick={close}>{t("cancel")}</button>
        <button type="submit" class="primary" disabled={busy}>{busy ? `${t("working")}...` : t("next")}</button>
      </footer>
    </form>
  {:else}
    <h2>{t("addDevice")}</h2>
    <p class="text">
      {#if step.type === "create_entry"}{t("flowDone")}{:else}{say(`abort.${step.reason}`) || step.message || step.reason}{/if}
    </p>
    <footer><button class="primary" onclick={close}>{t("close")}</button></footer>
  {/if}
</dialog>

<style>
  dialog {
    width: min(560px, calc(100vw - 32px));
    max-height: calc(100vh - 64px);
    padding: 24px;
    border: 0;
    border-radius: var(--ha-dialog-border-radius, 28px);
    background: var(--ha-dialog-surface-background, var(--card-background-color));
    color: var(--primary-text-color);
    box-shadow: 0 12px 48px rgb(0 0 0 / 0.24);
  }
  dialog::backdrop {
    background: rgb(0 0 0 / 0.32);
  }
  h2 {
    margin: 0 0 12px;
    font-size: 1.5rem;
    font-weight: 400;
  }
  .text,
  .wait {
    font-size: 0.9375rem;
    line-height: 1.5;
    color: var(--secondary-text-color);
  }
  .text :global(p) {
    margin: 0 0 10px;
  }
  .text :global(ul),
  .text :global(ol) {
    margin: 0 0 10px;
    padding-left: 20px;
  }
  .error {
    padding: 10px 12px;
    border-radius: 8px;
    background: color-mix(in srgb, var(--error-color, #db4437) 12%, transparent);
    color: var(--error-color, #db4437);
    font-size: 0.875rem;
  }
  .field {
    display: grid;
    gap: 6px;
    margin-top: 16px;
  }
  .label {
    font-size: 0.875rem;
    color: var(--primary-text-color);
  }
  .help {
    margin: 0;
    font-size: 0.8125rem;
    line-height: 1.45;
    color: var(--secondary-text-color);
  }
  input[type="text"],
  select {
    min-height: 40px;
    padding: 0 12px;
    border: 1px solid var(--divider-color);
    border-radius: 8px;
    background: var(--card-background-color);
    color: var(--primary-text-color);
    font: inherit;
  }
  .choices {
    display: grid;
    gap: 2px;
  }
  .check {
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 36px;
    font-size: 0.9375rem;
    cursor: pointer;
  }
  input[type="checkbox"] {
    width: 18px;
    height: 18px;
    margin: 0;
    accent-color: var(--primary-color);
  }
  .row {
    display: flex;
    gap: 8px;
  }
  .row input {
    flex: 1;
    min-width: 0;
  }
  footer {
    display: flex;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 24px;
  }
  button {
    min-height: 40px;
    padding: 0 18px;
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
  .primary:disabled {
    opacity: 0.5;
    cursor: default;
  }
  .flat {
    background: none;
    color: var(--primary-color);
  }
  .flat:hover {
    background: color-mix(in srgb, var(--primary-color) 10%, transparent);
  }
</style>
