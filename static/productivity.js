"use strict";

function node(tag, text, cls) {
  const el = document.createElement(tag);
  if (text != null) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}

// Values live separately from the project and are discarded on project changes.
const overrides = new Map();
function clearOverrides() {
  overrides.clear();
  $("varList").replaceChildren();
}
function references(invalid) {
  const vars = new Map();
  for (const t of specification().tools) {
    if (t.handler === "command") continue;
    if (t.handler === "sql") {
      const key = t.config.source;
      if (!vars.has(key)) vars.set(key, new Set());
      vars.get(key).add(t.name);
      continue;
    }
    const config = JSON.stringify(t.config);
    if (invalid && config.includes("${ENV}")) invalid.push(t.name);
    for (const [, key] of config.matchAll(/\$\{ENV:([A-Za-z_]\w*)\}/g)) {
      if (!vars.has(key)) vars.set(key, new Set());
      vars.get(key).add(t.name);
    }
  }
  return vars;
}
function runtimeValues(profile) {
  const values = overrides.get(profile);
  return Object.fromEntries(
    [...references().keys()]
      .filter((key) => values?.get(key))
      .map((key) => [key, values.get(key)]),
  );
}
function showVariables(profile) {
  $("env").value = profile;
  for (const b of $("profiles").children)
    b.setAttribute("aria-pressed", String(b.dataset.env === profile));
  const list = $("varList");
  list.replaceChildren();
  const invalid = [];
  const vars = references(invalid);
  if (invalid.length)
    list.append(
      node(
        "p",
        invalid.join("、") +
          " 中的 ${ENV} 缺少变量名，请改为 ${ENV:API_BASE} 这样的写法。",
        "err-text",
      ),
    );
  $("envFallback").textContent = "MCP_" + profile + "_API_BASE";
  if (!$("variables").open) $("envGuide").open = !vars.size || !!invalid.length;
  if (!overrides.has(profile)) overrides.set(profile, new Map());
  const values = overrides.get(profile);
  for (const [key, tools] of vars) {
    const row = node("div", null, "varRow"),
      label = node("label", key),
      input = node("input");
    label.htmlFor = input.id = "env-var-" + key;
    input.maxLength = 16384;
    input.value = values.get(key) || "";
    input.placeholder = "留空读取 MCP_" + profile + "_" + key;
    input.setAttribute("aria-label", key);
    input.oninput = () => {
      if (input.value) values.set(key, input.value);
      else values.delete(key);
    };
    const names = [...tools].join("、");
    const usage = node("small", names);
    usage.title = names;
    row.append(label, usage, secretField(input, key));
    list.append(row);
  }
  $("clearValues").hidden = !vars.size;
  if (!$("variables").open) $("variables").showModal();
}
$("copyExample").onclick = async () => {
  const code = $("urlExample");
  try {
    await navigator.clipboard.writeText(code.textContent);
    $("copyExample").innerHTML = icon("cases");
    setTimeout(() => ($("copyExample").innerHTML = icon("copy")), 1400);
  } catch {
    window.getSelection().selectAllChildren(code);
  }
};
$("envBtn").onclick = () => showVariables($("env").value);
$("variables").onclose = () => $("varList").replaceChildren();
for (const b of $("profiles").children)
  b.onclick = () => showVariables(b.dataset.env);
$("clearValues").onclick = () => {
  overrides.delete($("env").value);
  showVariables($("env").value);
};

const fieldNames = {
  handler: "处理器",
  upstream: "上游工具",
  transport: "传输方式",
  token: "凭据变量",
  input_schema: "输入结构",
  output_schema: "输出结构",
  sql: "SQL 查询",
  engine: "数据库类型",
  source: "数据源",
  mask: "脱敏字段",
  limit: "最大行数",
  params: "输入参数",
  description: "描述",
  responses: "响应定义",
  url: "URL",
  method: "请求方法",
  headers: "Headers",
  query: "Query",
  body: "Body",
  response: "响应模板",
  response_mode: "解析方式",
  params_mode: "参数位置",
  response_path: "响应路径",
  response_limit: "返回条数",
  response_fields: "保留字段",
  polling: "异步任务",
  timeout: "超时",
};
const states = {
  add: "新增",
  change: "变更",
  replace: "处理器变更",
  same: "未变化",
  local: "仅本地",
};
function fieldName(path) {
  const key = path.split(".").at(-1);
  return fieldNames[key] || key;
}

