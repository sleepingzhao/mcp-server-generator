"use strict";
let activeName = "";
const draftKey = "generator-draft-v1";
async function jsonApi(path, body, method = body ? "POST" : "GET") {
  const r = await fetch("/api/" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (r.status === 413) throw Error("文件超过 4 MiB");
  if (r.status === 404 && path.startsWith("runtime"))
    throw Error("请使用同级的新版 mcp-client，或安装配套 Client 包后重启");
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
  clearOverrides();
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
setupImport();
installFinder(() => [
  ...state.tools.map((t, i) => ({
    label: t.name,
    keywords: t.description,
    detail: "工具",
    kind: t.handler,
    run: () => selectTool(i),
  })),
  ...[
    "#openClient",
    "#importBtn",
    "#syncMode",
    "#envBtn",
    ...(state.selected >= 0 ? ["#duplicateTool"] : []),
    "#addToolBtn",
    "#previewBtn",
    "#debugBtn",
    "[data-dialog=library]",
    "[data-dialog=settings]",
    "#replayBtn",
  ].map((selector) => {
    const b = document.querySelector(selector);
    return {
      label: b.title || b.textContent.trim(),
      detail: "操作",
      kind: b.dataset.i || "refresh",
      run: () => b.click(),
    };
  }),
]);
// Keep the iframe mounted when returning to the editor. No reload, no
// resubmission and no persistence of tool inputs to browser storage.
const suite = $("suiteClient");
const workspace = $("clientWorkspace");
function showClient() {
  suite.contentWindow.postMessage(
    { type: "client-show", theme: document.documentElement.dataset.theme },
    location.origin,
  );
  suite.focus();
}
suite.onload = () => {
  if (workspace.open && suite.hasAttribute("src")) showClient();
};
action("openClient", async () => {
  dismissRail();
  if (!suite.hasAttribute("src")) {
    if (!(await jsonApi("integration")).available) {
      $("clientHelp").showModal();
      return;
    }
    suite.src = "/client/";
    workspace.showModal();
  } else {
    workspace.showModal();
    showClient();
  }
});
window.addEventListener("message", (e) => {
  if (e.origin !== location.origin || e.source !== suite.contentWindow) return;
  if (e.data?.type === "client-back") workspace.close();
  if (e.data?.type === "client-count" && Number.isInteger(e.data.count)) {
    const count = $("clientCount");
    count.hidden = e.data.count < 1;
    count.textContent = e.data.count > 0 ? e.data.count + " 在线" : "";
  }
  if (
    e.data?.type === "client-theme" &&
    ["light", "dark"].includes(e.data.theme)
  ) {
    applyTheme(e.data.theme);
    localStorage.setItem("mcp_generator_theme", e.data.theme);
  }
});
let runtimeProject;
$("debugBtn").onclick = () => $("runtime").showModal();
$("resume").onclick = () => {
  $("debugBtn").click();
  $("start").click();
};
$("endEdit").onclick = () => {
  $("debugBtn").click();
  $("stop").click();
};
window.addEventListener("message", (e) => {
  if (
    e.origin !== location.origin ||
    e.source !== $("client").contentWindow ||
    e.data?.type !== "mcp-edit" ||
    !$("runtime").open ||
    $("start").disabled ||
    $("stop").disabled
  )
    return;
  const index = state.tools.findIndex((t) => t.name === e.data.tool);
  if (index === -1) return;
  $("runtime").close();
  $("repair").hidden = false;
  selectTool(index);
  if (e.data.field === "variables") {
    $("envBtn").click();
    return;
  }
  const field = [
    "headers",
    "response_path",
    "sql",
    "proxy",
    "polling",
  ].includes(e.data.field)
    ? e.data.field
    : "url";
  const input =
    $("cfg-" + field) ||
    $("cfg-url") ||
    document.querySelector("#config textarea");
  document.querySelector('[data-config-field="' + field + '"]')?.click();
  if (
    field === "response_path" &&
    input?.id === "cfg-response_path" &&
    typeof e.data.path === "string" &&
    e.data.path.startsWith("$")
  ) {
    input.value = (input.value.trim() || "$") + e.data.path.slice(1);
    input.dispatchEvent(new Event("input", { bubbles: true }));
  }
  input?.focus();
  input?.scrollIntoView({ block: "center" });
});
$("runtime").oncancel = (e) => {
  e.preventDefault();
  $("stop").click();
};
action(
  "start",
  async () => {
    $("runtime").setAttribute("data-explicit-close", "");
    $("stop").disabled = true;
    $("runtimeInfo").textContent = "正在连接…";
    try {
      const spec = specification();
      const project = JSON.stringify([
        activeName,
        spec.name,
        spec.package,
        $("env").value,
      ]);
      const frame = $("client");
      frame.inert = true;
      $("env").disabled = true;
      await jsonApi("runtime?env=" + $("env").value, {
        ...spec,
        runtimeValues: runtimeValues($("env").value),
      });
      frame.dataset.env = $("env").value;
      if (project === runtimeProject && frame.contentWindow.reloadRuntime) {
        await frame.contentWindow.reloadRuntime();
      } else frame.src = "/debug";
      runtimeProject = project;
      $("repair").hidden = true;
      $("start").textContent = "重新启动";
      $("client").hidden = false;
      $("runtimeInfo").textContent =
        $("env").value +
        " · 模板、HTTP、只读 SQL 和 MCP 代理 · 15 分钟后停止 · 调用会发送真实请求";
    } finally {
      $("client").inert = false;
      $("runtime").toggleAttribute("data-explicit-close", !$("client").hidden);
      $("env").disabled = false;
      $("stop").disabled = false;
    }
  },
  "runtimeInfo",
);
action(
  "stop",
  async () => {
    $("start").disabled = true;
    try {
      if (!$("client").hidden) await jsonApi("runtime", { stop: true });
      runtimeProject = null;
      $("repair").hidden = true;
      $("start").textContent = "启动并连接";
      $("client").hidden = true;
      $("client").src = "about:blank";
      $("runtime").removeAttribute("data-explicit-close");
      $("runtime").close();
    } finally {
      $("start").disabled = false;
    }
  },
  "runtimeInfo",
);
for (const event of ["change", "input", "click"])
  document
    .querySelector("main")
    .addEventListener(event, () => setTimeout(draft, 0));
$("exampleBtn").addEventListener("click", () => {
  clearOverrides();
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
  const startup = document.body.dataset.project;
  const data = startup ? null : JSON.parse(localStorage.getItem(draftKey));
  $("cache").checked = Boolean(data);
  if (startup) {
    delete document.body.dataset.project;
    loadSpec(JSON.parse(startup));
    setStatus("已载入项目快照 · 编辑不会改写原文件");
  }
  if (data) loadSpec(data.spec, data.name);
} catch {
  setStatus("草稿无效", true);
}
projects().catch((e) => setStatus(e.message, true));
const movie = $("replay").querySelector("video");
const editions = {
  6.2: [
    "latestDemo",
    [
      [0, "新旧对比"],
      [7, "生成服务"],
      [14, "调用工具"],
      [23, "图形编辑"],
      [34, "导出与验证"],
    ],
  ],
  6.1: [
    "asyncDemo",
    [
      [0, "新旧对比"],
      [4, "配置轮询"],
      [13, "后台执行"],
      [26, "取回与取消"],
      [35, "失败定位"],
    ],
  ],
  5.4: [
    "proxyDemo",
    [
      [0, "新增入口"],
      [4, "接入服务"],
      [14, "处理重名"],
      [23, "联调查询"],
      [33, "导出配置"],
    ],
  ],
  5.3: [
    "sqlDemo",
    [
      [0, "新增处理器"],
      [4, "连接与查表"],
      [10, "参数与脱敏"],
      [17, "查询与导出"],
      [31, "项目依赖"],
    ],
  ],
  5.2: [
    "controlsDemo",
    [
      [0, "刷新与主题"],
      [8, "下拉菜单"],
      [16, "文件导入"],
      [26, "环境变量"],
      [32, "单独显示值"],
    ],
  ],
  5.1: [
    "workspaceDemo",
    [
      [0, "打开 Client"],
      [12, "切换工作区"],
      [22, "连接隔离"],
      [32, "独立使用"],
    ],
  ],
  5: [
    "efficiencyDemo",
    [
      [0, "复制与同步"],
      [16, "环境变量"],
      [22, "处理响应"],
      [35, "独立客户端"],
    ],
  ],
  4: [
    "debugDemo",
    [
      [0, "多标签"],
      [12.5, "查看响应"],
      [23, "修复请求"],
    ],
  ],
  3: [
    "uiDemo",
    [
      [0, "生成器"],
      [15, "客户端"],
      [30, "小屏与深色模式"],
    ],
  ],
  2: [
    "previousDemo",
    [
      [3, "导入接口"],
      [16, "填写参数"],
      [27, "重跑用例"],
    ],
  ],
};
function playEdition(version) {
  for (const [id] of Object.values(editions))
    $(id).classList.toggle("link", id === editions[version][0]);
  const chapters = editions[version][1];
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
for (const [version, [id]] of Object.entries(editions))
  $(id).onclick = () => playEdition(Number(version));
$("replayBtn").onclick = () => {
  $("replay").showModal();
  playEdition(6.2);
};
$("replay").onclose = () => movie.pause();
