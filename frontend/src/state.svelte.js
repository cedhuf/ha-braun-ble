import { untrack } from "svelte";

// What Home Assistant hands the panel element, made reactive for the components.
export const panel = $state({ hass: null, narrow: false, route: null });

// A websocket request; hass changes on every state change in the house, so callers must not depend on it.
export const ws = (message) => untrack(() => panel.hass.connection.sendMessagePromise(message));
