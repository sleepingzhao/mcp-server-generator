# MCP Server Generator

一个无需前端构建流程的本地可视化 MCP Server 生成器。通过表单定义 Tools，按需预览并下载完整项目 ZIP。

## 基础能力

- stdio 与 Streamable HTTP 两种传输
- Tool 参数：string、integer、number、boolean、array、object
- 三类处理器：JSON 模板响应、HTTP API、本地命令
- HTTP URL/Header/Body 和命令参数支持 `{参数名}` 占位符
- 命令通过参数数组执行，不经过 shell
- 输出 `server.py`、依赖、客户端配置、规格 JSON 和 README
- 后端校验 Tool/参数命名、重复项、JSON 配置、URL 和超时

## 启动生成器

需要 Python 3.10+：

```powershell
cd mcp-server-generator
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

打开 http://127.0.0.1:5050 。页面启动时已载入三个示例 Tool。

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
- 保存版本会追加到运行生成器的机器上的 projects.sqlite3。打开历史版本后再次保存即可回滚，另存为可复制项目。删除会清除全部版本。浏览器草稿缓存默认关闭，取消勾选会清除缓存。数据库、下载文件和草稿都不加密，请只使用环境变量占位符。
- 命令行可执行 `python cli.py api.yaml --base https://example.org/api -o generated`。输出目录必须尚不存在。导出包括依赖、测试、Dockerfile 与 Compose 配置。用 `python -m unittest discover -s tests` 检查输出项目。HTTP 容器默认只发布到宿主机回环地址，stdio 用 `docker compose run --rm -T server`。

## 嵌入调试

把两个仓库分别放在同一父目录下的 mcp-client 和 mcp-server-generator。只需在生成器的虚拟环境中安装 requirements.txt 并启动 app.py。独立使用生成器无需客户端，嵌入调试依赖同级客户端代码。

点击「调试」，选择环境并启动。客户端使用 stdio 连接当前快照，即使导出目标是 HTTP。每个生成器进程共享一个临时服务，重启替换旧服务。仅开放模板和 HTTP 工具，15 分钟自动清理。Linux 下子进程限制 60 秒 CPU 和 512 MiB 地址空间。关闭页面不会立刻停止，使用「停止并关闭」释放资源。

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

侧栏「版本演示」默认播放第 04 版。示例中的订单服务、请求头和订单号都是模拟数据。按 Ctrl + K 或 ⌘ + K 可按名称或描述定位工具，也能打开导入、预览和调试窗口。

与同级第 04 版 mcp-client 配合时，可在调试窗口切换标签、查找 JSON 字段、复制路径或核对 MCP 原始结果。生成的工具会报告缺失的变量名、占位符、参数路径、网络问题以及上游 HTTP 状态。HTTP 错误提示只包含状态码和方法，省略请求地址、凭据和响应正文。

遇到 401 或 403 时，点「返回配置」可定位到当前工具的 Headers。临时服务在编辑期间仍受 15 分钟时限约束。修改后点「应用并调试」，检查参数后手动执行。相同项目、环境、HTTP 目标和输入结构下保留参数，清空旧结果。切换环境或更换 HTTP 目标时需要重新输入。用完可点「停止」或「停止并关闭」。

如果缺少 `${ENV:TOKEN}`，在运行生成器的进程环境中设置对应的 `MCP_DEV_TOKEN`、`MCP_TEST_TOKEN` 或 `MCP_PROD_TOKEN`，必要时重启生成器。导出的独立服务直接读取 `TOKEN`。
