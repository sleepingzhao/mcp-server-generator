"""Offline import. References never fetch external documents."""

import json
import keyword
import re
import shlex
from urllib.parse import parse_qsl, urlsplit

import yaml

if __package__:
    from .nested import normalize
    from .validator import TYPE_MAP, validate_spec
else:
    from nested import normalize
    from validator import TYPE_MAP, validate_spec

METHODS = {"get", "post", "patch", "put", "delete"}
SENSITIVE = re.compile("authorization|cookie|api[-_]?key|token|password|secret", re.I)


def identifier(raw, used):
    name = re.sub("[^a-zA-Z0-9_]+", "_", raw).strip("_")[:56] or "operation"
    if name[0].isdigit() or keyword.iskeyword(name) or name.startswith("model_"):
        name = "api_" + name
    candidate = name
    i = 1
    while candidate in used:
        i += 1
        candidate = f"{name}_{i}"
    used.add(candidate)
    return candidate


def from_request(name, method, url, headers, body):
    parts = urlsplit(url)
    if parts.username or parts.password:
        raise ValueError("URL 不应含凭据")

    def clean(items):
        result = {}
        for k, v in items:
            if SENSITIVE.search(k):
                prefix = "Bearer " if str(v).lower().startswith("bearer ") else ""
                v = prefix + "${ENV:" + identifier(k, set()).upper() + "}"
            result[k] = v
        return result

    config = dict(
        method=method,
        url=parts._replace(query="", fragment="").geturl(),
        query=clean(parse_qsl(parts.query, keep_blank_values=True)),
        headers=clean(headers),
        body=clean(json.loads(body or "{}").items()),
        params_mode="none",
    )
    return dict(name=name, handler="http", config=config)


def curl(text):
    words = iter(shlex.split(text.replace("\\\n", " ")))
    next(words)
    url = method = body = ""
    headers = []
    for w in words:
        if w in ("-X", "--request"):
            method = next(words)
        elif w in ("-H", "--header"):
            k, v = next(words).split(":", 1)
            headers.append((k, v.strip()))
        elif w in ("-d", "--data", "--data-raw", "--json"):
            body = next(words)
        elif w.startswith(("http://", "https://")):
            url = w
        else:
            raise ValueError("暂不支持 cURL 选项 " + w)
    return from_request(
        "request", method or ("POST" if body else "GET"), url, headers, body
    )


def postman(items, used):
    for item in items:
        if "item" in item:
            yield from postman(item["item"], used)
            continue
        r = item["request"]
        url = r["url"]
        headers = [
            (v["key"], v["value"]) for v in r.get("header", []) if not v.get("disabled")
        ]
        if r.get("body") and "raw" not in r["body"]:
            raise ValueError("仅支持 raw JSON")
        yield from_request(
            identifier(item["name"], used),
            r["method"],
            url if isinstance(url, str) else url["raw"],
            headers,
            r.get("body", {}).get("raw"),
        )


