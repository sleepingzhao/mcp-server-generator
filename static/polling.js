"use strict";

function pollingEditor(config) {
  const root = node("div", null, "pollSettings");
  const toggle = node("input");
  toggle.type = "checkbox";
  toggle.id = "cfg-polling";
  toggle.checked = !!config.polling;
  const label = node("label", null, "check");
  label.append(toggle, document.createTextNode("提交后轮询任务结果"));
  const note = node(
    "p",
    "适用于返回任务 ID 的接口。普通接口保持关闭。",
    "tiny",
  );
  const form = node("div", null, "pollFields");
  const data = config.polling || {
    poll_path: "/jobs/{task_id}",
    id_path: "$.task_id",
    status_path: "$.status",
    progress_path: "",
    interval: 2,
    deadline: 300,
    success: "succeeded,completed,success,done",
    failure: "failed,error,canceled,cancelled",
    cancel_path: "",
  };
  function field(key, text, example) {
    const control = node("div"),
      lab = node("label", text),
      input = node("input");
    lab.htmlFor = input.id = "poll-" + key;
    input.placeholder = example || "";
    input.value = data[key] ?? "";
    input.oninput = () => {
      data[key] = input.value;
    };
    control.append(lab, input);
    return control;
  }
  function row(...items) {
    const div = node("div", null, "row");
    div.append(...items);
    return div;
  }
  const more = node("details");
  more.append(
    node("summary", "终态与取消请求"),
    field("success", "成功状态 · 英文逗号分隔"),
    field("failure", "失败状态 · 英文逗号分隔"),
    field(
      "cancel_path",
      "取消路径 · 可选，取消或超时时尝试 DELETE",
      "/jobs/{task_id}",
    ),
  );
  form.append(
    field("poll_path", "查询路径 · 同一服务，使用 GET"),
    row(
      field("id_path", "提交响应中的任务 ID"),
      field("status_path", "查询响应中的状态"),
    ),
    row(
      field("progress_path", "进度 · 可选，0–100", "$.progress"),
      field("interval", "间隔秒数 · 1–60"),
      field("deadline", "总超时秒数 · 1–3600"),
    ),
    node(
      "p",
      "上面的字段路径从 JSON 正文开始。成功后，按「响应处理」提取最后一次查询结果。",
      "tiny",
    ),
    more,
  );
  form.hidden = !toggle.checked;
  toggle.onchange = () => {
    form.hidden = !toggle.checked;
    config.polling = toggle.checked ? data : null;
    draft();
  };
  root.append(label, note, form);
  return root;
}
