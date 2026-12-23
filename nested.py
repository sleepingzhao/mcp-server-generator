"""Bounded JSON Schema subset for nested OpenAPI arguments."""

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

SIMPLE = (
    "type",
    "description",
    "enum",
    "minimum",
    "maximum",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "format",
    "required",
)


def normalize(raw, resolve=None):
    """Expand local references and merge disjoint object fields in allOf."""
    remaining = 1500

    def visit(node, parents):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or len(parents) >= 16:
            raise ValueError("模型过深或展开后超过 1500 个节点")
        if not isinstance(node, dict):
            raise ValueError("需要对象格式的 Schema")
        if resolve:
            node = resolve(node)
        elif "$ref" in node:
            raise ValueError("规格文件需要已展开的模型")
        if id(node) in parents:
            raise ValueError("暂不支持递归模型")
        if "oneOf" in node or "anyOf" in node:
            raise ValueError("暂不支持 oneOf / anyOf")
        path = parents | {id(node)}
        out = {k: node[k] for k in SIMPLE if k in node}
        if isinstance(out.get("type"), list):
            choices = [x for x in out["type"] if x != "null"]
            if len(choices) != 1:
                raise ValueError("暂不支持多类型联合")
            out["type"] = choices[0]
        if "items" in node:
            out.setdefault("type", "array")
            out["items"] = visit(node["items"], path)
        if "properties" in node or "allOf" in node:
            out.setdefault("type", "object")
            props = {}
            required = list(out.get("required", []))
            for base in node.get("allOf", []):
                obj = visit(base, path)
                if obj.get("type") != "object":
                    raise ValueError("allOf 仅支持对象组合")
                for key, value in obj.get("properties", {}).items():
                    if key in props and props[key] != value:
                        raise ValueError(f"allOf 字段冲突 {key}")
                    props[key] = value
                required.extend(obj.get("required", []))
            for key, value in node.get("properties", {}).items():
                if value.get("readOnly"):
                    required = [k for k in required if k != key]
                    continue
                field = visit(value, path)
                if key in props and props[key] != field:
                    raise ValueError(f"allOf 字段冲突 {key}")
                props[key] = field
            out["properties"] = props
            if required:
                out["required"] = list(dict.fromkeys(required))
            else:
                out.pop("required", None)
        return out

    result = visit(raw, set())
    try:
        Draft202012Validator.check_schema(result)
    except SchemaError as exc:
        raise ValueError("模型格式错误 " + exc.message) from exc
    return result
