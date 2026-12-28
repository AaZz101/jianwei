# 参与见微开发

从公开源码包开始。请用独立目录开发，只使用虚构的反馈和公开示例。阅读 [设置指南](docs/settings.md) 和 [出刊手册](docs/authoring.md)。

1. 用 Python 3.9+ 执行 `make build`。用 Node.js 22 或更新版本执行 `npm ci --ignore-scripts` 和 `npx playwright install chromium`。
2. 修改范围尽量小。改变配置时保留旧安装的默认行为，补充输入校验、取消和重开测试。改变交互时同时检查键盘、手机和离线环境。
3. 运行 `make verify`。只改文档可先运行 `make test`。检查 `git diff --cached --check` 和暂存清单，确保不包含个人记录、设备凭据或构建成品。
4. 提交变更说明时注明目的、复现步骤、测试结果和兼容性。贡献的材料应有权按项目许可提供，请注明外部资料出处。讨论请聚焦具体问题，尊重不同经验水平的贡献者。

维护者运行 `make dist` 从逐文件清单制作源码包。新文件需显式列入 tools/release-files.txt。解压到空目录重新构建并验收。原始个人工作区及其 Git 历史不随包分发。
