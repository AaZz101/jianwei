# 见微 · 每日认知探索

每天用一件值得追问的事，讲透一个能带到别处去的原理。每一期都是独立的中文网页，可以离线阅读，也可以关闭沉浸模式，做三道小练习。

## 第一次使用

[下载见微 v0.4.0（ZIP）](https://github.com/AaZz101/jianwei/releases/download/v0.4.0/jianwei-0.4.0.zip) · [更新记录与升级说明](CHANGELOG.md)

解压后进入项目文件夹。macOS 上可以双击 `开始使用.command`，确认后自动构建并打开首页。也可以打开终端进入含有 Makefile 的目录。使用 Python 3.9+。离线阅读无需账号。自动写作需要联网、Node.js 22+、npm 和可用的 Codex 登录，可能消耗额度。

```sh
python3 -m jianwei setup
python3 -m jianwei build
```

首次安装会检查 Node.js 22+、已有 Codex 和浏览器，尽量复用已安装工具。下载较久时每 10 秒显示用时。

第 5 步可选择本机自动写作和桌面通知，或生成 Codex 应用的两条日程指令。默认每天 08:30 制作、09:30 通知。应在首次运行时确认登录与系统权限，详见 [自动化指南](docs/automation.md)。

本机自动模式会打开进度页。稍后可双击 `查看进度.command` 或打开 `data/progress.html`，查看阶段、耗时、失败原因和当期入口。macOS 可选择兼容的脚本通知或带「见微」署名的本机通知。

第一次构建会用《那两只鸭子还在接吻》建一份示例刊。已有归档保持原样。运行 `make setup` 可以重新设置，修改后重新构建。想先试读可以跳过向导。

[设置指南](docs/settings.md) · [出刊手册](docs/authoring.md) · [参与贡献](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [MIT 许可](LICENSE)

**阅读**　双击根目录的 `index.html`。可以按标题、期号、日期、学科、导读、原理和问题搜索，多个关键词用空格隔开，也可以在筛选结果里随机读一篇。当天还没出刊时，首页入口会显示“最新一期”。

## 读完以后

首页每期下方可标记读过、收藏或想深入，再点一次撤销。在「阅读足迹」里按标记查找。「知识地图」按学科展示读过的篇数，可以沿双向关联去看另一篇。「每周回顾」以最新出刊日为终点，每七天一组，展开问题可以核对原理。

标记读过后次日进入「回顾一题」。想起来了就依次间隔 3、7、14 天，想再练就明天重来。优先回顾到期最早的文章，同日优先想深入的文章。撤销读过会退出回顾。标记只存在当前浏览器的本地首页，换浏览器、移动目录或清理站点数据后可能丢失。它们不会传给写作模型，也不会改变文章中的选题反馈。

## 只用命令行检查站点

在项目根目录运行以下命令。构建只需要 Python 3.9 或以上版本及系统时区数据，无需安装 Python 第三方包。

```sh
python3 -B -m jianwei build
python3 -B -m jianwei check
open index.html
```

最后一行适用于 macOS。其他系统可直接打开生成的首页。阅读、实验、答题和导出都能离线使用。查看外部资料需要网络。

## 制作和维护

浏览器验收另需 Node.js 18 以上版本和 npm。首次安装在项目根目录运行 `npm ci --ignore-scripts`。macOS 已安装 Microsoft Edge 时默认使用它。其他环境执行 `npx playwright install chromium`，也可以指定 `JIANWEI_BROWSER=chromium`。

| 想做什么 | 命令 | 作用范围 |
| --- | --- | --- |
| 生成本机网站 | `make build` | 依据已验收的源码生成站点，保留本机凭据 |
| 检查站点 | `make check` | 只读比对每期、封面、目录、首页和就绪标记 |
| 核实今天能否阅读 | `make today` | 只认配置时区当天的验收结果 |
| 开始一期 | `make new` | 在工作区填写好日期、下一期号和路径 |
| 预览并核对 | `make preview` | 只写工作区，预览没有就绪标记 |
| 出刊 | `make accept` | 复验并归档当天新稿，更新本地站点 |
| 全面检查 | `make verify` | 单元测试、站点比对、全刊浏览器测试、临时出刊演练 |

没有 Make 时，前六个命令均可用 `python3 -B -m jianwei 命令名`。生成流程、复核责任和故障恢复见[出刊手册](docs/authoring.md)。`make verify` 不要求今天有新刊。

## 项目地图

| 位置 | 维护方式 |
| --- | --- |
| [PRODUCT.md](PRODUCT.md) | 给读者提供什么体验，哪些约定要保留 |
| [daily-prompt.md](daily-prompt.md) · [写作参考](.agents/skills/jianwei-writing/SKILL.md) | 每天如何选题、查证、挑写法、试读和验收 |
| `content/` | 每期原稿、元数据、可选封面、验收记录。按日期归档 |
| [jianwei/](jianwei/) | 读取原稿、检查版本和关联、构建站点、核验当日入口 |
| [shared/](shared/) | 首页模板、选题反馈组件和可选的本机反馈服务 |
| [tests/](tests/) | 可复用测试。浏览器使用独立上下文，服务测试使用临时目录和端口 |

## 哪些东西只留在本机

- `workspace/` 放研究记录、草稿、预览和测试证据。`learner-profile.md`、`data/editor-preferences.md`、`data/learning-history.json` 和 `data/feedback/` 是私有信息。每日选题前会读取本机的长期选题偏好。迁移时请单独备份这份配置，缺少它仍能从源码还原网站。
- `articles/` 下的网页含本机反馈凭据。`data/.feedback-keys/` 保存对应凭据。两者及根首页、生成的目录和封面均由 [.gitignore](.gitignore) 排除。请勿对外分享整个项目目录或强制将这些文件加入 Git。
- 迁移时先对私有资料单独做本地备份。只迁移源码可以生成新站，无法恢复原设备的反馈和浏览器答题记录。需要保留的答题记录请从原浏览器导出。
- 选题反馈通过本机 `127.0.0.1:49736` 同步。已有 `local.jianwei.feedback` 登录服务时无需重复启动。新环境如需同步，可在项目根目录另开终端运行 `python3 -B shared/feedback_service.py`。服务离线时以页面提示为准。运行 `python3 -B shared/feedback.py` 可只读查看已同步的有效选题反馈。

## 开源分发

使用 `make dist` 生成单独的源码 ZIP，清单见 [release-files.txt](tools/release-files.txt)。只分发这个包，勿将个人工作区的 Git 历史直接公开。许可范围见 [NOTICE.md](NOTICE.md)。

默认仅离线阅读。只有主动选择并确认自动模式才准备定时写作环境。联网写作会将上下文交给模型，详见自动化指南。
