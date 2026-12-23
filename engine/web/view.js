// Standing information: map, place, people, things, panels. Redrawn a section at a time.
import { $, act, el, redraw } from "/static/dom.js";
import { drawMap } from "/static/map.js";

// Panels change every second. What is already there is kept, so that a press on it is never lost.
function settle(box, fresh) {
  fresh.forEach((node, i) => {
    const old = box.childNodes[i];
    if (!old) return box.append(node);
    if (old.nodeName !== node.nodeName) return old.replaceWith(node);
    if (old.nodeType === Node.TEXT_NODE) { if (old.data !== node.data) old.data = node.data; return; }
    for (const { name } of [...old.attributes]) if (!node.hasAttribute(name)) old.removeAttribute(name);
    for (const { name, value } of node.attributes) if (old.getAttribute(name) !== value) old.setAttribute(name, value);
    settle(old, [...node.childNodes]);
  });
  while (box.childNodes.length > fresh.length) box.lastChild.remove();
}

function card(thing) {
  const [look, ...others] = thing.actions;
  const line = thing.doing || thing.role || "";
  return el("li", { class: `card k-${thing.kind}` },
    act(thing.name, look.cmd, "name", `Look at ${thing.name}`),
    line ? el("span", { class: "doing" }, line) : null,
    others.length ? el("span", { class: "acts" },
      ...others.map((a) => act(a.label, a.cmd, "", `${a.label} ${thing.name}`))) : null);
}

const state = { talk: { options: [] }, question: { options: [] }, place: { actions: [] } };

function drawOffers() {
  const { talk, question, place } = state;
  // A suggestion asks no question, so it does not take the place of what could be said.
  const asked = question.options.length && (question.text || !talk.options.length);
  const answers = asked ? question.options : talk.options;
  const box = $("offers");
  if (answers.length) {
    const lead = asked ? question.text || "Did you mean:" : `You could say to ${talk.with}:`;
    redraw(box, el("p", {}, lead), ...answers.map((o, i) => act(`${i + 1}. ${o.label}`, o.cmd, "answer")));
  } else redraw(box, ...place.actions.map((a) => act(a.label, a.cmd)));
}

const draw = {
  clock: (c) => { $("clock").textContent = `Day ${c.day}, ${c.time}`; },
  place: (p) => {
    state.place = p;
    $("here-title").textContent = p.name;
    redraw($("exits"), ...p.exits.map((x) => {
      const note = x.to || x.label;
      const shut = x.closed ? ", closed just now" : "";
      const node = act(x.way, x.cmd, `exit${x.closed ? " closed" : ""}`, `Go ${x.way}${note ? `, ${note}` : ""}${shut}`);
      if (note) node.append(el("small", {}, note));
      if (x.closed) node.append(el("small", {}, "Closed just now"));
      return node;
    }));
    drawOffers();
  },
  people: (list) => redraw($("people"), ...list.map(card)),
  items: (list) => redraw($("items"), ...list.map(card)),
  inventory: (i) => {
    $("load").textContent = `${i.used} of ${i.capacity} ${i.unit}`;
    redraw($("inventory"), ...(i.items.length ? i.items.map(card) : [el("li", { class: "none" }, "Nothing yet.")]));
  },
  talk: (t) => { state.talk = t; drawOffers(); },
  question: (q) => { state.question = q; drawOffers(); },
  journal: (quests) => {
    const open = quests.filter((q) => !q.ending), done = quests.filter((q) => q.ending);
    redraw($("journal"),
      ...(quests.length ? [] : [el("li", { class: "none" }, "Nothing on your mind.")]),
      ...open.map((q) => el("li", {}, el("strong", {}, q.name), el("span", {}, q.text),
        act("Hint", `hint ${q.name}`, "", `Hint for ${q.name}`))),
      ...done.map((q) => el("li", { class: "done" }, el("strong", {}, q.name), el("span", {}, `Ended: ${q.ending}.`))));
  },
  panels: (panels) => {
    const boxes = [$("panels"), $("pinned")];
    const focused = boxes.some((box) => box.contains(document.activeElement));
    const full = panels.filter((p) => p.rows.length);
    settle(boxes[0], full.filter((p) => !p.pinned).map((panel) => el("section", {},
      el("h2", {}, panel.title),
      el("dl", {}, ...panel.rows.flatMap(row)))));
    settle(boxes[1], full.filter((p) => p.pinned).map((panel) => el("dl", { "aria-label": panel.title },
      ...panel.rows.map((r) => el("div", {}, ...row(r))))));
    if (focused && !boxes.some((box) => box.contains(document.activeElement))) $("input").focus();
    // A theme names the gauge its motif follows, as "panel" or "panel/Row label".
    const [id, label] = (document.body.dataset.gauge || "").split("/");
    const level = panels.find((p) => p.id === id)?.rows.find((r) => r.gauge !== null && (!label || r.label === label));
    if (level) document.body.style.setProperty("--level", level.gauge);
  },
  // The room for these stays once they have been needed, so that nothing moves under a finger.
  urgent: (list) => {
    if (list.length) document.body.dataset.urgent = "seen";
    redraw($("urgent"), ...list.map((o) => act(o.label, o.cmd)));
  },
  map: drawMap,
};

function row(r) {
  return [
    el("dt", {}, r.label),
    el("dd", {}, el("span", {}, ...r.spans.map((s) => (s.cmd ? act(s.v, s.cmd, "inline") : document.createTextNode(s.v)))),
      r.gauge === null ? null : gauge(r)),
  ];
}

function gauge(row) {
  return el("meter", { min: 0, max: 1, value: row.gauge, "aria-label": row.label });
}

export function drawView(parts) {
  for (const [name, part] of Object.entries(parts)) draw[name]?.(part);
}
