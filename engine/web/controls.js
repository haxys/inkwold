// Buttons and keys that work wherever one is on the page.
import { $ } from "/static/dom.js";
import { command } from "/static/composer.js";

const input = $("input");

document.addEventListener("click", (event) => {
  const target = event.target.closest("[data-cmd]");
  if (target) {
    const name = target.dataset.label || target.textContent.trim();
    const cmd = target.dataset.cmd;
    command(cmd, cmd.includes("#") || /^\d+$/.test(cmd) || cmd.startsWith("answer") ? name : cmd);
    // Picking things up and putting them on is done one after another, and shows where it was pressed.
    const handling = target.closest("#items, #inventory") && !target.classList.contains("name");
    if (matchMedia("(max-width: 860px)").matches && !handling) closeSide();
  }
  const closer = event.target.closest("[data-close]");
  if (closer) closer.closest("dialog").close();
});

document.addEventListener("keydown", (event) => {
  const typing = event.target.matches("input, textarea, select");
  if (event.key === "/" && !typing) { event.preventDefault(); input.focus(); }
  if (!event.altKey || event.ctrlKey) return;
  const goal = { m: "places", h: "exits", l: "log" }[event.key.toLowerCase()];
  if (!goal) return;
  event.preventDefault();
  if (goal !== "log") openSide();
  const place = $(goal);
  if (goal === "log") return place.focus();
  (place.querySelector("button, a, summary, [tabindex]") || place).focus();
});

const side = $("side"), toggle = $("toggle-side");
function openSide() { document.body.dataset.side = "open"; toggle.setAttribute("aria-expanded", "true"); }
function closeSide() { delete document.body.dataset.side; toggle.setAttribute("aria-expanded", "false"); }
toggle.addEventListener("click", () => (document.body.dataset.side ? closeSide() : openSide()));
document.addEventListener("keydown", (event) => {
  const aside = side.contains(event.target) || document.body.dataset.side;
  if (event.key === "Escape" && aside && !document.querySelector("dialog[open]")) { closeSide(); input.focus(); }
});
