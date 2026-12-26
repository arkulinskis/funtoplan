"""Small DOM builder for the lists and little forms on the home pages (door list, meeting, two homes, birthday ...).

    h("div", "cls", "text", child, on=fn, aria_label="...")   an element; strings become text (never HTML)
    fill(node, *kids)                                          replace what is inside
    btn / field / inp / select / toggle / chips                the app's own controls, ready labelled
    typing(node)                                               True while somebody types inside: don't redraw over them
A click handler runs once at a time (the button is off until the server has answered).
"""
import anvil.js
from anvil.js import window


def loose(x):
    return x


def _once(node, fn):
    def go(event):
        if node.getAttribute("data-busy"):
            return
        node.setAttribute("data-busy", "1")
        try:
            fn()
        finally:
            node.removeAttribute("data-busy")
    return anvil.js.report_exceptions(go)


def h(tag, cls=None, *kids, **at):
    node = window.document.createElement(tag)
    if cls:
        node.className = cls
    if tag == "button":
        node.setAttribute("type", "button")
    for k, v in at.items():
        if k == "on":
            node.addEventListener("click", _once(node, v))
        elif k == "change":
            node.addEventListener("change", anvil.js.report_exceptions(lambda e, v=v: v()))
        elif k == "value":
            loose(node).value = v or ""
        elif v is True:
            node.setAttribute(k.replace("_", "-"), "")
        elif v is not None and v is not False:
            node.setAttribute(k.rstrip("_").replace("_", "-"), str(v))
    add(node, *kids)
    return node


def add(node, *kids):
    for k in kids:
        if k is None or k is False:
            continue
        if isinstance(k, (list, tuple)):
            add(node, *k)
        elif isinstance(k, (str, int, float)):
            node.appendChild(window.document.createTextNode(str(k)))
        else:
            node.appendChild(k)
    return node


def fill(node, *kids):
    node.textContent = ""
    return add(node, *kids)


def show(node, on):
    node.style.display = "" if on else "none"


def ic(name):
    return h("i", "ic ic-" + name, aria_hidden="true")


def btn(text, fn, cls="btn", icon=None, **at):
    return h("button", cls, ic(icon) if icon else None, text, on=fn, **at)


def face(m, size="sm"):
    return h("span", "avatar " + size, m.get("avatar") or "?", style="--c:" + (m.get("color") or "#3a7be0"), aria_hidden="true")


def inp(kind="text", value="", **at):
    if kind == "textarea":
        return h("textarea", "textarea hm-in", value=value, **at)
    return h("input", "input hm-in", type=kind, value=value, **at)


def select(options, value="", change=None, **at):
    """options: [(value, label)]"""
    node = h("select", "input hm-in hm-select", **at)
    for v, label in options:
        node.appendChild(h("option", None, label, value=v))
    node.value = value if value is not None else ""
    if change:
        node.addEventListener("change", anvil.js.report_exceptions(lambda e: change()))
    return node


def field(label, control, hint=None):
    return h("label", "field", h("span", "label", label), control, h("span", "small muted", hint) if hint else None)


def tick(label, on=False, change=None):
    box = h("input", None, type="checkbox")
    box.checked = bool(on)
    if change:
        box.addEventListener("change", anvil.js.report_exceptions(lambda e: change()))
    return h("label", "hm-tick", box, h("span", None, label)), box


def toggle(title, sub, on, fn):
    node = h("button", "toggle" + (" on" if on else ""), role="switch", aria_label=title, aria_checked="true" if on else "false", on=lambda: fn(not on))
    return h("div", "switch-row", h("div", "sp", h("div", "t", title), h("div", "s", sub) if sub else None), node)


def chips(options, value, fn, label, many=False):
    """options: [(key, label)]. many=True: value is a list. fn(key) on a click."""
    box = h("div", "chips hm-chips", role="group", aria_label=label)
    for k, text in options:
        on = (k in value) if many else (k == value)
        box.appendChild(h("button", "chip" + (" on" if on else ""), text, aria_pressed="true" if on else "false", data_key=k, on=lambda k=k: fn(k)))
    return box


def typing(node):
    el = loose(window.document.activeElement)
    return bool(el and str(el.tagName) in ("INPUT", "TEXTAREA", "SELECT") and node.contains(el) and str(el.type) != "checkbox")


def val(node):
    return str(node.value or "").strip()


def empty(emoji, *text):
    return h("div", "empty", h("span", "big", emoji, aria_hidden="true"), *text)


def focus_first(node):
    el = node.querySelector("input, select, textarea, button")
    if el:
        getattr(el, "focus")()
