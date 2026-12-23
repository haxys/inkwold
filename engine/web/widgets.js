// One widget for each kind of field. They are made from the descriptions the server sends.
import { $, el } from "/static/dom.js";

// The message the form came in: what it can refer to, and which rules there are.
let form, count = 0;

// Something typed that has nowhere to go, such as a value without a name.
export class Unfinished extends Error {
  constructor(words, node) { super(words); this.node = node; }
}

export function formFor(message, value) {
  form = message;
  return group(form.fields, value, true);
}

// Each widget returns [node, read]. read() gives the value, or undefined when left empty.

function group(fields, value, top = false) {
  const readers = [];
  const box = el("div", { class: top ? "fields top" : "fields" });
  for (const field of fields) {
    const [node, reader] = row(field, value?.[field.name]);
    readers.push([field.name, reader]);
    box.append(node);
  }
  return [box, () => {
    const out = {};
    for (const [name, reader] of readers) {
      const result = reader();
      if (result !== undefined) out[name] = result;
    }
    return out;
  }];
}

const empty = (value) => value === undefined || value === "" || (Array.isArray(value) && !value.length)
  || (value && typeof value === "object" && !Object.keys(value).length);

function row(field, value) {
  const title = field.name.replaceAll("_", " ");
  if (["list", "map", "group", "rules", "prose"].includes(field.widget)) {
    const [node, reader] = widget(field, value);
    const box = el("details", { class: "part", "data-field": field.name }, el("summary", {}, title + (field.required ? " (required)" : "")),
      field.help ? el("p", { class: "help" }, field.help) : null, node);
    box.open = field.required || !empty(value);
    return [box, () => { const result = reader(); return empty(result) && !field.required ? undefined : result; }];
  }
  const id = `field-${++count}`;
  const [node, reader] = widget(field, value);
  node.id = id;
  node.dataset.field = field.name;
  if (field.help) node.setAttribute("aria-describedby", `${id}-help`);
  if (field.required) node.setAttribute("aria-required", "true");
  return [el("div", { class: "entry" }, el("label", { for: id }, title + (field.required ? " (required)" : "")),
    node, field.help ? el("small", { class: "help", id: `${id}-help` }, field.help) : null), reader];
}

function widget(field, value) {
  switch (field.widget) {
    case "group": {
      const short = value !== undefined && (typeof value !== "object" || value === null);
      const main = field.fields.find((f) => f.required) || field.fields[0];
      return group(field.fields, short ? { [main.name]: value } : value);
    }
    case "list": return list(field, value ?? []);
    case "map": return map(field, value ?? {});
    case "rules": return rules(field, value ?? []);
    case "prose": return prose(value);
    case "flag": {
      const node = el("input", { type: "checkbox" });
      node.checked = value ?? field.default ?? false;
      return [node, () => (node.checked === (field.default ?? false) ? undefined : node.checked)];
    }
    case "choice": {
      const node = el("select", {}, el("option", { value: "" }, "—"), ...field.choices.map((c) => el("option", {}, String(c))));
      node.value = value ?? "";
      return [node, () => node.value || undefined];
    }
    case "number": {
      const node = el("input", { type: "number", min: field.minimum ?? null, max: field.maximum ?? null, step: field.whole ? null : "any" });
      node.value = value ?? "";
      return [node, () => (node.value === "" ? undefined : Number(node.value))];
    }
    case "long": return textArea(value);
    case "any": {
      const node = el("input", { type: "text", spellcheck: "false" });
      node.value = value === undefined ? "" : JSON.stringify(value);
      return [node, () => { try { return node.value ? JSON.parse(node.value) : undefined; } catch { return node.value; } }];
    }
    default: {
      const node = el("input", { type: "text", list: field.ref ? refs(field.ref) : null });
      node.value = value ?? "";
      return [node, () => node.value || undefined];
    }
  }
}

function textArea(value) {
  const node = el("textarea", { rows: Math.min(8, 2 + Math.floor((value || "").length / 60)) });
  node.value = value ?? "";
  return [node, () => node.value || undefined];
}

function refs(type) {
  const id = `refs-${type}`;
  if (!$(id)) document.body.append(el("datalist", { id }));
  $(id).replaceChildren(...(form.refs[type] || []).map((ref) => el("option", { value: ref })));
  return id;
}

const said = (field) => (field.name || field.ref || "list").replaceAll("_", " ");

function removable(node, onRemove, label) {
  const button = el("button", { type: "button", class: "remove", "aria-label": `Remove ${label}` }, "Remove");
  const box = el("div", { class: "member" }, node, button);
  button.addEventListener("click", () => { onRemove(); box.remove(); });
  return box;
}