def operations(doc, base, warnings):
    def resolve(node):
        visited = set()
        while "$ref" in node:
            ref = node["$ref"]
            if not ref.startswith("#/") or ref in visited:
                raise ValueError("不支持外部或循环引用 " + ref)
            visited.add(ref)
            node = doc
            for part in ref[2:].split("/"):
                node = node[part.replace("~1", "/").replace("~0", "~")]
        return node

    def server(node):
        return (node.get("servers") or [{}])[0].get("url")

    default = server(doc)
    if doc.get("host"):
        default = (
            (doc.get("schemes") or ["https"])[0]
            + "://"
            + doc["host"]
            + doc.get("basePath", "")
        )
    names = set()
    for path, item in doc["paths"].items():
        item = resolve(item)
        for method, op in item.items():
            if method not in METHODS:
                continue
            root = base or server(op) or server(item) or default
            if not root or not (
                re.fullmatch(r"\$\{ENV:[A-Za-z_]\w*\}(/[^{}]*)?", root)
                or (root.startswith(("http://", "https://")) and "{" not in root)
            ):
                raise ValueError("请指定绝对 API 基地址（含路径前缀）")
            name = identifier(op.get("operationId") or method + "_" + path, names)
            cfg = dict(
                url=root.rstrip("/") + path,
                method=method,
                headers={},
                query={},
                body={},
                params_mode="none",
            )
            params = []
            used = set()

            def add(key, loc, raw, required, desc=""):
                schema = resolve(raw)
                kind = schema.get(
                    "type", "object" if "properties" in schema else "string"
                )
                if isinstance(kind, list):
                    kind = next((x for x in kind if x != "null"), "string")
                p = identifier(key, used)
                enum = [
                    v for v in schema.get("enum", []) if type(v) in (bool, int, str)
                ]
                params.append(
                    dict(
                        name=p,
                        type=kind if kind in TYPE_MAP else "string",
                        required=required,
                        description=desc or schema.get("description", ""),
                        enum=enum,
                        **(
                            {"schema": normalize(schema, resolve)}
                            if kind in ("object", "array")
                            else {}
                        ),
                    )
                )
                if loc == "path":
                    cfg["url"] = cfg["url"].replace("{" + key + "}", "{" + p + "}")
                else:
                    cfg[loc][key] = "{" + p + "}"

            entries = map(
                resolve, item.get("parameters", []) + op.get("parameters", [])
            )
            body = None
            for (loc, key), p in {(p["in"], p["name"]): p for p in entries}.items():
                if loc == "body":
                    body = p
                elif loc in ("path", "query", "header"):
                    add(
                        key,
                        "headers" if loc == "header" else loc,
                        p.get("schema", p),
                        loc == "path" or p.get("required", False),
                        p.get("description"),
                    )
                else:
                    warnings.append(f"{name} 忽略 {loc} 参数 {key}")
            if "requestBody" in op:
                req = resolve(op["requestBody"])
                body = req["content"].get("application/json")
                if not body:
                    warnings.append(name + " 已跳过，仅支持 application/json")
                    continue
            if body:
                try:
                    schema = normalize(body["schema"], resolve)
                except ValueError as exc:
                    warnings.append(f"{name} 已跳过，{exc}")
                    continue
                if not schema.get("properties"):
                    warnings.append(name + " 已跳过，请求体需要对象属性")
                    continue
                for key, field in schema["properties"].items():
                    add(key, "body", field, key in schema.get("required", []))
            schemes = doc.get("components", {}).get(
                "securitySchemes", doc.get("securityDefinitions", {})
            )
            for auth in op.get("security", doc.get("security", []))[:1]:
                scheme = resolve(schemes.get(auth, {}))
                value = "${ENV:" + identifier(auth, set()).upper() + "}"
                if scheme.get("type") == "apiKey" and scheme.get("in") in (
                    "query",
                    "header",
                ):
                    cfg["headers" if scheme["in"] == "header" else "query"][
                        scheme["name"]
                    ] = value
                elif scheme.get("scheme", "").lower() == "bearer":
                    cfg["headers"]["Authorization"] = "Bearer " + value
                else:
                    warnings.append(name + " 需手动配置认证 " + auth)
            yield dict(
                name=name,
                description=op.get("summary") or op.get("description", ""),
                params=params,
                handler="http",
                config=cfg,
                responses=op.get("responses", {}),
            )


def parse(text, base=""):
    warnings = []
    try:
        if text.strip().startswith("curl "):
            tools = [curl(text)]
            title = "Curl API"
        else:
            # Preserve JSON number types (e.g. 1e-7) when reopening an exported spec.
            try:
                doc = json.loads(text)
            except json.JSONDecodeError:
                if any(isinstance(t, yaml.tokens.AliasToken) for t in yaml.scan(text)):
                    raise ValueError("请展开 YAML 别名")
                doc = yaml.safe_load(text)
            if not isinstance(doc, dict):
                raise ValueError("需要 JSON 或 YAML 对象")
            doc = json.loads(json.dumps(doc, allow_nan=False))
            if "tools" in doc:
                return validate_spec(doc), warnings
            info = doc.get("info", {})
            title = info.get("title") or info.get("name") or "Imported API"
            if "item" in doc:
                tools = list(postman(doc["item"], set()))
            elif (
                str(doc.get("openapi", "")).startswith(("3.0", "3.1"))
                or str(doc.get("swagger")) == "2.0"
            ):
                tools = list(operations(doc, base, warnings))
            else:
                raise ValueError("无法识别文档格式")
        if not tools:
            raise ValueError("没有可导入的操作 " + " ".join(warnings))
        return validate_spec(
            dict(name=title, package=identifier(title, set()), tools=tools)
        ), warnings
    except (
        yaml.YAMLError,
        StopIteration,
        KeyError,
        AttributeError,
        TypeError,
        IndexError,
        RecursionError,
    ) as exc:
        raise ValueError("文档格式错误，请检查引用、参数和请求体") from exc
