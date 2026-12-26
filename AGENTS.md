# 项目方向与交付

- 面向开发者个人，优先离线可用、单机运行、可导入导出。保持直接打开即可使用，不引入平台注册登录、租户、订阅或 SaaS 权限体系。目标 API 所需凭据由开发者自行提供。
- 每版优化都要用实际界面和模拟数据演示变化，生成带中文说明的动画汇报。检查播放效果，给用户提供回放入口。不要展示真实凭据或私人业务数据。
- 修改后运行 python -m unittest discover -s tests。联动变更要用相邻仓库实测。

## 桌面打包与发布

Codex、dots 和其他代理统一使用仓库的 [Desktop packages 工作流](.github/workflows/desktop-packages.yml)。先读[发布说明](RELEASING.md)，不要沿用旧版打包分支或手工上传本地包。

1. **试打包**。用户只要求打包或验证时，在 Actions → Desktop packages → Run workflow 选择目标分支，默认用 `main`。等所有构建和 `verify` 通过，确认 `publish` 已跳过。向用户提供运行链接，说明 Artifacts 保留 7 天。手动运行即使选择标签也不会发布。
2. **准备正式版**。仅在用户明确要求发布时推送版本标签。联合发版时，将两仓库 `pyproject.toml` 的 `project.version` 统一为 `X.Y.Z`，检查界面、说明和演示。在两仓库分别运行 `python -m unittest discover -s tests` 并联调。将审核后的提交推到各自 `main`，试打包通过后核对待发布提交与试打包的 SHA。
3. **先 Client，后 Generator**。按发布说明在 Client 的已验证提交上创建并推送带注释的 `vX.Y.Z` 标签。等 Client Release 成功，再在 Generator 的已验证提交上推送同名标签。Generator 分支试打包配对 Client 的 `main`，正式发布的 Full 版配对 Client 同名标签。
4. **验收**。等待 Windows x64 和 macOS ARM64 的解压迁移、原生界面、CLI 和离线测试通过。检查工作流自动发布的附件及 SHA-256，向用户提供 Release 链接。Client 独立版共 2 个 ZIP 和 2 个校验文件，Generator 独立版和 Full 版合计 4 个 ZIP 和 4 个校验文件。
5. **重试**。先查明失败原因。遇到运行器不足等临时问题，在原工作流选择 Re-run failed jobs。缺少 Client 同名标签时先完成 Client 发布。禁止移动已发布标签或覆盖已有附件。同名文件内容冲突时停止发布，核查后使用新补丁版本。

共享打包脚本位于 `desktop/`。升级打包工具时，将 [Client 工作流](https://github.com/sleepingzhao/mcp-client/blob/main/.github/workflows/desktop-packages.yml) 的 `uses` 引用和 `tools_sha` 同步更新为同一已审核的 Generator 提交。普通发版无需改动这两处。
