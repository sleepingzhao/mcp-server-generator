"use strict";
const engineLabels = {
  sqlite: "SQLite",
  mysql: "MySQL 8",
  postgresql: "PostgreSQL",
};

function tintSQL(value) {
  const tokens =
    /--[^\n]*|'(?:''|[^'])*'|:[a-z_]\w*|\b(?:select|as|from|order|limit|where|group|by|join|on|and|or|in|desc|asc|with|like|distinct|count|sum|avg|having|null|is|left|right|inner|case|when|then|else|end)\b/gi;
  let html = "",
    start = 0;
  for (const match of value.matchAll(tokens)) {
    const word = match[0],
      cls = word.startsWith("--")
        ? "muted"
        : word.startsWith(":")
          ? "key"
          : word.startsWith("'")
            ? "value"
            : "number";
    html +=
      escapeHtml(value.slice(start, match.index)) +
      "<span class='" +
      cls +
      "'>" +
      escapeHtml(word) +
      "</span>";
    start = match.index + word.length;
  }
  return html + escapeHtml(value.slice(start));
}

function renderSQL(root, tool, catalog) {
  const cfg = tool.config;
  const sources = new Map(
    state.tools
      .filter((t) => t.handler === "sql")
      .map((t) => [t.config.source, t.config.engine]),
  );
  const bar = node("div", null, "bar dbBar");
  const select = node("select");
  select.id = "dbSource";
  select.setAttribute("aria-label", "复用数据源");
  for (const [key, engine] of sources)
    select.add(new Option(key + " · " + engineLabels[engine], key));
  select.value = cfg.source;
  select.onchange = () => {
    cfg.source = select.value;
    cfg.engine = sources.get(cfg.source);
    renderConfig();
    draft();
  };
  const setup = node("button", "配置数据源", "link");
  setup.id = "dbSetup";
  setup.onclick = () => configureSource(tool);
  bar.append(select, setup);
  root.append(bar);
  template(root, cfg, true);
  const actions = node("div", null, "bar dbBar");
  const sync = node("button", "同步参数", "soft");
  sync.id = "syncParams";
  const note = node("span", "用 :参数名 绑定值，仅允许单条 SELECT。", "tiny");
  note.setAttribute("role", "status");
  sync.onclick = async () => {
    const snapshot = JSON.stringify(cfg);
    sync.disabled = true;
    try {
      const { names } = await jsonApi("sql/params", cfg);
      if (!sync.isConnected || snapshot !== JSON.stringify(cfg)) return;
      const removed = tool.params.filter((p) => !names.includes(p.name));
      if (
        removed.length &&
        !confirm(
          "移除 SQL 中未使用的参数 " +
            removed.map((p) => p.name).join("、") +
            "？",
        )
      )
        return;
      tool.params = names.map((name) => {
        const old = tool.params.find((p) => p.name === name);
        if (old) return old;
        const types = new Set(
          catalog.filter(([column]) => column === name).map(([, type]) => type),
        );
        const hint = types.size === 1 ? [...types][0] : "";
        const type = /int/i.test(hint)
          ? "integer"
          : /decimal|float|double|numeric|real/i.test(hint)
            ? "number"
            : /bool/i.test(hint)
              ? "boolean"
              : "string";
        return { name, type, required: true, description: "" };
      });
      renderParams();
      draft();
      note.textContent =
        "已同步 " + names.length + " 个参数，可在上方调整类型。";
    } catch (e) {
      note.textContent = e.message;
    } finally {
      sync.disabled = false;
    }
  };
  actions.append(sync, note);
  const options = node("details");
  options.append(node("summary", "行数、超时与脱敏"));
  const row = node("div", null, "row");
  addTextField(row, "最多返回行数 · 1–1000", "limit", cfg.limit);
  addTextField(row, "超时秒数 · 1–30", "timeout", cfg.timeout);
  options.append(row);
  addTextField(
    options,
    "脱敏字段 · 使用结果列名，以逗号分隔",
    "mask",
    cfg.mask,
  );
  root.append(actions, options);
}

