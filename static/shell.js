// Small monochrome symbols shared by the two standalone web apps.
const symbols = {
  proxy: "M4 5h5v5H4zM15 14h5v5h-5zM9 7h5q3 0 3 3v4M15 17H9q-3 0-3-3v-4",
  sql: "M4 6a8 3 0 1 0 16 0A8 3 0 1 0 4 6M4 6v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0",
  cube: "M12 2 3 7v10l9 5 9-5V7L12 2Zm-9 5 9 5 9-5M12 12v10M7.5 4.5l9 5",
  terminal: "M4 6l6 6-6 6m8 0h8",
  panel: "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2ZM9 4v16",
  plus: "M12 5v14M5 12h14",
  right: "m9 6 6 6-6 6",
  down: "m6 9 6 6 6-6",
  close: "m6 6 12 12M18 6 6 18",
  upload: "M12 16V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4",
  history: "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l4 2",
  sliders:
    "M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm7 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  play: "M6 4.9q0-1.6 1.5-.8l12 7q1.6.9 0 1.8l-12 7q-1.5.8-1.5-.8z",
  folder:
    "M2 7V6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7ZM2 10h20",
  static:
    "M9 3Q5 3 5 7v2q0 3-3 3 3 0 3 3v2q0 4 4 4M15 3q4 0 4 4v2q0 3 3 3-3 0-3 3v2q0 4-4 4",
  http: "M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0ZM2.5 12h19M12 2.5c-6 5-6 14 0 19 6-5 6-14 0-19Z",
  command: "M3 5h18v14H3zM7 9l3 3-3 3m5 0h4",
  moon: "M20.7 14A9 9 0 0 1 10 3.3 9 9 0 1 0 20.7 14Z",
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4M19 5l-1.4 1.4M5 19l1.4-1.4M19 19l-1.4-1.4",
  film: "M3 5h18v14H3zM10 9l5 3-5 3z",
  copy: "M9 8h10q2 0 2 2v9q0 2-2 2H9q-2 0-2-2v-9q0-2 2-2ZM16 5V4q0-1-1-1H5Q3 3 3 5v10q0 1 1 1",
  edit: "m4 15 12-12q1-1 2 0l3 3q1 1 0 2L9 20l-6 1zM14 5l5 5",
  server: "M3 4h18v6H3zM3 14h18v6H3zM6 7h1m-1 10h1",
  cases: "M4 4h16v16H4zM8 12l3 3 6-6",
  signal: "M2 12h5l3-8 4 16 3-8h5",
  info: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 11v6m0-10v.4",
  refresh: "M20 10A8 8 0 1 0 19 17M20 4v6h-6",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7",
  layers: "m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5",
  save: "M4 4h13l3 3v13H4zM8 4v6h8V4M8 20v-6h8v6",
  eye: "M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Zm13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
  eyeOff:
    "M3 3l18 18M9.8 5.2A12 12 0 0 1 12 5c6.4 0 10 7 10 7a18 18 0 0 1-3 3.9M6 7a18 18 0 0 0-4 5s3.6 7 10 7c1.9 0 3.4-.5 4.8-1.2M10 10a3 3 0 0 0 4 4",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6",
};
function icon(key) {
  return (
    '<svg aria-hidden="true" class="ico" viewBox="0 0 24 24"><path d="' +
    symbols[key] +
    '"/></svg>'
  );
}
function decorate(root = document) {
  root.querySelectorAll("[data-i]").forEach((node) => {
    if (!node.querySelector(".ico"))
      node.insertAdjacentHTML("afterbegin", icon(node.dataset.i));
  });
}
function themeButton(button, theme) {
  button.innerHTML =
    icon(theme === "dark" ? "sun" : "moon") +
    (theme === "dark" ? "浅色模式" : "深色模式");
}
function smallScreen() {
  return matchMedia("(max-width: 760px)").matches;
}
function toggleRail(open) {
  const key = smallScreen() ? "drawer" : "compact";
  document.body.classList.toggle(
    key,
    open ?? !document.body.classList.contains(key),
  );
  document
    .querySelectorAll(".railToggle")
    .forEach((b) =>
      b.setAttribute(
        "aria-expanded",
        smallScreen()
          ? document.body.classList.contains("drawer")
          : !document.body.classList.contains("compact"),
      ),
    );
  document.querySelector(".rail").inert = smallScreen()
    ? !document.body.classList.contains("drawer")
    : document.body.classList.contains("compact");
}
function dismissRail() {
  if (smallScreen()) toggleRail(false);
}
function handleSize() {
  document.body.classList.remove("drawer", "compact");
  toggleRail(false);
}
matchMedia("(max-width: 760px)").addEventListener("change", handleSize);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !document.querySelector("dialog[open]"))
    dismissRail();
});
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-dialog]");
  if (t) document.getElementById(t.dataset.dialog).showModal();
  if (e.target.closest("[data-close]")) e.target.closest("dialog").close();
});
function tintJSON(raw) {
  const safe = raw
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
  return safe.replace(
    /"(?:\\.|[^"\\])*"(?=\s*:)|"(?:\\.|[^"\\])*"|\b(?:true|false|null|-?\d+(?:\.\d+)?)\b/g,
    (v, idx, s) => {
      const cls = v.startsWith('"')
        ? /^\s*:/.test(s.slice(idx + v.length))
          ? "key"
          : "value"
        : "number";
      return '<span class="' + cls + '">' + v + "</span>";
    },
  );
}
decorate();
handleSize();

