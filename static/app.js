"use strict";
const state = { tools: [], selected: -1, files: {} };
const $ = (id) => document.getElementById(id);
const escapeHtml = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
function defaultConfig(handler) {
  if (handler === "sql") {
    const existing = state.tools.find((t) => t.handler === "sql")?.config;
    return {
      engine: existing?.engine || "sqlite",
      source: existing?.source || "MAIN_DB",
      sql: "SELECT 1 AS ok",
      limit: 100,
      timeout: 10,
      mask: "",
    };
  }
  if (handler === "http")
    return {
      method: "GET",
      url: "https://api.example.com/items/{id}",
      headers: {},
      query: {},
      body: {},
      params_mode: "auto",
      response_mode: "auto",
      timeout: 30,
    };
  if (handler === "command")
    return {
      executable: "echo",
      args: ["{text}"],
      cwd: "",
      env: {},
      stdin: "",
      timeout: 30,
      allowed_exit_codes: [0],
    };
  return { response: { ok: true } };
}
function freshTool() {
  return {
    name: "new_tool",
    description: "",
    handler: "static",
    params: [],
    config: defaultConfig("static"),
  };
}
function addTool(tool = freshTool()) {
  state.tools.push(tool);
  state.selected = state.tools.length - 1;
  render();
}
function removeTool() {
  if (state.selected < 0) return;
  state.tools.splice(state.selected, 1);
  state.selected = Math.min(state.selected, state.tools.length - 1);
  render();
}
function selectTool(index) {
  state.selected = index;
  render();
  dismissRail();
  document.querySelector(".scroll").scrollTop = 0;
}
function render() {
  $("projectName").textContent = $("name").value;
  renderToolList();
  renderEditor();
}
function renderToolList() {
  const root = $("tools");
  root.replaceChildren();
  $("count").textContent = state.tools.length;
  state.tools.forEach((tool, i) => {
    const b = document.createElement("button");
    b.className =
      "tool " + tool.handler + (i === state.selected ? " active" : "");
    b.innerHTML =
      icon(tool.handler) +
      "<span>" +
      escapeHtml(tool.name || "未命名") +
      "</span>";
    b.title = tool.description;
    b.onclick = () => selectTool(i);
    root.append(b);
  });
}
function renderEditor() {
  const t = state.tools[state.selected];
  $("noTool").hidden = !!t;
  $("editor").hidden = !t;
  if (!t) return;
  $("toolName").textContent = $("tn").value = t.name;
  $("toolDesc").textContent = $("td").value = t.description;
  $("handler").value = t.handler;
  $("glyph").innerHTML = icon(t.handler);
  $("configTitle").textContent = {
    static: "响应模板",
    http: "HTTP 请求",
    command: "本地命令",
    sql: "数据库查询",
    proxy: "上游 MCP 服务",
  }[t.handler];
  $("copyCode").hidden = t.handler !== "static";
  renderParams();
  renderConfig();
}
function renderParams() {
  const root = $("params"),
    tool = state.tools[state.selected],
    locked = tool.handler === "proxy",
    params = locked ? proxyParams(tool.config.input_schema) : tool.params;
  $("addParamBtn").hidden = locked;
  root.innerHTML = params.length
    ? '<div class="columns param"><span>名称</span><span>类型</span><span>描述</span><span>要求</span></div>'
    : '<div class="empty">此工具无需输入参数</div>';
  params.forEach((p, i) => {
    const b = document.createElement("button");
    b.className = "param";
    b.innerHTML =
      "<b>" +
      escapeHtml(p.name) +
      "</b><code>" +
      escapeHtml(p.type) +
      "</code><span>" +
      escapeHtml(p.description || "—") +
      "</span><small>" +
      (p.required ? "必填" : "可选") +
      "</small>" +
      icon("right");
    if (locked) {
      b.lastElementChild.remove();
      b.disabled = true;
    } else b.onclick = () => editParam(i);
    root.append(b);
  });
}
function editParam(index) {
  const params = state.tools[state.selected].params;
  const p = params[index];
  $("paramTitle").textContent = p ? "编辑参数" : "添加参数";
  $("paramDelete").hidden = !p;
  $("paramName").value = p?.name || "";
  $("paramName").setCustomValidity("");
  $("paramType").value = p?.type || "string";
  $("paramDesc").value = p?.description || "";
  $("paramRequired").checked = p?.required ?? true;
  $("model").hidden = !p?.schema;
  $("model").open = false;
  $("model").querySelector("pre").textContent =
    JSON.stringify(p?.schema, null, 2) || "";
  $("paramName").oninput = () => $("paramName").setCustomValidity("");
  $("paramForm").onsubmit = (e) => {
    e.preventDefault();
    const name = $("paramName").value;
    if (params.some((q) => q !== p && q.name === name)) {
      $("paramName").setCustomValidity("参数名称重复");
      $("paramName").reportValidity();
      return;
    }
    const type = $("paramType").value;
    if (
      p?.schema &&
      type !== p.type &&
      !confirm("更改类型将清除这个参数的嵌套模型，继续吗？")
    )
      return;
    params[index] = {
      ...(type === p?.type ? p : {}),
      name,
      type,
      description: $("paramDesc").value,
      required: $("paramRequired").checked,
    };
    done();
  };
  function done() {
    $("parameter").close();
    renderParams();
    draft();
  }
  $("paramDelete").onclick = () => {
    params.splice(index, 1);
    done();
  };
  $("parameter").showModal();
  $("paramName").focus();
}
function template(root, cfg, sql = false) {
  const editor = document.createElement("div");
  editor.className = "template";
  editor.innerHTML =
    '<pre aria-hidden="true"></pre><div class="lines" aria-hidden="true"></div><textarea rows="5" spellcheck="false" aria-label="响应 JSON 或文本" wrap="off"></textarea>';
  const input = editor.lastChild,
    mirror = editor.firstChild,
    lines = editor.children[1];
  if (sql) {
    input.id = "cfg-sql";
    input.setAttribute("aria-label", "SQL 查询");
    input.rows = 6;
  }
  input.value = sql
    ? cfg.sql
    : (cfg.responseText ?? JSON.stringify(cfg.response, null, 2) ?? "{}");
  function sync() {
    mirror.scrollTop = input.scrollTop;
    mirror.scrollLeft = input.scrollLeft;
    lines.scrollTop = input.scrollTop;
  }
  function paint() {
    mirror.innerHTML =
      (sql ? tintSQL(input.value) : tintJSON(input.value)) + "\n";
    lines.textContent =
      input.value
        .split("\n")
        .map((_, i) => i + 1)
        .join("\n") + "\n";
    sync();
  }
  paint();
  input.oninput = () => {
    if (sql) cfg.sql = input.value;
    else cfg.responseText = input.value;
    paint();
  };
  input.onscroll = sync;
  root.append(editor);
  $("copyCode").onclick = async () => {
    try {
      await navigator.clipboard.writeText(input.value);
      setStatus("已复制模板");
    } catch {
      input.select();
      setStatus("请使用系统复制快捷键");
    }
  };
}
function sections(root, sets) {
  const nav = document.createElement("div");
  nav.className = "config-tabs";
  root.append(nav);
  const tabs = sets.map(([title, ...fields]) => {
    const pane = document.createElement("div");
    pane.className = "pane";
    const b = document.createElement("button");
    b.textContent = title;
    b.dataset.configField =
      fields[0].querySelector("[id^=cfg-]")?.id.slice(4) || "";
    b.onclick = () =>
      tabs.forEach(([btn, el]) => {
        el.hidden = b !== btn;
        btn.classList.toggle("active", b === btn);
      });
    pane.append(...fields);
    root.append(pane);
    nav.append(b);
    return [b, pane];
  });
  tabs[0][1].hidden = false;
  tabs[0][0].classList.add("active");
  tabs.slice(1).forEach(([, el]) => (el.hidden = true));
}
function addTextField(root, label, key, value, rows = 0) {
  const field = document.createElement("div");
  field.className = "field";
  const lab = document.createElement("label");
  lab.textContent = label;
  const input = rows
    ? document.createElement("textarea")
    : document.createElement("input");
  if (rows) input.rows = rows;
  input.value = value;
  input.addEventListener("input", () => {
    state.tools[state.selected].config[key] = input.value;
  });
  lab.htmlFor = input.id = "cfg-" + key;
  field.append(lab, input);
  root.appendChild(field);
}
function addSelectField(root, label, key, options, value) {
  const field = document.createElement("div");
  field.className = "field";
  const lab = document.createElement("label"),
    select = document.createElement("select");
  lab.textContent = label;
  options.forEach((item) => select.add(new Option(item[1], item[0])));
  select.value = value;
  select.addEventListener(
    "change",
    () => (state.tools[state.selected].config[key] = select.value),
  );
  lab.htmlFor = select.id = "cfg-" + key;
  field.append(lab, select);
  root.appendChild(field);
}
function renderConfig(catalog = []) {
  const tool = state.tools[state.selected],
    config = tool.config || (tool.config = defaultConfig(tool.handler)),
    root = $("config");
  root.replaceChildren();
  if (tool.handler === "proxy") return renderProxy(root, tool);
  if (tool.handler === "sql") {
    renderSQL(root, tool, catalog);
    return;
  }
  const hint = document.createElement("p");
  hint.className = "tiny";
  hint.innerHTML =
    "输入参数用 <code>{参数名}</code>，环境变量用 <code>${ENV:API_BASE}</code>。保留 ENV，替换 API_BASE。";
  root.append(hint);
  if (tool.handler === "static") {
    template(root, config);
    return;
  }
  if (tool.handler === "http") {
    Object.assign(config, {
      method: config.method || "GET",
      url: config.url || "https://api.example.com/items/{id}",
      headers: config.headers ?? {},
      query: config.query ?? {},
      body: config.body ?? {},
      params_mode: config.params_mode || "auto",
      response_mode: config.response_mode || "auto",
      timeout: config.timeout || 30,
    });
    const row = document.createElement("div");
    row.className = "row";
    addSelectField(
      row,
      "Method",
      "method",
      [
        ["GET", "GET"],
        ["POST", "POST"],
        ["PUT", "PUT"],
        ["PATCH", "PATCH"],
        ["DELETE", "DELETE"],
      ],
      config.method,
    );
    addTextField(row, "URL", "url", config.url);
    root.appendChild(row);
    const modes = document.createElement("div");
    modes.className = "row";
    addSelectField(
      modes,
      "未引用参数放到",
      "params_mode",
      [
        ["auto", "自动：GET→Query，其余→Body"],
        ["query", "Query"],
        ["body", "JSON Body"],
        ["none", "忽略"],
      ],
      config.params_mode,
    );
    addSelectField(
      modes,
      "响应解析",
      "response_mode",
      [
        ["auto", "自动 JSON/文本"],
        ["json", "必须为 JSON"],
        ["text", "始终文本"],
      ],
      config.response_mode,
    );
    root.appendChild(modes);
    addTextField(
      root,
      "Query JSON",
      "query",
      typeof config.query === "string"
        ? config.query
        : JSON.stringify(config.query, null, 2),
      3,
    );
    addTextField(
      root,
      "Headers JSON",
      "headers",
      typeof config.headers === "string"
        ? config.headers
        : JSON.stringify(config.headers, null, 2),
      3,
    );
    addTextField(
      root,
      "Body JSON",
      "body",
      typeof config.body === "string"
        ? config.body
        : JSON.stringify(config.body, null, 2),
      4,
    );
    addTextField(root, "超时秒（1-300）", "timeout", config.timeout);
    row.classList.add("request");
    const [, , opts, query, headers, body, timeout] = root.children;
    const output = document.createElement("div");
    addTextField(
      output,
      "响应路径 · $ 为完整结果，$.data 为响应正文",
      "response_path",
      config.response_path || "$",
    );
    addTextField(
      output,
      "保留字段 · 用英文逗号分隔，留空保留全部",
      "response_fields",
      Array.isArray(config.response_fields)
        ? config.response_fields.join(", ")
        : config.response_fields || "",
    );
    addTextField(
      output,
      "数组最多返回条数 · 0 为不限制",
      "response_limit",
      config.response_limit || 0,
    );
    sections(root, [
      ["Query", query],
      ["Headers", headers],
      ["Body", body],
      ["响应处理", output],
      ["异步任务", pollingEditor(config)],
      ["高级选项", opts, timeout],
    ]);
    return;
  }
  Object.assign(config, {
    executable: config.executable || "echo",
    args: config.args ?? ["{text}"],
    cwd: config.cwd || "",
    env: config.env ?? {},
    stdin: config.stdin || "",
    timeout: config.timeout || 30,
    allowed_exit_codes: config.allowed_exit_codes ?? [0],
  });
  const row = document.createElement("div");
  row.className = "row";
  addTextField(row, "Executable", "executable", config.executable);
  addTextField(row, "工作目录（可空）", "cwd", config.cwd);
  root.appendChild(row);
  addTextField(
    root,
    "参数 JSON 数组（不经过 shell）",
    "args",
    typeof config.args === "string"
      ? config.args
      : JSON.stringify(config.args, null, 2),
    4,
  );
  addTextField(
    root,
    "环境变量 JSON",
    "env",
    typeof config.env === "string"
      ? config.env
      : JSON.stringify(config.env, null, 2),
    3,
  );
  addTextField(root, "stdin 模板（可空）", "stdin", config.stdin, 3);
  const tail = document.createElement("div");
  tail.className = "row";
  addTextField(tail, "超时秒（1-600）", "timeout", config.timeout);
  addTextField(
    tail,
    "允许的退出码 JSON",
    "allowed_exit_codes",
    typeof config.allowed_exit_codes === "string"
      ? config.allowed_exit_codes
      : JSON.stringify(config.allowed_exit_codes),
  );
  root.appendChild(tail);
  const [, , args, env, stdin] = root.children;
  sections(root, [
    ["命令参数", args],
    ["环境变量", env],
    ["标准输入", stdin],
    ["高级选项", tail],
  ]);
}
function specification() {
  return {
    name: $("name").value,
    package: $("package").value,
    description: $("desc").value,
    transport: $("transport").value,
    host: $("host").value,
    port: Number($("port").value),
    tools: state.tools.map((tool) => {
      const copy = structuredClone(tool);
      if (copy.handler === "static" && copy.config.responseText !== undefined) {
        try {
          copy.config.response = JSON.parse(copy.config.responseText);
        } catch {
          copy.config.response = copy.config.responseText;
        }
        delete copy.config.responseText;
      }
      return copy;
    }),
  };
}
let toast;
function setStatus(text, error = false) {
  const el = $("status");
  el.hidden = false;
  el.textContent = text;
  el.className = error ? "error" : "";
  clearTimeout(toast);
  toast = setTimeout(() => (el.hidden = true), error ? 6000 : 2400);
}
async function request(path) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(specification()),
  });
  if (!response.ok) {
    const data = await response.json();
    throw new Error(data.error || "请求失败");
  }
  return response;
}
async function preview() {
  try {
    setStatus("生成中…");
    const data = await (await request("/api/preview")).json();
    state.files = data.files;
    $("status").hidden = true;
    $("preview").showModal();
    showFile(Object.keys(state.files)[0]);
  } catch (error) {
    setStatus(error.message, true);
  }
}
function showFile(name) {
  const tabs = $("tabs");
  tabs.replaceChildren();
  Object.keys(state.files).forEach((file) => {
    const button = document.createElement("button");
    button.textContent = file;
    button.className = file === name ? "active" : "";
    button.addEventListener("click", () => showFile(file));
    tabs.appendChild(button);
  });
  $("code").textContent = state.files[name];
}
function downloadFile(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
$("downloadSpec").onclick = () => {
  const name = "server-spec.json";
  downloadFile(
    new Blob([state.files[name]], { type: "application/json" }),
    name,
  );
};
async function downloadZip() {
  try {
    setStatus("打包中…");
    const response = await request("/api/download");
    downloadFile(await response.blob(), "mcp-server.zip");
    setStatus("下载完成");
  } catch (error) {
    setStatus(error.message, true);
  }
}
function toggleHttp() {
  $("http").hidden = $("transport").value !== "streamable-http";
}
function applyTheme(theme) {
  const next = theme === "light" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  themeButton($("themeBtn"), next);
  $("themeBtn").setAttribute("aria-pressed", String(next === "light"));
}
function toggleTheme() {
  const next =
    document.documentElement.dataset.theme === "light" ? "dark" : "light";
  localStorage.setItem("mcp_generator_theme", next);
  applyTheme(next);
}
function loadExample() {
  state.tools = [
    {
      name: "greet",
      description: "向用户问好",
      handler: "static",
      params: [
        {
          name: "name",
          type: "string",
          description: "用户名称",
          required: true,
        },
      ],
      config: { response: { message: "Hello, {name}!" } },
    },
    {
      name: "get_post",
      description: "读取公开文章 API",
      handler: "http",
      params: [
        { name: "id", type: "integer", description: "文章 ID", required: true },
      ],
      config: {
        method: "GET",
        url: "https://jsonplaceholder.typicode.com/posts/{id}",
        headers: {},
        body: {},
      },
    },
    {
      name: "echo_text",
      description: "调用本地 echo",
      handler: "command",
      params: [
        { name: "text", type: "string", description: "文字", required: true },
      ],
      config: { executable: "echo", args: ["{text}"], timeout: 10 },
    },
  ];
  state.selected = 0;
  render();
}
$("themeBtn").addEventListener("click", toggleTheme);
$("exampleBtn").addEventListener("click", loadExample);
$("previewBtn").addEventListener("click", preview);
$("downloadBtn").addEventListener("click", downloadZip);
let adding = false,
  pendingCopy;
function editTool(create, copy) {
  pendingCopy = copy;
  adding = create;
  let n = 1,
    t = create ? copy || freshTool() : state.tools[state.selected];
  if (create)
    while (state.tools.some((x) => x.name === t.name))
      t.name = "new_tool_" + ++n;
  $("metaTitle").textContent = copy
    ? "复制工具"
    : create
      ? "添加工具"
      : "编辑工具";
  $("tn").value = t.name;
  $("tn").setCustomValidity("");
  $("td").value = t.description;
  $("handler").value = t.handler;
  $("handler").disabled = t.handler === "proxy";
  $("removeToolBtn").hidden = create;
  $("metadata").showModal();
  $("tn").select();
}
$("duplicateTool").onclick = () => {
  const copy = structuredClone(state.tools[state.selected]);
  let suffix = "_copy",
    number = 1;
  const base = copy.name;
  while (
    state.tools.some(
      (t) => t.name === base.slice(0, 64 - suffix.length) + suffix,
    )
  )
    suffix = "_copy_" + ++number;
  copy.name = base.slice(0, 64 - suffix.length) + suffix;
  delete copy.function_name;
  editTool(true, copy);
};
$("addToolBtn").onclick = () => editTool(true);
$("editTool").onclick = () => editTool(false);
$("removeToolBtn").onclick = () => {
  if (confirm("删除这个工具及参数？")) {
    removeTool();
    $("metadata").close();
    draft();
  }
};
$("tn").oninput = () => $("tn").setCustomValidity("");
$("toolForm").onsubmit = (e) => {
  e.preventDefault();
  const t = adding ? pendingCopy || freshTool() : state.tools[state.selected];
  const name = $("tn").value.trim();
  if (state.tools.some((x) => x !== t && x.name === name)) {
    $("tn").setCustomValidity("已有同名工具");
    $("tn").reportValidity();
    return;
  }
  if (t.handler !== $("handler").value) {
    if (!adding && !confirm("更换处理器会重置当前处理器配置，继续吗？")) return;
    t.config = defaultConfig($("handler").value);
    t.handler = $("handler").value;
  }
  if (t.name !== name) delete t.function_name;
  t.name = name;
  t.description = $("td").value;
  if (adding) addTool(t);
  else render();
  $("metadata").close();
  dismissRail();
  draft();
};
$("addParamBtn").onclick = () =>
  editParam(state.tools[state.selected].params.length);
$("transport").onchange = toggleHttp;
$("settings").onclose = () => {
  render();
  draft();
};
$("exampleBtn").addEventListener(
  "click",
  (e) => {
    if (!confirm("使用示例替换当前工具列表？")) e.stopImmediatePropagation();
    else dismissRail();
  },
  true,
);
applyTheme(initialTheme);
toggleHttp();
loadExample();
