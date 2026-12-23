// How the page looks and reads for this player, and their password.
import { $ } from "/static/dom.js";
import { send } from "/static/link.js";
import { keep, keepShared, recall, recallShared } from "/static/memory.js";

function applySettings() {
  document.documentElement.dataset.light = recallShared("light");
  document.documentElement.dataset.size = recallShared("size");
}
for (const name of ["light", "size"]) {
  const control = $(`set-${name}`);
  control.value = recallShared(name);
  control.addEventListener("change", () => {
    keepShared(name, control.value);
    applySettings();
  });
}
applySettings();
$("set-quiet").addEventListener("change", (event) => keep("quiet", event.target.checked ? "1" : ""));
$("open-settings").addEventListener("click", () => {
  $("set-quiet").checked = !!recall("quiet");
  $("settings").showModal();
});

export function askPassword() { $("settings").close(); $("password-box").showModal(); $("pw-new").focus(); }
$("set-password").addEventListener("click", askPassword);
$("pw-form").addEventListener("submit", (event) => {
  event.preventDefault();
  send({ t: "password", password: $("pw-new").value });
  $("pw-new").value = "";
  $("password-box").close();
});