function setupImport() {
  let sync = false,
    spec,
    entries = [],
    revision = 0;
  function invalidate() {
    revision++;
    entries = [];
    spec = null;
    $("importer").classList.remove("comparing");
    $("apply").disabled = true;
    $("choices").replaceChildren();
    $("planSummary").textContent = $("warnings").textContent = "";
  }
  function open(mode) {
    sync = mode;
    invalidate();
    $("replaceMode").setAttribute("aria-pressed", String(!sync));
    $("syncMode").setAttribute("aria-pressed", String(sync));
    $("importNote").textContent = sync
      ? "按工具名比较。只新增或更新选中项，保留项目设置和仅本地工具。"
      : "导入会替换编辑区。请先保存修改，并用环境变量替换明文凭据。";
    $("importer").classList.remove("comparing");
    $("apply").textContent = sync ? "应用变更" : "导入选中项";
    if (!$("importer").open) $("importer").showModal();
  }
  $("importBtn").onclick = $("replaceMode").onclick = () => open(false);
  $("syncMode").onclick = () => open(true);
  const drop = $("fileDrop");
  function fileLabel(name = "") {
    $("fileName").textContent = name || "或拖入 JSON、YAML、TXT 文件";
    $("fileName").title = name;
    $("removeFile").hidden = !name;
    $("chooseLabel").textContent = name ? "更换文件" : "选择文件";
  }
  async function readFile(file) {
    if (!file) return;
    invalidate();
    const ticket = revision;
    if (file.size > 4 * 1024 * 1024) {
      $("warnings").textContent = "文件超过 4 MiB，请选择更小的文件。";
      return;
    }
    try {
      const text = await file.text();
      if (revision !== ticket) return;
      $("source").value = text;
      fileLabel(file.name);
      $("source").dispatchEvent(new Event("change", { bubbles: true }));
    } catch {
      if (revision === ticket)
        $("warnings").textContent = "无法读取文件，请重新选择或粘贴内容。";
    }
  }
  $("chooseFile").onclick = () => $("file").click();
  $("file").onchange = (e) => {
    const file = e.target.files[0];
    e.target.value = ""; // Allow picking the same file again after editing it.
    readFile(file);
  };
  $("removeFile").onclick = () => {
    $("source").value = "";
    fileLabel();
    invalidate();
    $("chooseFile").focus();
  };
  drop.ondragover = (e) => {
    if (!e.dataTransfer.types.includes("Files")) return;
    e.preventDefault();
    drop.classList.add("dragging");
  };
  drop.ondragleave = (e) => {
    if (!drop.contains(e.relatedTarget)) drop.classList.remove("dragging");
  };
  drop.ondrop = (e) => {
    e.preventDefault();
    drop.classList.remove("dragging");
    if (e.dataTransfer.files.length !== 1) {
      $("warnings").textContent = "请一次拖入一个文件。";
      return;
    }
    readFile(e.dataTransfer.files[0]);
  };
  $("source").oninput = () => {
    fileLabel();
    invalidate();
  };
  $("base").oninput = invalidate;
  const update = () => {
    $("apply").disabled = !entries.some(
      (r) => r.box.checked || r.box.indeterminate,
    );
  };
  function row(record, tool) {
    const { kind, name, fields = [] } = record;
    const wrap = node("div", null, "syncRow"),
      box = node("input"),
      label = node("label");
    box.type = "checkbox";
    box.checked = !sync || kind === "add";
    box.disabled = ["same", "local"].includes(kind);
    box.setAttribute("aria-label", name);
    label.append(box, node("strong", name));
    if (sync) label.append(node("span", states[kind], "state " + kind));
    else
      label.append(
        node("span", tool.config.method || tool.handler),
        node("span", tool.config.url || tool.description, "muted"),
      );
    wrap.append(label);
    const checks = [];
    if (fields.length) {
      const choices = node("div", null, "fieldChoices");
      for (const field of fields) {
        const option = node("label"),
          input = node("input");
        input.type = "checkbox";
        input.value = field;
        input.onchange = () => {
          box.checked = checks.every((c) => c.checked);
          box.indeterminate = !box.checked && checks.some((c) => c.checked);
          update();
        };
        option.append(input, fieldName(field));
        choices.append(option);
        checks.push(input);
      }
      wrap.append(choices);
    }
    if (record.changes?.length) {
      const diff = node("details", null, "fieldDiff");
      diff.append(node("summary", "查看差异"));
      for (const { field, before, after } of record.changes) {
        const line = node("div");
        line.append(
          node("strong", fieldName(field)),
          node(
            "span",
            before === after
              ? "内容有变化，已省略具体值"
              : before + " → " + after,
          ),
        );
        diff.append(line);
      }
      wrap.append(diff);
    }
    box.onchange = () => {
      for (const check of checks) check.checked = box.checked;
      update();
    };
    entries.push({ kind, name, tool, box, checks });
    $("choices").append(wrap);
  }
  action(
    "parse",
    async () => {
      invalidate();
      const ticket = revision;
      const result = await jsonApi("import", {
        text: $("source").value,
        base: $("base").value.trim(),
        ...(sync ? { current: specification() } : {}),
      });
      if (ticket !== revision) return;
      spec = result.spec;
      $("importer").classList.toggle("comparing", sync);
      $("warnings").textContent = result.warnings.join("\n");
      const byName = new Map(spec.tools.map((t) => [t.name, t]));
      const rows = result.plan || spec.tools;
      for (const record of rows) row(record, byName.get(record.name));
      if (sync)
        $("planSummary").textContent = Object.entries(states)
          .map(([kind, title]) => {
            const count = rows.filter((r) => r.kind === kind).length;
            return count ? title + " " + count : "";
          })
          .filter(Boolean)
          .join("　·　");
      update();
    },
    "warnings",
  );
  $("all").onclick = () => {
    const items = entries.filter((r) => !r.box.disabled);
    const value = items.some((r) => !r.box.checked);
    for (const { box } of items) {
      box.checked = value;
      box.indeterminate = false;
      box.onchange();
    }
  };
  action(
    "apply",
    async () => {
      const selected = entries.filter(
        (r) => r.box.checked || r.box.indeterminate,
      );
      if (!selected.length || !spec) return;
      if (!sync) loadSpec({ ...spec, tools: selected.map((r) => r.tool) });
      else {
        const tools = specification().tools;
        const original = tools[state.selected]?.name;
        if (
          selected.some((r) => r.kind === "replace") &&
          !confirm("处理器类型已变化，选中的工具将整体替换。继续吗？")
        )
          return;
        for (const { kind, name, tool, checks } of selected) {
          const index = tools.findIndex((t) => t.name === name);
          if (kind === "add") tools.push(tool);
          else if (kind === "replace") tools[index] = tool;
          else
            for (const input of checks) {
              if (!input.checked) continue;
              const [key, sub] = input.value.split(".");
              if (sub) tools[index][key][sub] = tool[key][sub];
              else tools[index][key] = tool[key];
            }
        }
        if (tools.length > 500)
          throw Error("合并后超过 500 个工具，请减少选中项");
        state.tools = tools;
        state.selected = Math.max(
          0,
          tools.findIndex((t) => t.name === original),
        );
        // A new endpoint or mapping must never silently receive existing temporary values.
        const changedConfig = selected.some(
          (r) =>
            r.kind !== "change" ||
            r.checks.some((c) => c.checked && c.value.startsWith("config.")),
        );
        const cleared =
          changedConfig && [...overrides.values()].some((v) => v.size);
        if (changedConfig) clearOverrides();
        render();
        draft();
        setStatus(
          "已同步 " +
            selected.length +
            " 个工具" +
            (cleared ? "，请重新填写临时变量" : "，保存后生成新版本"),
        );
      }
      $("importer").close();
      $("source").value = "";
      fileLabel();
      invalidate();
      projects();
    },
    "warnings",
  );
}
