"""Validate a single submit/status API pair. Paths are relative to the submit origin."""

import re
from urllib.parse import urlsplit

if __package__:
    from .response_rules import parse_path
else:
    from response_rules import parse_path


def polling_options(raw):
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("异步任务配置无效")
    out = {}
    for field, default in (
        ("id_path", "$.task_id"),
        ("status_path", "$.status"),
        ("progress_path", ""),
    ):
        path = raw.get(field, default)
        if field != "progress_path" or path != "":
            parse_path(path)
        out[field] = path
    for key in ("poll_path", "cancel_path"):
        path = raw.get(key, "")
        if key == "cancel_path" and path == "":
            out[key] = ""
            continue
        if (
            not isinstance(path, str)
            or len(path) > 2048
            or not path.startswith("/")
            or path.startswith("//")
            or "\\" in path
            or "#" in path
            or path.count("{task_id}") != 1
            or any(c.isspace() for c in path)
            or re.search(r"[{}]", path.replace("{task_id}", ""))
            or urlsplit(path).netloc
        ):
            raise ValueError(
                "查询和取消地址需为同源路径，包含一个 {task_id}，例如 /jobs/{task_id}"
            )
        out[key] = path
    for key, default in (
        ("success", "succeeded,completed,success,done"),
        ("failure", "failed,error,canceled,cancelled"),
    ):
        text = raw.get(key, default)
        if not isinstance(text, str) or len(text) > 256:
            raise ValueError("请用英文逗号分隔终态名称")
        states = [v.strip().casefold() for v in text.split(",") if v.strip()]
        if not states:
            raise ValueError("成功和失败状态不能为空")
        out[key] = ",".join(dict.fromkeys(states))
    if set(out["success"].split(",")) & set(out["failure"].split(",")):
        raise ValueError("成功和失败状态不能重叠")
    for key, default, maximum in (("interval", 2, 60), ("deadline", 300, 3600)):
        value = str(raw.get(key, default))
        if not re.fullmatch(r"\d{1,4}", value) or not 1 <= int(value) <= maximum:
            raise ValueError("轮询间隔需为 1–60 秒，总超时需为 1–3600 秒")
        out[key] = int(value)
    return out
