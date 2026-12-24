"""Compile developer-defined SELECT statements and inspect read-only data sources."""

import keyword
import os
import re
from collections import Counter

from flask import Blueprint, request

if __package__:
    from .sql_runtime import _readonly
else:
    from sql_runtime import _readonly

api = Blueprint("sql", __name__)
DRIVERS = {
    "sqlite": "",
    "postgresql": "psycopg[binary]>=3.2,<4",
    "mysql": "PyMySQL[rsa]>=1.1.2,<2",
}


def source_options(data):
    engine = data.get("engine")
    source = data.get("source")
    if not isinstance(engine, str) or engine not in DRIVERS:
        raise ValueError("请选择 SQLite、PostgreSQL 或 MySQL")
    if not isinstance(source, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,63}", source):
        raise ValueError("数据源名使用大写字母、数字和下划线，以字母开头，最长 64 位")
    if source.startswith(("LD_", "DYLD_", "PYTHON")) or source in {"PATH", "HOME"}:
        raise ValueError("数据源名与系统变量冲突")
    return engine, source


def compile_select(config):
    import sqlglot as sg
    from sqlglot import exp
    from sqlglot.tokens import TokenType

    engine, _ = source_options(config)
    dialect = "postgres" if engine == "postgresql" else engine
    sql = config.get("sql")
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 32768:
        raise ValueError("请填写一条 SELECT 查询，最长 32768 字符")
    if "${" in sql or "/*!" in sql or "/*M!" in sql or "\x00" in sql:
        raise ValueError("SQL 中仅使用 :参数名 绑定值，不支持环境占位符或可执行注释")
    try:
        tokens = sg.tokenize(sql, read=dialect)
        parsed = sg.parse(sql, read=dialect)
    except (sg.errors.SqlglotError, RecursionError, ValueError):
        raise ValueError("SQL 无法解析，请检查数据库类型、语法及 :参数名") from None
    if len(parsed) != 1 or not isinstance(parsed[0], (exp.Select, exp.SetOperation)):
        raise ValueError("仅允许一条只读 SELECT 查询")
    tree = parsed[0]
    blocked = (
        exp.DML,
        exp.DDL,
        exp.Into,
        exp.Lock,
        exp.Set,
        exp.Command,
        exp.Copy,
        exp.Transaction,
        exp.Pragma,
        exp.Parameter,
        exp.SessionParameter,
    )
    if any(isinstance(n, blocked) for n in tree.walk()):
        raise ValueError("查询不允许写入、加锁或操作会话")
    # Use positions from the dialect lexer, never replace text in strings or comments.
    names, parts = [], []
    start = 0
    for i, token in enumerate(tokens):
        if token.token_type != TokenType.COLON or i + 1 >= len(tokens):
            continue
        after = tokens[i + 1]
        name = sql[token.end + 1 : after.end + 1]
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name) or keyword.iskeyword(name):
            raise ValueError("请用 :参数名 标记输入值")
        names.append(name)
        parts.append(sql[start : token.start].replace("%", "%%"))
        parts.append("%(" + name + ")s")
        start = after.end + 1
    if Counter(names) != Counter(p.name for p in tree.find_all(exp.Placeholder)):
        raise ValueError("仅支持 :参数名 形式的绑定参数")
    parts.append(sql[start:].replace("%", "%%"))
    query = sql if engine == "sqlite" or not names else "".join(parts)
    return query, list(dict.fromkeys(names))


def sql_options(data, params):
    engine, source = source_options(data)
    _, names = compile_select(data)
    if set(names) != {p["name"] for p in params}:
        raise ValueError("SQL 占位符与输入参数不一致，请先同步参数")
    if any(p["type"] in ("object", "array") for p in params):
        raise ValueError("SQL 参数仅支持字符串、数值和布尔值")
    try:
        timeout, limit = int(data.get("timeout", 10)), int(data.get("limit", 100))
    except (TypeError, ValueError):
        raise ValueError("超时和返回条数必须为整数") from None
    if not 1 <= timeout <= 30 or not 1 <= limit <= 1000:
        raise ValueError("SQL 超时范围为 1–30 秒，返回条数范围为 1–1000")
    mask = data.get("mask", "")
    if not isinstance(mask, str):
        raise ValueError("脱敏字段应使用逗号分隔")
    mask = ",".join(s.strip() for s in mask.split(",") if s.strip())
    return dict(
        source=source,
        engine=engine,
        sql=data["sql"],
        timeout=timeout,
        limit=limit,
        mask=mask,
    )


@api.post("/api/sql/params")
def parameters():
    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError("需要 SQL 配置")
    _, names = compile_select(data)
    return dict(ok=True, names=names)


def inspect_source(engine, address):
    with _readonly(engine, address, 5) as db:
        cursor = db.cursor()
        if engine == "sqlite":
            cursor.execute(
                "SELECT name FROM sqlite_schema WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name LIMIT 201"
            )
            names = [row[0] for row in cursor.fetchall()]
            tables = {}
            for name in names[:200]:
                quoted = name.replace('"', '""')
                cursor.execute(f'PRAGMA table_info("{quoted}")')
                tables[name] = [[r[1], r[2]] for r in cursor.fetchall()]
            return tables, len(names) > 200
        scope = "current_schema()" if engine == "postgresql" else "DATABASE()"
        cursor.execute(
            "SELECT table_name,column_name,data_type FROM information_schema.columns WHERE table_schema = "
            + scope
            + " ORDER BY table_name,ordinal_position LIMIT 3001"
        )
        rows = cursor.fetchall()
        tables = {}
        for name, column, dtype in rows[:3000]:
            tables.setdefault(name, []).append([column, dtype])
        return tables, len(rows) > 3000


@api.post("/api/sql/schema")
def schema():
    data = request.get_json()
    if not isinstance(data, dict):
        raise ValueError("需要数据源配置")
    engine, name = source_options(data)
    profile = data.get("profile")
    if profile not in ("DEV", "TEST", "PROD"):
        raise ValueError("请选择调试环境")
    variable = "MCP_" + profile + "_" + name
    address = data.get("value") or os.environ.get(variable)
    if not isinstance(address, str) or not address or len(address) > 16384:
        raise ValueError("请在环境变量填写 " + name + "，或设置 " + variable)
    tables, more = inspect_source(engine, address)
    return dict(ok=True, tables=tables, truncated=more)
