"use strict";
let imported,
  activeName = "";
const draftKey = "generator-draft-v1";
async function jsonApi(path, body, method = body ? "POST" : "GET") {
  const r = await fetch("/api/" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (r.status === 413) throw Error("文件超过 4 MiB");
  if (r.status === 404 && path.startsWith("runtime"))
    throw Error("请在同级目录安装 mcp-client");
  const result = await r.json();
  if (!result.ok) throw Error(result.error);
  return result;
}
function action(id, fn, target = "status") {
  $(id).onclick = async () => {
    $(id).disabled = true;
    try {
      await fn();
    } catch (e) {
      if (target === "status") {
        if ($("library").open) $("libraryNote").textContent = e.message;
        else setStatus(e.message, true);
      } else $(target).textContent = e.message;
    } finally {
      $(id).disabled = false;
    }
  };
}
function draft() {
  if (!$("cache").checked) return;
  try {
    const data = { name: activeName, spec: specification() };
    const raw = JSON.stringify(data);
    if (
      /password|authorization|api[-_]?key|token|secret|cookie|"(?:env)"\s*:\s*\{[^}]+/i.test(
        raw,
      )
    ) {
      localStorage.removeItem(draftKey);
      $("draft").textContent = "含敏感字段，已暂停草稿缓存";
      return;
    }
    localStorage.setItem(draftKey, raw);
    $("draft").textContent = "已在本机缓存草稿";
  } catch {
    $("draft").textContent = "草稿缓存不可用";
  }
}
function loadSpec(spec, name = "") {
  activeName = name;
  for (const key of ["name", "package", "transport", "host", "port"])
    $(key).value = spec[key];
  $("desc").value = spec.description;
  state.tools = spec.tools;
  state.selected = state.tools.length ? 0 : -1;
  toggleHttp();
  render();
  draft();
  $("library").close();
  dismissRail();
}
function path(name) {
  return "projects?name=" + encodeURIComponent(name);
}
async function versions() {
  const name = $("project").value;
  const rows = name ? (await jsonApi(path(name))).versions : [];
  $("open").disabled = !rows.length;
  $("delete").disabled = !name;
  $("libraryNote").textContent =
    $("project").options.length === 1
      ? "点击工具栏的「保存」创建第一个版本。"
      : "";
  $("versions").replaceChildren(
    ...rows.map(
      ([id, date]) => new Option("#" + id + " · " + date + " UTC", id),
    ),
  );
}
async function projects() {
  const { names } = await jsonApi("projects");
  $("project").replaceChildren(
    new Option("选择已保存项目", ""),
    ...names.map((n) => new Option(n, n)),
  );
  $("project").value = activeName;
  await versions();
}
async function save(copy) {
  const name =
    copy || !activeName
      ? prompt("另存为项目", $("name").value)?.trim()
      : activeName;
  if (!name) return;
  if (
    name !== activeName &&
    [...$("project").options].some((o) => o.value === name) &&
    !confirm("已有同名项目，追加新版本？")
  )
    return;
  const result = await jsonApi(path(name), specification());
  activeName = name;
  draft();
  await projects();
  $("library").close();
  dismissRail();
  setStatus(name + " 已保存 #" + result.version);
}
$("project").onchange = versions;
action("save", () => save(false));
action("copy", () => save(true));
action("open", async () => {
  const name = $("project").value;
  if (!name || !confirm("用所选版本替换当前编辑内容？")) return;
  loadSpec(
    (await jsonApi(path(name) + "&version=" + $("versions").value)).spec,
    name,
  );
});
action("delete", async () => {
  const name = $("project").value;
  if (!name || !confirm("删除 " + name + " 的全部版本？")) return;
  await jsonApi(path(name), undefined, "DELETE");
  if (activeName === name) activeName = "";
  draft();
  await projects();
});
$("importBtn").onclick = () => $("importer").showModal();
function invalidate() {
  $("apply").disabled = true;
  $("choices").replaceChildren();
  $("warnings").textContent = "";
}
$("file").onchange = async () => {
  invalidate();
  if ($("file").files.length)
    $("source").value = await $("file").files[0].text();
};
$("source").oninput = $("base").oninput = invalidate;
action(
  "parse",
  async () => {
    invalidate();
    const { spec, warnings } = await jsonApi("import", {
      text: $("source").value,
      base: $("base").value.trim(),
    });
    imported = spec;
    $("warnings").textContent = warnings.join("\n");
    for (const t of spec.tools) {
      const label = document.createElement("label"),
        box = document.createElement("input");
      box.type = "checkbox";
      box.checked = true;
      label.append(
        box,
        t.name +
          " · " +
          (t.config.method || t.handler) +
          " " +
          (t.config.url || t.description),
      );
      $("choices").append(label);
    }
    $("apply").disabled = false;
  },
  "warnings",
);
$("all").onclick = () => {
  const boxes = [...$("choices").querySelectorAll("input")];
  const value = boxes.some((b) => !b.checked);
  boxes.forEach((b) => (b.checked = value));
};
$("apply").onclick = () => {
  const tools = imported.tools.filter(
    (_, i) => $("choices").children[i].firstChild.checked,
  );
  if (!tools.length) return;
  loadSpec({ ...imported, tools });
  $("importer").close();
  $("source").value = "";
  $("file").value = "";
  invalidate();
  projects();
};
$("debugBtn").onclick = () => $("runtime").showModal();
$("runtime").oncancel = (e) => {
  e.preventDefault();
  $("stop").click();
};
action(
  "start",
  async () => {
    $("stop").disabled = true;
    $("runtimeInfo").textContent = "正在连接…";
    try {
      await jsonApi("runtime?env=" + $("env").value, specification());
      $("client").src = "/debug";
      $("client").hidden = false;
      $("runtimeInfo").textContent =
        $("env").value +
        " · 仅模板与 HTTP · 15 分钟后停止 · 调用会发送真实请求";
    } finally {
      $("stop").disabled = false;
    }
  },
  "runtimeInfo",
);
action(
  "stop",
  async () => {
    if (!$("client").hidden) await jsonApi("runtime", { stop: true });
    $("client").hidden = true;
    $("client").src = "about:blank";
    $("runtime").close();
  },
  "runtimeInfo",
);
for (const event of ["change", "input", "click"])
  document
    .querySelector("main")
    .addEventListener(event, () => setTimeout(draft, 0));
$("exampleBtn").addEventListener("click", () => {
  activeName = "";
  draft();
  projects();
});
$("cache").onchange = () => {
  if ($("cache").checked) draft();
  else {
    localStorage.removeItem(draftKey);
    $("draft").textContent = "已清除浏览器草稿";
  }
};
try {
  const data = JSON.parse(localStorage.getItem(draftKey));
  $("cache").checked = Boolean(data);
  if (data) loadSpec(data.spec, data.name);
} catch {
  setStatus("草稿无效", true);
}
projects().catch((e) => setStatus(e.message, true));
const movie = $("replay").querySelector("video");
function playEdition(version) {
  const latest = version === 3;
  $("latestDemo").classList.toggle("link", latest);
  $("previousDemo").classList.toggle("link", !latest);
  const chapters = latest
    ? [
        [0, "生成器"],
        [15, "客户端"],
        [30, "小屏与深色模式"],
      ]
    : [
        [3, "导入接口"],
        [16, "填写参数"],
        [27, "重跑用例"],
      ];
  $("chapters").replaceChildren(
    ...chapters.map(([time, title]) => {
      const btn = document.createElement("button");
      btn.textContent = title;
      btn.onclick = () => {
        movie.currentTime = time;
        movie.play();
      };
      return btn;
    }),
  );
  movie.src = "/static/demo-0" + version + ".mp4";
  movie.play().catch(() => {});
}
$("latestDemo").onclick = () => playEdition(3);
$("previousDemo").onclick = () => playEdition(2);
$("replayBtn").onclick = () => {
  $("replay").showModal();
  playEdition(3);
};
$("replay").onclose = () => movie.pause();
