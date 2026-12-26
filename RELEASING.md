# 桌面版发布

[Generator Actions](https://github.com/sleepingzhao/mcp-server-generator/actions/workflows/desktop-packages.yml) · [Client Actions](https://github.com/sleepingzhao/mcp-client/actions/workflows/desktop-packages.yml)

## 试打包

在对应仓库的 **Actions → Desktop packages → Run workflow** 选择分支并运行。默认用 main。手动运行只生成保留 7 天的 Artifacts，即使选择 Tag 也不会发布。verify 会重新下载全部产物，核对清单和 SHA-256。下载后解开外层归档，里面是产品 ZIP 和对应的 SHA-256 文件。

- Client 使用所选提交，生成 Client 独立版。
- Generator 使用所选提交，生成 Generator 独立版和集成 Client 的 Full 版。分支试打包配对 Client main，选择 Tag 时配对 Client 同名 Tag。两个项目的 pyproject.toml 版本须相同。
- 每个产品都有 Windows x64 和 macOS Apple Silicon 版。解压即可运行，Windows 需 WebView2 Evergreen Runtime。未使用开发者证书签名或 Apple 公证。

## 正式发布

1. 在两个仓库更新 pyproject.toml 的 project.version，使用相同的 X.Y.Z。同步检查界面版本、说明和演示。桌面包只保留 static/index.html 中 video 默认引用的 demo-*.mp4。无需为补丁版本重命名视频。
2. 各仓库运行 `python -m unittest discover -s tests`。将审核后的提交推到各自 main，试打包通过再发版。确认本地 HEAD 就是要发布的提交，且包含工作流。
3. **先 Client 后 Generator**。在各仓库分别执行下面的命令，等 Client 成功后再操作 Generator。示例需要 Python 3.11+ 和 Bash。

```bash
version=$(python -c 'import tomllib; print(tomllib.load(open("pyproject.toml","rb"))["project"]["version"])') &&
git tag -a "v$version" -m "Desktop v$version" HEAD &&
git push origin "refs/tags/v$version"
```

4. 检查两个仓库的 Releases。Client 应有 2 个 ZIP 和 2 个校验文件，Generator 应有 4 个 ZIP 和 4 个校验文件。macOS 使用 `shasum -a 256 -c *.zip.sha256`，Windows 使用 `Get-FileHash *.zip -Algorithm SHA256` 对照校验文件。解压后可在运行时旁的 BUILD-INFO.json 核对源码 SHA 和依赖版本。

## 验证和重试

- 只有推送 vX.Y.Z 标签才会发布。常规分支推送不会打包。两个仓库各自等待本仓库的全部平台通过解压迁移、原生界面、CLI 和离线测试。Full 还会生成并调用模拟服务。
- plan 在构建前解析 Tag 和版本，按提交 SHA 固定源码。缺少 Client 同名 Tag 时先补齐 Client 发布，再重跑 Generator。发布前再次检查 Tag 指向、完整文件清单和 SHA-256。
- 在原始 Tag 工作流中选择 **Re-run failed jobs**，优先复用已验证的 Artifacts。同名附件只允许内容完全相同，缺失的才补传。重新构建的 ZIP 可能因时间戳等因素不同，遇到冲突请核查并发新补丁版，避免移动已发布的 Tag。
- 构建脚本、桌面入口和发布检查位于本仓库 desktop/。Client 通过 workflow_call 复用本仓库的工作流。更新共享工具时，将 Client 工作流的 uses 提交和 tools_sha 一起改为审核过的同一 Generator 提交。常规产品升级无需改这两处。发布仅使用 Actions 自带的 GITHUB_TOKEN，写入权限只给发布任务。
