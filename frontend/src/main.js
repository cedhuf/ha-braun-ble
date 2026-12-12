import { mount } from "svelte";
import App from "./App.svelte";
import { panel } from "./state.svelte.js";

class LocalHealthPanel extends HTMLElement {
  connectedCallback() {
    if (this.shadowRoot) return;
    // Svelte appends component styles to the shadow root that holds them.
    mount(App, { target: this.attachShadow({ mode: "open" }) });
  }
  set hass(value) {
    panel.hass = value;
  }
  set narrow(value) {
    panel.narrow = value;
  }
  set route(value) {
    panel.route = value;
  }
}

// A new bundle version loads as a new module in a page that already defined the element.
if (!customElements.get("local-health-panel")) customElements.define("local-health-panel", LocalHealthPanel);
