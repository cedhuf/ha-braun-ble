import { untrack } from "svelte";

// What Home Assistant hands the panel element, made reactive for the components.
export const panel = $state({ hass: null, narrow: false, route: null });

// A websocket request; hass changes on every state change in the house, so callers must not depend on it.
export const ws = (message) => untrack(() => panel.hass.connection.sendMessagePromise(message));

// Answers to read requests, in memory only: a page seen before shows at once, then refreshes.
const answers = new Map();
export function read(message, apply) {
  const key = JSON.stringify(message);
  if (answers.has(key)) untrack(() => apply(answers.get(key)));
  return ws(message).then((answer) => {
    answers.delete(key);
    answers.set(key, answer);
    if (answers.size > 60) answers.delete(answers.keys().next().value);
    apply(answer);
  });
}
