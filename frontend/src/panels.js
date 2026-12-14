// Open one of the top-right panels from anywhere in the app: openPanel("notifications") or openPanel("profile").
// AppLayout listens for this event and shows the panel.
export function openPanel(name) {
  window.dispatchEvent(new CustomEvent("paysplit:open-panel", { detail: name }));
}
