# MCP Server Generator

**桌面版：MCP Studio**（macOS Apple Silicon / Windows x64）。独立版和集成 Client 的 Full 版使用同一个应用名与图标，下载文件名中的 `Full` 用来区分。若两版都要保留，请解压到不同目录。 [下载发布版](https://github.com/sleepingzhao/mcp-server-generator/releases/latest)

在本机把接口文档或工具规格生成可独立运行的 Python MCP 服务。可以让自己的 AI 编程助手或脚本调用 CLI，再用图形界面审查、编辑和调试同一份 `server-spec.json`。生成过程无需模型、账号或 Web 进程。

[下载桌面版](https://github.com/sleepingzhao/mcp-server-generator/releases/latest) · [桌面试打包与正式发布](RELEASING.md)

## 快速开始

需要 Python 3.10+。在新虚拟环境里，进入仓库的上级目录。若还要在页面内调试，请把 [mcp-client](https://github.com/sleepingzhao/mcp-client) 放在旁边，一起安装。

```bash
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell 请改用 .\.venv\Scripts\Activate.ps1
python -m pip install ./mcp-server-generator ./mcp-client
mcp-generate --example | mcp-generate - -o demo --json
mcp-client-cli --list --json --command python -- demo/server.py
mcp-client-cli --call greet --args-json '{"name":"Lin"}' --json --command python -- demo/server.py
mcp-generator-web --project demo
```

示例使用[本地模板](examples/hello.json)，返回「你好，Lin！」。打开 http://127.0.0.1:5050 可以继续编辑。只需生成时，安装命令中省略 `./mcp-client`，跳过两条客户端命令即可。侧栏「CLI 接入」提供三条可复制的命令，「版本演示 → 6.2」可看[完整操作](static/demo-06.2.mp4)。

## 交给 AI 助手或脚本

先运行 `mcp-generate --example` 获取最小规格，或直接提供 OpenAPI、Swagger、Postman、cURL 等现有文档。输入可以是 UTF-8 文件或标准输入 `-`，上限 4 MiB。下面从仓库的上级目录运行。

```bash
mcp-generate ./mcp-server-generator/examples/orders.yaml --check --json
mcp-generate ./mcp-server-generator/examples/orders.yaml --tool quote_order --spec > order-spec.json
mcp-generate order-spec.json -o orders --json
```

| 参数 | 用途 |
| --- | --- |
| `--check` | 检查规格和生成的 Python 语法，列出工具，不写项目、不启动服务 |
| `--tool NAME` | 按解析后的工具名筛选，可重复。未知名称会报错 |
| `--base URL` | 为接口文档指定绝对基地址 |
| `--spec` | 标准输出只写规范化的规格 JSON，警告走标准错误 |
| `-o DIR` | 在新目录中生成项目，默认取项目短名。不会覆盖已有目录 |
| `--json` | 用于校验或生成。标准输出只写一个 JSON 对象，可直接解析 |

成功退出码为 `0`，结果含 `ok`、`slug`、`transport`、`tools` 和 `warnings`，生成时还含绝对目录 `output` 和相对文件列表 `files`。参数、规格或文件操作错误返回 `2`，JSON 模式提供 `ok: false` 和 `error`。检查警告和目标地址后再运行服务。校验不会测试真实接口或安装依赖。

**在界面和 CLI 之间往返**　用 `mcp-generator-web --project orders` 打开生成目录，也可以传入规格 JSON 文件。启动时读取一次快照，刷新会回到该快照，原文件和已有浏览器草稿保持不变。修改后选「预览 → 下载规格」，用新文件再次生成到新目录。已有编辑器可以直接通过「导入接口」加载规格。手工修改的 Python 代码不会同步回规格。

请将密钥留在运行环境，在规格里用 `${ENV:TOKEN}` 引用。导入内容、生成目录、标准输出和日志可能包含业务数据。只运行已审查的服务和命令，尤其是来自第三方的规格。

## 图形界面与源码运行

在已安装的环境运行 `mcp-generator-web` 即可打开带三个示例工具的编辑器。安装版项目和内置 Client 的数据位于用户目录的 `.mcp-server-generator/` 下。源码版保留原有的项目数据库和配置位置。两者需要时可用规格 JSON 交换项目。

若直接运行源码，在仓库中使用以下命令。此方式下 `python cli.py` 等价于 `mcp-generate`，`python app.py` 等价于 `mcp-generator-web`。

```bash
python -m pip install -r requirements.txt
python app.py
```

## 基础能力

- stdio 与 Streamable HTTP 两种传输
- Tool 参数：string、integer、number、boolean、array、object
- 支持 JSON 模板响应、HTTP API、数据库只读查询、MCP 代理和本地命令
- HTTP URL/Header/Body 和命令参数支持 `{参数名}` 占位符
- 命令通过参数数组执行，不经过 shell
- 输出 `server.py`、依赖、客户端配置、规格 JSON 和 README
- 后端校验 Tool/参数命名、重复项、JSON 配置、URL 和超时

## 生成项目

1. 打开侧栏「项目设置」，填写项目名称并选择传输方式。
2. 点击工具列表的「＋」创建工具并选择处理器。点击已有参数行可修改或删除该参数。
3. 点击「预览」检查文件。
4. 点击「导出 ZIP」。
5. 解压后按生成项目自身的 README 安装并运行。

stdio 项目可用相邻的 `../mcp-client` 验证：先安装生成项目依赖，再按其 `mcp-config.json` 设置绝对路径。

## 测试

```powershell
python -m unittest discover -s tests -v
```

> 本工具目前只绑定本机地址。若把生成的 HTTP Server 暴露到网络，请自行增加认证、授权、限流和严格的 Origin/Host 策略。

## 接口导入与项目版本

使用 Python 3.10+ 和官方 MCP Python SDK 2.3 至 2.x。新导出的服务使用 MCPServer。旧项目的 server-spec.json 可直接导入再生成，旧版 server.py 仍需在原来的 1.x 环境运行。

- 选择「导入接口」，上传文件或粘贴文本，解析后勾选接口。导入会替换编辑区，先保存当前版本。
- 支持 OpenAPI 3.0/3.1、Swagger 2.0 的 JSON 和 YAML 文档，支持本地引用、路径、查询、请求头、JSON 对象请求体、简单枚举及部分 API Key 和 Bearer 定义。相对地址需填写绝对基地址。保留响应描述供查阅，不执行响应校验。暂不解析外部引用、oneOf、anyOf 和 multipart。
- cURL 仅解析常用 -X、-H、-d 和 JSON 数据选项。Postman 支持文件夹与 raw JSON 请求。两者以请求样例导入，检查变量和鉴权后再运行。不会执行 shell 或脚本。
- 源码版保存的版本会追加到仓库下的 projects.sqlite3。打开历史版本后再次保存即可回滚，另存为可复制项目。删除会清除全部版本。浏览器草稿缓存默认关闭，取消勾选会清除缓存。数据库、下载文件和草稿都不加密，请只使用环境变量占位符。
- 命令行可执行 `python cli.py api.yaml --base https://example.org/api -o generated`。输出目录必须尚不存在。导出包括依赖、测试、Dockerfile 与 Compose 配置。用 `python -m unittest discover -s tests` 检查输出项目。HTTP 容器默认只发布到宿主机回环地址，stdio 用 `docker compose run --rm -T server`。

## 5.1 · 两个工作区

源码运行时，将同版的 `mcp-client` 与 `mcp-server-generator` 放在同一父目录，按上面的步骤启动生成器即可。只需一个 Web 进程和一个端口。若两个仓库不在同级，可在生成器的 Python 环境中运行 `python -m pip install /path/to/mcp-client`，或安装从该仓库构建的同版 wheel，然后重启。生成器优先加载同级的配套客户端。单独使用生成器时仍可编辑、预览和导出项目。

- **侧栏「MCP Client」** 打开完整客户端。也能按 Ctrl + K 或 ⌘ + K 搜索。可同时连接多台服务、调试工具、查看历史和协议日志。点击「生成器」或按 Esc 返回，未保存的编辑、调试标签和结果会保留在当前页面。刷新会清空客户端的标签和历史。
- **工具栏「调试」** 启动当前项目的临时服务。即使两个入口都有名为 default 的连接，停止或重启临时服务也不会断开完整客户端。
- **侧栏「版本演示」** 选择「5.1　双工作区」可查看集成演示。第 22 秒展示停止临时调试后的连接状态，第 32 秒展示独立客户端。

完整客户端的连接由本地生成器进程维护，关闭页面或返回编辑器不会自动断开。重新打开工作区可以恢复在线连接，不会自动启动保存的命令。用完请点「断开」。源码版保存的配置和用例位于 `instance/client/` 下，文件未加密。完整客户端能启动本地命令，只运行可信命令，并保持生成器仅监听本机。

### 当前项目的临时调试

点击「调试」，选择环境并启动。客户端使用 stdio 连接当前快照，即使导出目标是 HTTP。每个生成器进程共享一个临时服务，重启替换旧服务。支持模板、HTTP、只读 SQL 和 MCP 代理工具，15 分钟自动清理。Linux 下子进程限制 60 秒 CPU 和 512 MiB 地址空间。关闭页面不会立刻停止，使用「停止并关闭」释放资源。

调试时 `${ENV:TOKEN}` 分别读取生成器进程的 MCP_DEV_TOKEN、MCP_TEST_TOKEN 或 MCP_PROD_TOKEN，独立运行时读取 TOKEN。只调试可信定义，HTTP 会访问实际网络，进程限制不提供安全沙箱。不得向公网开放调试界面。

### 离线容器构建

如果构建环境无法访问 PyPI，可在与目标 Linux 镜像平台及 Python 3.12 匹配、且有可信网络连接的环境中进入导出目录执行以下命令。把生成的 wheels 目录和项目一起带到构建机。需要 Docker BuildKit 和可用的 python:3.12-slim 基础镜像。

```bash
python -m pip download --only-binary=:all: -d wheels -r requirements.txt
docker build --network=none -t my-mcp .
```

检测到 wheels 目录后只使用本地依赖，缺包时构建失败。目录不会打进最终镜像。

## 第 02 版 · 订单报价示例

在侧栏「版本演示」中选择「02　订单回归测试」可离线观看 48 秒操作动画，播放器下方可跳到指定章节。动画使用本地模拟服务。examples/orders.yaml 仅包含接口定义，调试时需自行提供对应报价接口或更改基地址。

导入支持有界的本地引用展开、对象 allOf 组合、嵌套对象与对象数组。保留嵌套字段的必填、简单枚举、长度、数量及数值上下限，生成的服务在请求前检查嵌套数据。暂不支持递归模型、oneOf 和 anyOf。展开限制为 16 层和 1500 个节点。修改参数类型会移除其导入的模型。嵌入调试的用例库按项目名称、包名、运行环境和 HTTP 目标列表隔离，保存于运行目录下的 test-cases.sqlite3。切换目标前可导出用例。


## 第 03 版 · 编辑工作区

工具栏提供保存、预览、调试和导出。侧栏的「我的项目」可以打开历史版本或另存当前项目。点击「编辑工具」修改名称、描述和处理器。HTTP 请求的 Query、Headers、Body 和高级选项可分别编辑。模板支持直接输入、行号、JSON 着色与复制。

小屏幕下点左上角图标展开侧栏，按 Esc 收起。侧栏底部可切换深色与浅色模式，或打开「版本演示」查看界面改版前后的对照动画。嵌入调试请使用与生成器同版的客户端。

## 第 04 版 · 调试工作台

侧栏「版本演示」中可选择第 04 版。示例中的订单服务、请求头和订单号都是模拟数据。按 Ctrl + K 或 ⌘ + K 可按名称或描述定位工具，也能打开导入、预览和调试窗口。

与同级配套 mcp-client 配合时，可在调试窗口切换标签、查找 JSON 字段、复制路径或核对 MCP 原始结果。生成的工具会报告缺失的变量名、占位符、参数路径、网络问题以及上游 HTTP 状态。HTTP 错误提示只包含状态码和方法，省略请求地址、凭据和响应正文。

遇到 401 或 403 时，点「返回配置」可定位到当前工具的 Headers。临时服务在编辑期间仍受 15 分钟时限约束。修改后点「应用并调试」，检查参数后手动执行。相同项目、环境、HTTP 目标和输入结构下保留参数，清空旧结果。切换环境或更换 HTTP 目标时需要重新输入。用完可点「停止」或「停止并关闭」。

如果缺少 `${ENV:TOKEN}`，在运行生成器的进程环境中设置对应的 `MCP_DEV_TOKEN`、`MCP_TEST_TOKEN` 或 `MCP_PROD_TOKEN`，必要时重启生成器。导出的独立服务直接读取 `TOKEN`。

## 第 05 版 · 开发效率

在「版本演示」中选择「05　开发效率」查看本地模拟订单的操作动画，可按章节跳转。

### 复制和同步

工具名旁的复制图标会创建独立副本，确认前可以改名。复制会保留嵌套参数、请求映射和响应处理规则。

在「导入接口」中选择「增量同步」，粘贴或上传定义后解析。工具按名称匹配，新增项默认勾选。展开「查看差异」后，可只更新描述、参数、请求头或其他选中项。每项整体更新，例如选择 Headers 会覆盖整组请求头。不同处理器需要额外确认。未选项和仅本地工具会保留，项目设置不变。上游改名会被视为新增，旧名称仍保留。检查变更后点「保存」创建版本。

### 调试环境

在 HTTP 地址使用 `${ENV:API_BASE}/orders/{id}`，或在请求头使用 `Bearer ${ENV:TOKEN}`。侧栏「环境变量」会列出模板、HTTP、数据库和 MCP 代理工具的引用。选择开发、测试或生产，输入临时值。此选择同时切换调试环境。重新启动临时服务后生效。留空时按所选环境读取生成器进程的 `MCP_DEV_*`、`MCP_TEST_*` 或 `MCP_PROD_*`。

临时值只存在于当前页面和运行中的调试进程，不写入草稿、保存版本和导出文件。切换项目、刷新页面或同步新的配置后请重新填写。停止服务会释放对应进程，页面里的值可用「清空本环境」移除。只运行可信的工具定义，模板或上游接口仍可能主动返回输入值。独立服务按 `.env.example` 设置进程环境变量，无需调试环境前缀。

### HTTP 响应处理

默认保留完整的 `{"status": 200, "data": ...}`。在「响应处理」中依次配置路径、可选保留字段及数组条数。例如路径 `$.data.items`、保留字段 `sku, quantity`、条数 `1` 会选中商品数组，取第一项并只保留这两个字段。条数为 0 时不截断。

路径以 `$` 开头，支持 `.field`、`[0]` 和 `["带.点的字段"]`，最多 64 层。仅执行字面字段和数组索引，缺失路径、字段或类型不匹配会返回处理错误。调试和导出服务使用同一套规则。

## 5.2 · 界面交互

在「导入接口」中选择或拖入单个文件，核对内容后点「解析」。可以更换或移除文件，也可以直接粘贴接口定义。点击灰色区域可收起预览、查找和未修改的表单。已改动的编辑表单和正在运行的临时调试会保留，停止服务请使用「停止并关闭」。

环境固定为开发、测试、生产。以 `${ENV:API_BASE}/orders` 为例，保留标记 `ENV`，在「环境变量」为所选环境填写 `API_BASE`。留空时分别读取生成器进程的 `MCP_DEV_API_BASE`、`MCP_TEST_API_BASE`、`MCP_PROD_API_BASE`。修改后重新启动调试。独立导出的服务使用 `API_BASE`。

临时值默认隐藏。点击眼睛只显示该行手动填写的值，切换环境、收起窗口或离开页面会重新隐藏。留空时无法通过此按钮查看生成器进程的环境变量。查看演示可打开侧栏「版本演示」，选择「5.2　交互细节」。

可选的浏览器回归测试需要配套 Client、Python Playwright 和 Chromium。在具备这些依赖的开发环境中运行 `python -m unittest discover -s tests -p ui_workspaces.py`。测试使用临时目录和回环端口，无需连接真实服务。

## 5.3 · 数据库查询

升级后在生成器环境执行 `python -m pip install -r requirements.txt`。侧栏「版本演示」选择 5.3，可直接跳到连接、参数、调试和导出章节。

1. 新建工具 `find_orders`，选择「数据库查询 · SQL」。点击「配置数据源」，给连接取名 `ORDERS_DB`。多个 SQL 工具可复用同一名称。请为数据库使用独立的变量名。
2. 填写当前环境的临时值，点击「测试并查看表」。检查表名和字段后使用该数据源。临时值不写入项目和导出文件。留空时按环境读取 `MCP_DEV_ORDERS_DB`、`MCP_TEST_ORDERS_DB` 或 `MCP_PROD_ORDERS_DB`。
3. 在编辑器写好查询，点击「同步参数」。检查推断出的类型，按需调整必填项。工具调用方只能传入值。表名、列名和排序由工具作者确定。
4. 展开「行数、超时与脱敏」，将 `phone` 加入脱敏字段，启动调试，输入付款状态。在 Client 中检查表格、树形或原始响应。
5. 导出后安装生成项目的依赖，在运行服务的进程环境中设置 `ORDERS_DB`。导出的 SQLite 工具仅使用标准库连接数据库，其他类型按需加入对应驱动。

```sql
SELECT order_id, city, product, amount, phone
FROM orders
WHERE status = :status
ORDER BY order_id DESC
```

| 类型 | 环境变量示例 | 可浏览范围 |
| --- | --- | --- |
| SQLite | `/data/orders.db` | 已有文件，最多 200 张表或视图 |
| PostgreSQL | `postgresql://reader:password@localhost:5432/shop` | 当前 schema，最多 3000 列 |
| MySQL 8 | `mysql://reader:password@localhost:3306/shop` | 当前库，最多 3000 列 |

文件路径相对于运行服务的机器，需填写绝对路径。账号和密码中的特殊字符要按 URL 编码，连接地址不支持额外查询选项。网络数据库请使用可信网络和最小权限只读账号。仅运行已审查的单条 SELECT，尤其留意有副作用的函数。语法校验和只读事务不能替代数据库权限。

默认返回 100 行，最多 1000 行，默认超时 10 秒，最多 30 秒。记录累计超过 2 MiB 时会报错。结果包含 `columns`、`rows` 和 `truncated`。脱敏按结果列名精确匹配，多个列名用逗号分隔。重名列应使用不同的别名。缺失脱敏列时查询会报错。服务端用 `***` 替换整列值，其他列和工具输入不会自动脱敏。

## 5.4 · 接入 MCP 服务

在同一项目中选择多个上游的 Tools，和自己编写的工具一起导出。侧栏「版本演示」选择 5.4，示例使用两个本地模拟服务。

1. 选择「接入 MCP」，填写服务别名（例如 `orders`），选择 Streamable HTTP 或 SSE，填入可信服务的地址。默认会保存地址。分环境连接可填写 `${ENV:ORDERS_URL}`，再输入当前环境的临时值。
2. 需要认证时展开「凭据与超时」。变量名填 `ORDERS_TOKEN`，下方临时值只填令牌本身。留空时在开发环境读取 `MCP_DEV_ORDERS_TOKEN`。导出的服务读取 `ORDERS_TOKEN`。请为每个服务使用专用变量，核对目标地址，远程连接优先使用 HTTPS。
3. 点击「读取工具」。程序初始化会话并分页获取目录，最多 50 页、500 个工具。目录默认全部不选。勾选后可直接调整对外名称，例如将两个服务的 `lookup` 映射为 `orders_lookup` 和 `shipping_lookup`。工具名不能重复。
4. 点击「加入项目」，在「调试」中查看每个工具的来源。调用时将参数传给所选上游，可能产生实际业务操作。导出 ZIP 后可独立运行，按需配置环境变量。使用容器时注意容器内的回环地址指向容器自身。
5. 上游定义变化后，在工具下点击「管理服务」重新读取。确认更新前检查移出列表，未勾选的已有工具会移出当前项目。重新启动调试或重新导出后生效。

仅代理 Tools，保留原始输入结构，支持本地 Schema 引用。工具名和描述可单独修改，参数需在上游修改。当前上游支持 HTTP 和 SSE，导出服务支持 stdio 和 Streamable HTTP。上游无需在聚合服务启动或列出工具时在线。每次调用建立独立会话，默认超时 15 秒，可设 1–60 秒。调用不自动重试，超时后应核实实际执行状态。生成的聚合服务间最多连续转发 4 次。

临时凭据不写入项目或 ZIP。上游工具描述、Schema 和业务结果可能包含敏感信息，请在导出和分享前检查。仅接入可信服务，使用最小权限凭据。

## 6.1 · HTTP 异步任务

如果接口先返回任务编号、稍后才生成结果，在 HTTP 工具的「异步任务」中勾选「提交后轮询任务结果」。直接返回结果的接口保持关闭。侧栏「版本演示」选择 6.1，第 13 秒开始展示后台执行。

例如销售报表接口接受一次 POST 提交，返回 `{"task_id":"r1"}`。随后 GET 同一服务的 `/jobs/r1`，先返回 `{"status":"running","progress":40}`，最后返回 `{"status":"completed","report":[{"city":"杭州","orders":62}]}`。

| 设置 | 示例 | 说明 |
| --- | --- | --- |
| 查询路径 | `/jobs/{task_id}` | 从根路径开始，使用提交地址的协议、主机、端口和请求头 |
| 任务 ID | `$.task_id` | 相对于提交响应的 JSON 正文。编号会按 URL 参数编码 |
| 状态 | `$.status` | 相对于查询响应的 JSON 正文 |
| 进度 | `$.progress` | 可选，取 0–100 的数值。缺失时报告轮询次数 |
| 间隔和总超时 | 2 秒、300 秒 | 提交后立即查询一次，后续间隔 1–60 秒，总超时 1–3600 秒 |
| 取消路径 | `/jobs/{task_id}` | 可选，同源 DELETE。仅在业务端提供取消接口时填写 |
| 响应处理中的路径 | `$.data.report` | 成功后处理最后一次查询的完整 HTTP 结果，沿用原有的 status 和 data 包装 |

在「终态与取消请求」修改成功或失败状态，多个状态用半角逗号分隔，忽略大小写。其他状态会继续轮询。提交与查询必须返回 JSON。客户端取消传递到服务或等待超时时，若已经取得任务 ID 且配置了取消路径，服务会尝试发送一次 DELETE。取消请求不保证业务侧已终止，尤其是提交尚未返回编号时。请先核实执行状态再重试。

生成的服务通过标准 MCP 工具调用和进度通知工作。配套 Client 优先显示「后台执行」，其他客户端需自行设置足够的等待时间。调试窗口的临时服务仍会在 15 分钟后释放，需要更长时间时请独立运行导出的项目。重启调试、切换环境或停止临时服务会断开旧连接，先查看并保存需要的结果。