function list(field, value) {
  const readers = new Set(), members = el("div", {});
  if (!Array.isArray(value)) value = [value];  // One member may be written without a list.
  const add = (item) => {
    const [node, reader] = widget(field.item, item);
    if (!node.children.length) node.setAttribute("aria-label", `${field.name} item`);
    readers.add(reader);
    members.append(removable(node, () => readers.delete(reader), `this one of the ${said(field)}`));
    return node;
  };
  value.forEach(add);
  const more = el("button", { type: "button", "aria-label": `Add to ${said(field)}` }, "Add");
  more.addEventListener("click", () => { const node = add(undefined); (node.querySelector?.("input,textarea,select") || node).focus(); });
  return [el("div", {}, members, more), () => [...readers].map((r) => r()).filter((v) => v !== undefined)];
}

function map(field, value) {
  const readers = new Set(), members = el("div", {});
  const add = (name, item) => {
    const label = el("input", { type: "text", "aria-label": `${field.name} name`, class: "map-key",
      list: field.key_ref ? refs(field.key_ref) : null, placeholder: "name" });
    label.value = name;
    const [node, reader] = widget(field.item, item);
    if (!node.children.length) node.setAttribute("aria-label", `${field.name} value`);
    const both = () => {
      const key = label.value.trim(), given = reader();
      if (!key && given !== undefined && !empty(given)) {
        throw new Unfinished(`One of the ${field.name.replaceAll("_", " ")} has no name. Name it, or remove it.`, label);
      }
      return [key, given, label];
    };
    readers.add(both);
    members.append(removable(el("div", { class: "pair" }, label, node), () => readers.delete(both), `this one of the ${said(field)}`));
    return label;
  };
  Object.entries(value).forEach(([name, item]) => add(name, item));
  const more = el("button", { type: "button", "aria-label": `Add to ${said(field)}` }, "Add");
  more.addEventListener("click", () => add("", undefined).focus());
  return [el("div", {}, members, more), () => {
    const out = {};
    for (const [key, given, label] of [...readers].map((r) => r())) {
      if (!key || given === undefined) continue;
      if (Object.hasOwn(out, key)) {
        throw new Unfinished(`Two of the ${field.name.replaceAll("_", " ")} are called ${key}. Rename one, or remove it.`, label);
      }
      out[key] = given;
    }
    return out;
  }];
}

function rules(field, value) {
  const table = form.rules[field.ref], readers = new Set(), members = el("div", {});
  const items = Array.isArray(value) ? value : [value];
  const add = (item) => {
    const [name, params] = typeof item === "string" ? [item, {}] : Object.entries(item || {})[0] || [table[0].name, {}];
    const choose = el("select", { "aria-label": field.ref }, ...table.map((r) => el("option", {}, r.name)));
    choose.value = name;
    const help = el("small", { class: "help" }), inner = el("div", {});
    let reader = () => ({});
    const fill = (values) => {
      const rule = table.find((r) => r.name === choose.value), fields = rule?.fields || [];
      help.textContent = rule?.help || "";
      const plain = values !== null && typeof values === "object" && !Array.isArray(values);
      const known = plain && Object.keys(values).every((k) => fields.some((f) => f.name === k));
      const [node, r] = group(fields, known ? values : fields.length ? { [fields[0].name]: values } : {});
      reader = r;
      inner.replaceChildren(node);
    };
    choose.addEventListener("change", () => fill({}));
    fill(params ?? {});
    const whole = () => ({ [choose.value]: reader() });
    readers.add(whole);
    members.append(removable(el("div", { class: "rule" }, choose, help, inner), () => readers.delete(whole), `this ${field.ref}`));
    return choose;
  };
  items.forEach(add);
  const more = el("button", { type: "button" }, `Add ${field.ref}`);
  more.addEventListener("click", () => add(undefined).focus());
  return [el("div", {}, members, more), () => [...readers].map((r) => r())];
}

function prose(value) {
  if (value === undefined || typeof value === "string") {
    const [node, reader] = textArea(value);
    node.setAttribute("aria-label", "Text");
    const more = el("button", { type: "button" }, "Add a passage with conditions");
    const box = el("div", {}, node, more);
    let current = reader;
    more.addEventListener("click", () => {
      const [passages, r] = passageList([reader(), { when: [], text: "" }].filter(Boolean));
      current = r;
      box.replaceChildren(passages);
    });
    return [box, () => current()];
  }
  return passageList(Array.isArray(value) ? value : [value]);
}

function passageList(value) {
  const fields = [{ name: "text", widget: "long" }, { name: "when", widget: "rules", ref: "condition", help: "Shown only when these hold." }];
  const [node, reader] = list({ name: "passage", item: { widget: "group", fields } }, value.map((v) => (typeof v === "string" ? { text: v } : v)));
  return [node, () => reader().filter((p) => p.text || p.when).map((p) => {
    if (!p.text) throw new Unfinished("A passage has conditions but no text. Write some, or remove it.", node.querySelector("textarea"));
    return p.when ? p : p.text;
  })];
}