// Both standalone apps use the same keyboard and pointer interactions.
function installFinder(items) {
  const trigger = document.querySelector(".finder-trigger");
  if (/Mac|iPhone|iPad/.test(navigator.platform))
    trigger.querySelector("kbd").textContent = "⌘K";
  const dialog = document.createElement("dialog");
  dialog.className = "finder";
  dialog.setAttribute("aria-label", "快速查找");
  dialog.innerHTML =
    "<div>" +
    icon("search") +
    '<input type="search" autofocus placeholder="查找工具或操作…" aria-label="快速查找"><button class="icon" aria-label="关闭">' +
    icon("close") +
    "</button></div><section></section>";
  document.body.append(dialog);
  const input = dialog.querySelector("input"),
    list = dialog.querySelector("section");
  let selected;
  function highlight(i) {
    const n = list.children.length;
    if (!n) return;
    list.children[selected]?.classList.remove("active");
    selected = (i + n) % n;
    list.children[selected].classList.add("active");
    list.children[selected].scrollIntoView({ block: "nearest" });
  }
  function render() {
    list.replaceChildren();
    const query = input.value.trim().toLowerCase();
    for (const { label, kind, detail, run, keywords = "" } of items()) {
      if (![label, detail, keywords].join(" ").toLowerCase().includes(query))
        continue;
      const b = document.createElement("button"),
        small = document.createElement("small");
      small.textContent = detail;
      b.innerHTML = icon(kind);
      b.append(label, small);
      b.onclick = () => {
        dialog.close();
        dismissRail();
        run();
      };
      list.append(b);
    }
    if (!list.children.length) list.textContent = "没有匹配项";
    highlight(0);
  }
  trigger.onclick = () => {
    dismissRail();
    input.value = "";
    dialog.showModal();
    render();
    input.focus();
  };
  dialog.querySelector("button").onclick = () => dialog.close();
  input.oninput = render;
  input.onkeydown = (e) => {
    if (e.isComposing) return;
    if (e.key === "Enter") {
      e.preventDefault();
      list.children[selected]?.click();
    } else if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      highlight(selected + (e.key === "ArrowDown" ? 1 : -1));
    }
  };
  document.addEventListener("keydown", (e) => {
    if (
      !(e.metaKey || e.ctrlKey) ||
      e.key.toLowerCase() !== "k" ||
      e.isComposing
    )
      return;
    e.preventDefault();
    if (dialog.open) input.select();
    else if (!document.querySelector("dialog[open]")) trigger.click();
  });
}

