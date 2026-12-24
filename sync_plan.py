"""Compare normalized tools. Never infer a deletion from a partial API document."""

if __package__:
    from .validator import validate_spec
else:
    from validator import validate_spec


def _summary(tool, field):
    """Show enough to choose a change without reflecting credentials or request bodies."""
    if field == "params":
        return (
            ", ".join(
                p["name"] + " · " + p["type"] + ("*" if p["required"] else "")
                for p in tool[field]
            )[:240]
            or "无"
        )
    if field == "description":
        return tool[field][:160] or "未填写"
    if field == "handler":
        return tool[field]
    if field == "responses":
        return (
            "、".join(str(k) for k in tool[field])[:120]
            if isinstance(tool[field], dict) and tool[field]
            else "无"
        )
    key = field.split(".")[1]
    value = tool["config"][key]
    if key in {
        "source",
        "engine",
        "limit",
        "mask",
        "method",
        "timeout",
        "params_mode",
        "response_mode",
        "response_limit",
        "response_path",
        "response_fields",
    }:
        return str(value)[:160]
    if key == "url":
        return value.split("?")[0].split("#")[0][:160]
    if isinstance(value, (dict, list)):
        return f"{len(value)} 项"
    return "已配置" if value else "未配置"


def plan_sync(current, incoming):
    previous = (
        {t["name"]: t for t in validate_spec(current)["tools"]}
        if current.get("tools")
        else {}
    )
    rows = []
    for new in incoming["tools"]:
        old = previous.pop(new["name"], None)
        fields = []
        if not old:
            kind = "add"
        elif old["handler"] != new["handler"]:
            kind = "replace"
        else:
            fields = [
                k for k in ("description", "params", "responses") if old[k] != new[k]
            ]
            fields.extend(
                "config." + k
                for k, v in new["config"].items()
                if v != old["config"].get(k)
            )
            kind = "change" if fields else "same"
        changes = [
            {"field": key, "before": _summary(old, key), "after": _summary(new, key)}
            for key in (["handler"] if kind == "replace" else fields)
        ]
        rows.append(
            {"name": new["name"], "kind": kind, "fields": fields, "changes": changes}
        )
    rows.extend({"name": name, "kind": "local", "fields": []} for name in previous)
    return rows
