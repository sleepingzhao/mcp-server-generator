"""Shared with generated servers. Keep optional drivers lazy and never log the DSN."""

import json
import math
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit


class SQLFailure(ValueError):
    pass


def _database_target(engine, address):
    target = urlsplit(address)
    if (
        target.scheme != engine
        or not target.hostname
        or not target.username
        or not target.path.strip("/")
        or target.query
        or target.fragment
        or "," in target.hostname
        or "%" in target.hostname
    ):
        raise SQLFailure("请使用包含账号、主机和库名的连接地址，不带额外选项")
    return dict(
        host=target.hostname,
        port=target.port or (5432 if engine == "postgresql" else 3306),
        user=unquote(target.username),
        password=unquote(target.password or ""),
        dbname=unquote(target.path[1:]),
    )


@contextmanager
def _readonly(engine, address, timeout):
    until = time.monotonic() + timeout
    try:
        if engine == "sqlite":
            path = Path(address)
            if not path.is_absolute() or not path.is_file():
                raise SQLFailure("请填写已有 SQLite 文件的绝对路径")
            with closing(
                sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=timeout)
            ) as db:
                db.execute("PRAGMA query_only=ON")
                db.execute("PRAGMA trusted_schema=OFF")
                if hasattr(db, "setlimit"):
                    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 2_097_152)
                db.set_progress_handler(lambda: time.monotonic() > until, 1000)

                def authorize(op, arg, function, *_):
                    if op == sqlite3.SQLITE_PRAGMA and arg == "table_info":
                        return sqlite3.SQLITE_OK
                    if op in (
                        sqlite3.SQLITE_READ,
                        sqlite3.SQLITE_SELECT,
                        sqlite3.SQLITE_RECURSIVE,
                    ):
                        return sqlite3.SQLITE_OK
                    if op == sqlite3.SQLITE_FUNCTION and (
                        function or ""
                    ).lower() not in ("load_extension", "readfile", "writefile"):
                        return sqlite3.SQLITE_OK
                    return sqlite3.SQLITE_DENY

                db.set_authorizer(authorize)
                yield db
        elif engine == "postgresql":
            import psycopg

            target = _database_target(engine, address)
            if "=" in target["dbname"]:
                raise SQLFailure("库名无效")
            with closing(psycopg.connect(**target, connect_timeout=timeout)) as db:
                db.execute("SET TRANSACTION READ ONLY")
                db.execute(f"SET LOCAL statement_timeout = {timeout * 1000}")
                yield db
        elif engine == "mysql":
            import pymysql

            target = _database_target(engine, address)
            target["database"] = target.pop("dbname")
            with closing(
                pymysql.connect(
                    **target,
                    charset="utf8mb4",
                    connect_timeout=timeout,
                    read_timeout=timeout,
                    write_timeout=timeout,
                    local_infile=False,
                    cursorclass=pymysql.cursors.SSCursor,
                )
            ) as db:
                with db.cursor() as cur:
                    cur.execute(f"SET SESSION MAX_EXECUTION_TIME = {timeout * 1000}")
                    cur.execute("START TRANSACTION READ ONLY")
                yield db
        else:
            raise SQLFailure("不支持的数据库")
    except SQLFailure:
        raise
    except ImportError:
        raise SQLFailure("缺少数据库驱动，请安装项目 requirements.txt") from None
    except Exception as exc:
        if (
            time.monotonic() >= until
            or isinstance(exc, TimeoutError)
            or getattr(exc, "sqlstate", "") == "57014"
            or (engine == "mysql" and exc.args and exc.args[0] == 3024)
        ):
            raise SQLFailure("数据库查询超时") from None
        # Driver messages may include credentials, SQL, paths and actual values.
        raise SQLFailure("无法完成查询，请检查连接、只读权限、表名和字段") from None


def _sql_scalar(value):
    if isinstance(value, bytes | memoryview | bytearray):
        return "[二进制]"
    if isinstance(value, int) and abs(value) > 9007199254740991:
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def query_rows(engine, address, statement, bindings, limit, timeout, mask):
    deadline = time.monotonic() + timeout
    with _readonly(engine, address, timeout) as db:
        cursor = db.cursor(name="mcp_query") if engine == "postgresql" else db.cursor()
        if engine == "postgresql":
            cursor.itersize = 32
        try:
            return _read_rows(cursor, statement, bindings, limit, deadline, mask)
        finally:
            if engine == "mysql":
                # This single-use connection closes immediately. PyMySQL 1.x
                # otherwise tries to drain the stream after the socket closes.
                result = getattr(cursor, "_result", None)
                if getattr(result, "unbuffered_active", False):
                    result.unbuffered_active = False
                cursor.close()


def _read_rows(cursor, statement, bindings, limit, deadline, mask):
    if bindings:
        cursor.execute(statement, bindings)
    else:
        cursor.execute(statement)
    stream = iter(cursor)
    row = next(stream, None)
    columns = [desc[0] for desc in cursor.description]
    if len(set(columns)) != len(columns):
        raise SQLFailure("结果存在重名字段，请用 AS 设置不同的别名")
    if not set(mask).issubset(columns):
        raise SQLFailure("脱敏字段未出现在结果中，请检查字段名和别名")
    records = []
    size = 0
    while row is not None and len(records) < limit:
        if time.monotonic() > deadline:
            raise SQLFailure("数据库查询超时")
        record = {
            key: "***" if key in mask else _sql_scalar(v)
            for key, v in zip(columns, row)
        }
        size += len(json.dumps(record, ensure_ascii=False).encode())
        if size > 2_097_152:
            raise SQLFailure("结果超过 2 MiB，请减少字段或行数")
        records.append(record)
        row = next(stream, None)
    if time.monotonic() > deadline:
        raise SQLFailure("数据库查询超时")
    return {"columns": columns, "rows": records, "truncated": row is not None}