function configureSource(tool) {
  const cfg = tool.config,
    modal = $("database"),
    profile = $("env").value;
  const name = $("dbName"),
    engine = $("dbEngine"),
    catalog = $("catalog"),
    message = $("dbMessage");
  name.value = cfg.source;
  engine.value = cfg.engine;
  let value,
    ticket = 0,
    tables = {},
    typed;
  function invalidate() {
    ticket++;
    tables = {};
    catalog.replaceChildren();
    message.textContent = "";
  }
  function fields() {
    invalidate();
    const key = name.value.trim();
    const existing = state.tools.find(
      (t) => t.handler === "sql" && t.config.source === key,
    );
    const example =
      engine.value === "sqlite"
        ? "/data/orders.db"
        : engine.value + "://user:password@host/orders";
    value = node("input");
    value.id = "dbValue";
    if (existing?.config.engine === engine.value)
      value.value = overrides.get(profile)?.get(key) || "";
    else if (typed !== undefined) value.value = typed;
    value.placeholder = example;
    value.oninput = () => {
      typed = value.value;
      invalidate();
    };
    $("dbInput").replaceChildren(secretField(value, key));
    $("dbLabel").textContent =
      $("env").selectedOptions[0].textContent +
      "环境 · " +
      (engine.value === "sqlite" ? "SQLite 文件绝对路径" : "只读连接地址");
    $("dbHint").textContent =
      "临时值不写入项目。留空读取 MCP_" +
      profile +
      "_" +
      key +
      "。仅连接可信数据库，使用只读账号。";
  }
  fields();
  name.oninput = () => {
    name.value = name.value.toUpperCase();
    fields();
  };
  engine.onchange = () => {
    typed = undefined;
    fields();
  };
  function current() {
    const source = name.value.trim();
    if (
      !/^[A-Z][A-Z0-9_]{0,63}$/.test(source) ||
      /^(LD_|DYLD_|PYTHON|PATH$|HOME$)/.test(source)
    )
      throw Error("使用大写字母开头的环境变量名，如 ORDERS_DB");
    if (
      state.tools.some(
        (t) =>
          t !== tool &&
          t.handler === "sql" &&
          t.config.source === source &&
          t.config.engine !== engine.value,
      )
    )
      throw Error("同名数据源已绑定其他类型，请换一个名称");
    return { source, engine: engine.value };
  }
  $("dbCheck").onclick = async () => {
    invalidate();
    const id = ticket;
    try {
      message.textContent = "正在连接…";
      const data = await jsonApi("sql/schema", {
        ...current(),
        profile,
        value: value.value,
      });
      if (id !== ticket || !modal.open) return;
      tables = data.tables;
      message.textContent =
        "连接成功 · " +
        Object.keys(tables).length +
        " 张表或视图" +
        (data.truncated ? " · 已截取" : "");
      for (const [table, columns] of Object.entries(tables)) {
        const section = node("details");
        section.append(node("summary", table + "　" + columns.length + " 列"));
        for (const [column, type] of columns) {
          const row = node("div", null, "dbColumn");
          row.append(node("code", column), node("span", type, "muted"));
          section.append(row);
        }
        catalog.append(section);
      }
    } catch (e) {
      if (ticket === id) message.textContent = e.message;
    }
  };
  $("dbApply").onclick = () => {
    try {
      const info = current(),
        key = info.source;
      const shared = state.tools.some(
        (t) => t !== tool && t.handler === "sql" && t.config.source === key,
      );
      const saved = overrides.get(profile)?.get(key) || "";
      if (
        shared &&
        saved !== value.value &&
        !confirm("此环境的其他工具也使用 " + key + "，一起更新连接地址？")
      )
        return;
      if (!overrides.has(profile)) overrides.set(profile, new Map());
      const values = overrides.get(profile);
      if (value.value) values.set(key, value.value);
      else values.delete(key);
      Object.assign(cfg, info);
      modal.close();
      draft();
      // Keep metadata in this editor only.
      renderConfig(Object.values(tables).flat());
      $("dbSource").focus();
    } catch (e) {
      message.textContent = e.message;
    }
  };
  modal.onclose = () => {
    invalidate();
    $("dbInput").replaceChildren();
    $("dbApply").onclick =
      $("dbCheck").onclick =
      name.oninput =
      engine.onchange =
        null;
  };
  modal.showModal();
}
