"""A bounded, literal subset of the paths copied by MCP Client."""

import json
import re

_SEGMENT = re.compile(
    r'\.([A-Za-z_$][\w$]*)|\[(0|[1-9][0-9]{0,9})\]|\[("(?:[^"\\]|\\.)*")\]'
)


def parse_path(path):
    if not isinstance(path, str) or len(path) > 2048 or not path.startswith("$"):
        raise ValueError("响应路径需以 $ 开头，最长 2048 字符")
    keys = []
    pos = 1
    while pos < len(path):
        match = _SEGMENT.match(path, pos)
        if not match or len(keys) >= 64:
            raise ValueError('响应路径支持 .字段、[0] 和 ["字段名"]，最多 64 层')
        key, index, quoted = match.groups()
        if index is not None:
            key = int(index)
        elif quoted is not None:
            try:
                key = json.loads(quoted)
            except ValueError:
                raise ValueError("响应路径中的字段名转义无效") from None
        keys.append(key)
        pos = match.end()
    return keys


def response_options(config):
    path = config.get("response_path") or "$"
    parse_path(path)
    fields = config.get("response_fields", [])
    if isinstance(fields, str):
        fields = [v.strip() for v in fields.split(",") if v.strip()]
    if not isinstance(fields, list) or not all(
        isinstance(v, str) and v for v in fields
    ):
        raise ValueError("响应字段需为非空字段名列表")
    limit = config.get("response_limit") or 0
    if not re.fullmatch(r"[0-9]{1,5}", str(limit)) or int(limit) > 10000:
        raise ValueError("返回条数必须为 0 到 10000 的整数")
    return {
        "response_path": path,
        "response_fields": list(dict.fromkeys(fields)),
        "response_limit": int(limit),
    }
