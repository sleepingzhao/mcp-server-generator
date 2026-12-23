"use strict";

document.getElementById("proxyBtn").onclick = () => openUpstream();

function proxyParams(schema) {
  return Object.entries(schema.properties || {}).map(([name, p]) => ({
    name,
    type: p.type || p.$ref?.split("/").at(-1) || "JSON",
    description: p.description || "",
    required: schema.required?.includes(name),
  }));
}

function renderProxy(root, tool) {
  const cfg = tool.config;
  const line = node("div", null, "bar proxyLine");
  const manage = node("button", "管理服务", "link");
  manage.id = "cfg-proxy";
  manage.onclick = () => openUpstream(cfg);
  line.append(
    node("strong", cfg.source),
    node("code", cfg.upstream),
    node("span", cfg.transport === "sse" ? "SSE" : "Streamable HTTP", "muted"),
    manage,
  );
  const text = node("p", cfg.url + " · " + cfg.timeout + " 秒", "tiny");
  const schemas = node("details");
  schemas.append(node("summary", "查看上游参数定义"));
  const pre = node("pre", null, "proxySchema");
  pre.innerHTML = tintJSON(JSON.stringify(cfg.input_schema, null, 2));
  schemas.append(pre);
  root.append(line, text, schemas);
}

function openUpstream(previous) {
  const dialog = $("upstream"),
    source = $("upSource"),
    url = $("upURL"),
    transport = $("upTransport"),
    token = $("upToken"),
    timeout = $("upTimeout"),
    note = $("upNote"),
    apply = $("upApply"),
    read = $("upDiscover"),
    list = $("upList"),
    search = $("upSearch"),
    profile = $("env").value;
  const existing = state.tools.filter(
    (t) => t.handler === "proxy" && t.config.source === previous?.source,
  );
  const localValues = new Map(overrides.get(profile));
  let revision = 0,
    rows = [];
  $("upTitle").textContent = previous ? "管理 MCP 服务" : "接入 MCP 服务";
  source.value = previous?.source || "";
  source.disabled = !!previous;
  url.value = previous?.url || "";
  transport.value = previous?.transport || "streamable_http";
  timeout.value = previous?.timeout ?? 15;
  token.value = previous?.token?.slice(6, -1) || "";
  $("upAdvanced").open = !!token.value;
  $("upHint").textContent =
    $("env").selectedOptions[0].textContent +
    "环境 · 仅连接可信服务。读取目录不会执行工具，地址可填 ${ENV:MCP_URL}。";
  apply.textContent = previous ? "更新服务" : "加入项目";
  const selected = () => rows.filter((r) => r.check.checked);
  function invalidate() {
    revision++;
    read.disabled = false;
    read.className = "primary";
    note.textContent = "";
    $("upPick").hidden = true;
    list.replaceChildren();
    rows = [];
  }
  function variable(text) {
    return text.match(/^\$\{ENV:([A-Za-z_]\w*)\}$/)?.[1];
  }
  function values() {
    for (const [id, key] of [
      ["upAddress", variable(url.value.trim())],
      ["upValue", token.value.trim()],
    ]) {
      const root = $(id);
      if (root.dataset.key === key) continue;
      root.dataset.key = key || "";
      root.replaceChildren();
      root.hidden = !key;
      if (!key) continue;
      const input = node("input");
      input.id = id + "Input";
      input.placeholder = "临时值 · 留空读取 MCP_" + profile + "_" + key;
      input.value = localValues.get(key) || "";
      input.oninput = () => localValues.set(key, input.value);
      root.append(secretField(input, key));
    }
  }
  function config() {
    const key = token.value.trim();
    if (key && !/^[A-Za-z_]\w*$/.test(key))
      throw Error("请填写令牌变量名，例如 ORDERS_TOKEN");
    return {
      source: source.value.trim(),
      url: url.value.trim(),
      transport: transport.value,
      timeout: Number(timeout.value),
      token: key ? "${ENV:" + key + "}" : "",
    };
  }
  function refresh() {
    const names = new Set(
      state.tools.filter((t) => !existing.includes(t)).map((t) => t.name),
    );
    let warning = "";
    for (const row of rows) {
      row.alias.hidden = !row.check.checked;
      if (!row.check.checked) continue;
      const name = row.alias.value.trim();
      if (!/^[A-Za-z][A-Za-z0-9_.-]{0,63}$/.test(name))
        warning = "检查工具名，最长 64 位";
      if (names.has(name)) warning = "工具名重复 · " + name;
      names.add(name);
    }
    const count = selected().length;
    if (names.size > 500) warning = "项目最多 500 个工具";
    $("upCount").textContent = warning || "已选择 " + count + " 项";
    apply.disabled = !!warning || !count;
  }
  function append(item, old) {
    const row = node("div", null, "proxyChoice"),
      label = node("label"),
      check = node("input"),
      copy = node("span"),
      alias = node("input");
    check.type = "checkbox";
    check.checked = !!old;
    check.disabled = !!item.error;
    check.onchange = refresh;
    copy.append(
      node("b", item.upstream),
      node("small", item.error || item.description || "无描述", "muted"),
    );
    label.append(check, copy);
    alias.value =
      old?.name || (source.value.trim() + "_" + item.upstream).slice(0, 64);
    alias.setAttribute("aria-label", item.upstream + " 对外工具名");
    alias.maxLength = 64;
    alias.oninput = refresh;
    row.append(label, alias);
    list.append(row);
    rows.push({ row, check, alias, item, old });
  }
  $("upSettings").oninput = () => {
    invalidate();
    values();
  };
  search.oninput = () => {
    const query = search.value.trim().toLowerCase();
    for (const r of rows)
      r.row.hidden = ![r.item.upstream, r.item.description, r.alias.value]
        .join(" ")
        .toLowerCase()
        .includes(query);
  };
  read.onclick = async () => {
    invalidate();
    const id = revision;
    read.disabled = true;
    try {
      const cfg = config();
      if (
        !previous &&
        state.tools.some(
          (t) => t.handler === "proxy" && t.config.source === cfg.source,
        )
      )
        throw Error("别名已使用，请在已有工具下点击「管理服务」");
      note.textContent = "正在读取…";
      const vars = Object.create(null);
      for (const key of [variable(cfg.url), variable(cfg.token)])
        if (key && localValues.has(key)) vars[key] = localValues.get(key);
      const data = await jsonApi("proxy/discover", {
        ...cfg,
        profile,
        values: vars,
      });
      if (!dialog.open || revision !== id) return;
      if (previous && data.truncated)
        throw Error(
          "目录不完整，已保留现有配置。请检查上游分页或缩小工具目录。",
        );
      note.textContent =
        data.tools.length +
        " 个工具" +
        (data.truncated ? " · 已截取" : "") +
        " · 勾选后可改名";
      read.className = "link";
      search.value = "";
      $("upPick").hidden = !data.tools.length;
      search.hidden = data.tools.length < 6;
      for (const item of data.tools) {
        const matches = existing.filter(
          (t) => t.config.upstream === item.upstream,
        );
        if (!matches.length) append(item);
        for (const t of matches) append(item, t);
      }
      refresh();
      if (rows.length) apply.scrollIntoView({ block: "nearest" });
    } catch (e) {
      if (id === revision) note.textContent = e.message;
    } finally {
      if (id === revision) read.disabled = false;
    }
  };
  apply.onclick = () => {
    const chosen = selected(),
      cfg = config();
    const removed = existing.filter((t) => !chosen.some((r) => r.old === t));
    if (
      previous &&
      !confirm(
        "更新 " +
          cfg.source +
          " 的连接和工具定义。" +
          (removed.length
            ? "下列工具将移出项目：" + removed.map((t) => t.name).join("、")
            : "") +
          "继续吗？",
      )
    )
      return;
    const tools = chosen.map(({ item, alias, old }) => ({
      handler: "proxy",
      name: alias.value.trim(),
      description: old?.description ?? item.description,
      params: [],
      config: {
        ...cfg,
        upstream: item.upstream,
        input_schema: item.input_schema,
        output_schema: item.output_schema,
      },
    }));
    for (const key of [variable(cfg.url), variable(cfg.token)]) {
      if (!key || !localValues.has(key)) continue;
      if (!overrides.has(profile)) overrides.set(profile, new Map());
      const v = localValues.get(key);
      if (v) overrides.get(profile).set(key, v);
      else overrides.get(profile).delete(key);
    }
    const first = previous
      ? state.tools.indexOf(existing[0])
      : state.tools.length;
    state.tools = state.tools.filter((t) => !existing.includes(t));
    state.tools.splice(first, 0, ...tools);
    dialog.close();
    selectTool(first);
    draft();
    setStatus(cfg.source + " · 已接入 " + tools.length + " 个工具");
  };
  dialog.onclose = () => {
    invalidate();
    for (const id of ["upAddress", "upValue"]) {
      $(id).replaceChildren();
      delete $(id).dataset.key;
    }
    localValues.clear();
    read.onclick =
      apply.onclick =
      search.oninput =
      $("upSettings").oninput =
        null;
  };
  invalidate();
  values();
  dialog.showModal();
  (previous ? url : source).focus();
}
