// The administrator's live view of the running world.
import { $, el } from "/static/dom.js";
import { send } from "/static/link.js";

export function showAdmin(message) {
  const box = $("admin"), data = message.data;
  if (!data) return box.close();
  if (message.open && !box.open) box.showModal();
  if (!box.open) return;
  const figure = (label, value) => el("div", { class: "figure" }, el("dt", {}, label), el("dd", {}, String(value)));
  const list = (title, rows) => el("section", {}, el("h3", {}, title),
    rows.length ? el("ul", {}, ...rows.map((row) => el("li", {}, row))) : el("p", {}, "None."));
  $("admin-body").replaceChildren(
    el("dl", { class: "figures" },
      figure("Up", `${Math.floor(data.uptime / 60)} min`), figure("World time", data.clock),
      figure("NPCs", data.npcs), figure("Entities", data.entities),
      figure("Command ms, p50 / p95 / p99", data.command_ms.join(" / ")),
      figure("Tick ms, p50 / p95 / p99", data.tick_ms.join(" / ")),
      figure("Clock lateness ms, p95", data.lateness_ms), figure("Save ms, p95", data.checkpoint_ms),
      figure("Errors", data.errors)),
    list("Awake", data.players.map((p) => `${p.name}, ${p.at}`)),
    list("Content problems", data.content_problems), list("Recent warnings", data.recent));
}
$("admin").addEventListener("close", () => send({ t: "line", text: "admin close" }));
$("admin-close").addEventListener("click", () => $("admin").close());
