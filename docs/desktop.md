# 见微的本机书桌

## 第一次打开

源码用户在项目根目录运行 `python3 -B -m jianwei desktop`。macOS 也可双击「打开见微.command」。本机书桌在默认浏览器打开，仅监听 127.0.0.1，每个窗口地址含临时凭据，一小时过期。不要转发地址。

1. 点「打开期刊」。空目录会建立含鸭子示例的书架。手动阅读不需要 Node、账号和网络。
2. 点「设置阅读偏好」，分别决定编辑能否看读感和完整记录。默认不开放。点「连接本机反馈」可在本次控制服务有效期内收集本机反馈，端口已占用时会保留原服务。未能写入的读感可以从文中导出，放进当前项目的 `data/feedback/` 后再运行 brief。
3. 要每天制作，请展开「设置自动写作」。[安装 Node.js 22+](https://nodejs.org/) 后可检查本机自动环境、安装或修复验收浏览器，选时间再确认。浏览器修复会安装缺少的 Playwright 和 Chromium，使用自选 Edge 或 Chrome 时需要自行安装该浏览器。登录和授权在服务商页面进行。
4. macOS 和 Linux 桌面可安排[本机定时](automation.md)，到点后会消耗模型额度。Windows 可选择 Codex 应用，按生成的两条指令在应用里确认。切回手动模式不删除应用内任务。启动页可查看最近一次进度，继续当天未完成试读或验收的自动草稿。恢复不会重写稿件。应用任务若已登记待补推，恢复验收通过后会尝试用系统通知补发。
5. 「导出手机阅读文件」或 `python3 -B -m jianwei mobile` 生成 `workspace/mobile/` 下的最新一期离线单篇，手动传到手机后用支持本地 HTML 的浏览器打开。保留原稿内嵌图文和脚本，无本机反馈凭据和书架记录，不含其他期次或外部资源。脚本和本地存储在部分文件预览器里不可用。传送前确认原文适合分享。
6. 点「检查更新」或运行 `python3 -B -m jianwei updates` 时才向 GitHub 查询最新正式版。只显示版本，不自动覆盖文件。解压版的升级和回退步骤见[更新日志](../CHANGELOG.md#从-050-解压版升级)。

## 可选的兼容模型

兼容模型用于自动制作纯阅读稿。默认用 Codex 检索和写作。兼容接口适合已经有人整理来源的工作流。请在本机 `data/writer.json` 写入完整 Chat Completions 地址和模型名，例如下方本机示例。远程地址必须是 HTTPS，拒绝 URL 密码、查询参数和重定向。

```json
{"endpoint":"http://127.0.0.1:8000/v1/chat/completions","model":"local-model"}
```

如需授权，将凭据单独存入用户私有的 `data/writer.key`（在 macOS 或 Linux 上设置权限 600），也可在启动进程环境提供 `JIANWEI_API_KEY`，定时器不会把它写入任务文件。不要在偏好、素材、网址、终端命令参数或源码中包含密钥。切换服务前核对目标地址及凭据归属。

每期预先准备 `data/sources/YYYY-MM-DD.json`。以下仅为格式示意，真实使用时要替换示例链接、标题、完整事实句、定位词和网页原文（12 至 240 字）。核对可公开发送的内容后才能设为 true。skill 可省略或填写随附的独立技能目录名。

```json
{
  "verified": true,
  "subjects": ["工艺"],
  "skill": "jianwei-albers",
  "sources": [{"title":"纸样观察记录","url":"https://example.org/paper","fact":"纸上的凸折在背面是一道凹折。","locator":"正反面的折痕","excerpt":"纸上的凸折在背面是一道凹折。"}]
}
```

在阅读偏好中选择兼容接口。本机会发出公开材料、指定技能正文与对应细读、篇幅、难度和必要的改稿意见及前稿。服务需支持 JSON 对象回复。不会发送完整历史、反馈、兴趣和排除清单，准备材料时请自行执行选题偏好。系统要求正文包含材料事实原句，只采用材料里的出处，返回文字会转义。模型自评无法代替人工查证，也无法排除所有新增错误。可另启用 Codex 独立试读，它会读取标题、正文和最近至多三期的公开片段。缺材料、超时、核验失败或拒稿会按[自动化规则](automation.md)处理，不自动切换服务。

## 构建桌面预览包

网页、应用和新建的原生通知组件共用 [见微标志](jianwei.svg)。页面内嵌图形，离线阅读无需加载外部图片。桌面打包时从圆印生成 macOS 的 ICNS 以及 Windows 安装器和快捷方式用的 ICO。macOS 使用系统自带的 `sips` 和 `iconutil`，在其他系统打包 Windows 版需安装 librsvg 的 `rsvg-convert` 命令。

预览包使用本地浏览器呈现界面。应用包内只有公开清单文件和单独准备的运行时。macOS 为本地临时签名，Windows 未签名。尚未公证或通过 Windows 真机验收，请在受控环境测试。不要关闭系统安全防护。

- Apple Silicon 开发机需命令行开发工具。用 `uv python install --no-bin --install-dir "$PWD/workspace/runtime" 3.12.13` 准备干净的独立运行时，再执行 `python3 -B tools/desktop.py --mac workspace/runtime/cpython-3.12.13-macos-aarch64-none`。双击解压的应用后首次复制项目到用户的 `Library/Application Support/Jianwei`，后续复用它。请在该目录管理设置，应用本身不覆盖旧项目。打包时自动在隔离用户目录自测。
- Windows x64 目标需 NSIS 3、[Python 3.14.4 Windows embeddable package (64-bit)](https://www.python.org/downloads/release/python-3144/) 和 [tzdata 2026.6 通用 wheel](https://pypi.org/project/tzdata/2026.6/#files)。执行 `python3 -B tools/desktop.py --windows python-3.14.4-embed-amd64.zip --tzdata tzdata-2026.6-py2.py3-none-any.whl`。打包工具验证 SHA-256 后再展开。可用 `--makensis` 指定编译器。安装程序只写入用户选择的空目录和用户快捷方式，默认目录为 `%LOCALAPPDATA%\Jianwei`。启动桌面快捷方式。移除前请备份期刊和偏好，单独管理 Codex 任务。
- 构建结果和校验文件在 `dist/`。正式分发前请核对附带运行时许可，完成签名、公证和目标平台实机验收。
