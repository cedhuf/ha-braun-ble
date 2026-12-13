import { mount } from "svelte";
import App from "./App.svelte";
import { panel } from "./state.svelte.js";

class LocalHealthPanel extends HTMLElement {
  connectedCallback() {
    if (this.shadowRoot) return;
    // Svelte appends component styles to the shadow root that holds them.
    const root = this.attachShadow({ mode: "open" });
    // Same frame as HA's own pages: the panel stays put and its content scrolls inside it.
    const style = document.createElement("style");
    style.textContent =
      ":host{display:block;height:100%;overflow:hidden;position:relative}:host([narrow]){position:fixed;width:100%}";
    root.append(style);
    mount(App, { target: root });
  }
  set hass(value) {
    panel.hass = value;
  }
  set narrow(value) {
    panel.narrow = value;
    this.toggleAttribute("narrow", !!value);
  }
  set route(value) {
    panel.route = value;
  }
}

// A new bundle version loads as a new module in a page that already defined the element.
if (!customElements.get("local-health-panel")) customElements.define("local-health-panel", LocalHealthPanel);