// A backdrop click must start and finish outside the same dialog. Dragging
// across its edge, scrolling or dismissing a picker must not discard input.
const editedDialogs = new WeakSet();
function markEdited(event) {
  const dialog = event.target.closest("dialog[data-protect-edits]");
  if (dialog) editedDialogs.add(dialog);
}
document.addEventListener("input", markEdited);
document.addEventListener("change", markEdited);
document.addEventListener("close", (e) => editedDialogs.delete(e.target), true);
function backdrop(event) {
  const d = event.target;
  if (!(d instanceof HTMLDialogElement) || !d.open || event.button !== 0)
    return null;
  const rect = d.getBoundingClientRect();
  return event.clientX < rect.left ||
    event.clientX >= rect.right ||
    event.clientY < rect.top ||
    event.clientY >= rect.bottom
    ? d
    : null;
}
let pressedBackdrop;
document.addEventListener("pointerdown", (e) => {
  const d = backdrop(e);
  pressedBackdrop = null;
  if (
    d &&
    CSS.supports("selector(select:open)") &&
    d.querySelector("select:open")
  )
    return;
  pressedBackdrop = d;
});
document.addEventListener("pointercancel", () => (pressedBackdrop = null));
document.addEventListener("click", (e) => {
  const d = pressedBackdrop;
  pressedBackdrop = null;
  if (!d || d !== backdrop(e) || d.hasAttribute("data-explicit-close")) return;
  if (
    editedDialogs.has(d) ||
    d.matches('[aria-busy="true"]') ||
    d.querySelector('[aria-busy="true"]')
  )
    return;
  if (d.requestClose) d.requestClose();
  else d.close();
});

// Reveal only the value typed into this input. Never request a host secret.
function secretField(input, key) {
  const wrap = document.createElement("div");
  wrap.className = "secretField";
  input.type = "password";
  input.autocomplete = "new-password";
  input.spellcheck = false;
  input.setAttribute("autocapitalize", "off");
  input.setAttribute("autocorrect", "off");
  const toggle = document.createElement("button");
  toggle.className = "icon";
  toggle.type = "button";
  toggle.setAttribute("aria-controls", input.id);
  function reveal(visible) {
    input.type = visible ? "text" : "password";
    toggle.title = (visible ? "隐藏 " : "显示 ") + key;
    toggle.setAttribute("aria-label", toggle.title);
    toggle.innerHTML = icon(visible ? "eyeOff" : "eye");
  }
  function update() {
    toggle.disabled = !input.value;
    if (toggle.disabled && input.type === "text") reveal(false);
  }
  toggle.onclick = () => reveal(input.type === "password");
  input.addEventListener("mask-value", () => reveal(false));
  input.addEventListener("input", update);
  reveal(false);
  update();
  wrap.append(input, toggle);
  return wrap;
}

function maskTemporaryValues() {
  document
    .querySelectorAll('.secretField input[type="text"]')
    .forEach((input) => {
      input.dispatchEvent(new Event("mask-value"));
    });
}
window.addEventListener("blur", maskTemporaryValues);
window.addEventListener("pagehide", maskTemporaryValues);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) maskTemporaryValues();
});

const cliGuide = document.getElementById("cliGuide");
const cliNote = cliGuide.querySelector('[role="status"]');
const cliHint = cliNote.textContent;
cliGuide.addEventListener("close", () => {
  cliNote.textContent = cliHint;
});
cliGuide.querySelectorAll(".cliLines button").forEach((button) => {
  button.onclick = async () => {
    const code = button.previousElementSibling;
    try {
      await navigator.clipboard.writeText(code.innerText);
      cliNote.textContent =
        "已复制" + code.previousElementSibling.textContent + "命令";
    } catch {
      const selection = window.getSelection();
      selection.selectAllChildren(code);
      cliNote.textContent = "已选中命令，请手动复制";
    }
  };
});
