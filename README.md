# 见微 · 每日认知探索

每天一篇能离线打开的中文杂志。有时读一个实验，有时看一张纸怎样变成山。看完还惦记着那支铅笔，就够了。

## 第一次使用

**[下载见微 v0.6.0 正式版（ZIP）](https://github.com/AaZz101/jianwei/releases/download/v0.6.0/jianwei-0.6.0.zip)** · [SHA-256 校验文件](https://github.com/AaZz101/jianwei/releases/download/v0.6.0/jianwei-0.6.0.zip.sha256) · [更新记录与升级说明](CHANGELOG.md)

**只想试读**　完整解压 `jianwei-0.6.0.zip`，在浏览器中打开以下任一文件。无需安装 Python 或登录账号。

- `examples/essay/index.html` · [《一座山的背面》](examples/essay/index.html)，一张折纸的两面。
- `examples/duck/index.html` · [《那两只鸭子还在接吻》](examples/duck/index.html)，可以动手转动椅子的互动番外。

**想建立自己的杂志**　把解压后的文件夹放在可写、准备长期使用的位置。需要 Python 3.9 或更高版本。macOS 双击 `打开见微.command`，也可以在解压目录运行以下命令。

```sh
python3 -B -m jianwei desktop
```

Windows 可将 `python3` 换成 `python`。如果系统缺少时区数据，先运行 `python -m pip install tzdata`。启动后在[本机书桌](docs/desktop.md)点「打开期刊」，第一次会用《那两只鸭子还在接吻》建立书架。也可以用命令行向导 `python3 -B -m jianwei setup`。

**从 v0.5.0 升级**　备份旧目录，下载上方 ZIP 和校验文件，保留原文件名。按[升级说明](CHANGELOG.md#从-050-解压版升级)用新版工具预览差异，再更新原目录。已用 Codex 应用定时出刊的用户还需更新原来的两条任务指令，保留时间和通知设置。

## 本机书桌与单篇导出

在浏览器里设置偏好、检查环境、配置日程、查看执行档案或继续验收。点「导出手机阅读文件」或运行 `python3 -B -m jianwei mobile`，即可将最新一期导出为单独的离线网页。正式 ZIP 包含书桌源码与启动脚本。桌面安装包仍处于预览阶段，详情见[桌面指南](docs/desktop.md)。

## 每天自动生成和通知

默认自动写作需要联网、Node.js 22+、npm 和可用的 Codex 登录，可能消耗模型额度。首次启用时会检查环境，尽量复用已安装工具。下载较久时每 10 秒显示用时。

设置向导第 5 步可选择本机自动写作和桌面通知，或生成 Codex 应用的两条日程指令。默认每天 08:30 制作、09:30 通知。应在首次运行时确认登录与系统权限，详见 [自动化指南](docs/automation.md)。

制作后可在书桌点「今日执行档案」查看选材、审稿和交付记录。也可双击 `查看进度.command` 或打开 `data/progress.html`，查看阶段、耗时、失败原因和当期入口。macOS 可选择兼容的脚本通知或带「见微」署名的本机通知。

只改阅读偏好，双击 macOS 的「设置偏好.command」或运行 `python3 -B -m jianwei preferences`。可以选只阅读、短读、周末长读、起步难度、喜欢的写法和是否独立审稿。保存后不改现有日程。需要调整本机写作与通知时间时，再运行 `make setup`。

[设置指南](docs/settings.md) · [出刊手册](docs/authoring.md) · [参与贡献](CONTRIBUTING.md) · [安全说明](SECURITY.md) · [MIT 许可](LICENSE)

**阅读**　双击根目录的 `index.html`。可以按标题、期号、日期、学科、导读、片段、原理和问题搜索，多个关键词用空格隔开，也可以在筛选结果里随机读一篇。当天还没出刊时，首页入口会显示“最新一期”。

## 读完以后

- **随手做个记号。** 首页可标记读过、收藏、想深入。只有点「留待再读」才会安排隔天再见。随时能停下来，也可以选更长的间隔。不会发催读通知。
- **顺着兴趣逛。** 「知识地图」可以从一个念头找到不同学科的文章，沿关联找两期之间的路径。「七日札记」按最新出刊日往前分组，有合适的材料时，还会有一篇串起几期的独立短文。
- **说说读感。** 首页的「读感」和新刊文末可以选读起来如何，原因至多选两项，也可以不选。选题另记。一次没读下去，不会让整门学科被排除。没有反馈就保持未知。
- **带走阅读足迹。** 「阅读足迹」里能导出 JSON。在新浏览器或新目录打开同一份期刊，选文件后先看可恢复几期，再补入缺失的记录。按期号、日期和标题核对，保留已有标记。足迹保存在当前浏览器，不进入写作模型。作答、选题和读感记录另存。

## 每天怎么写

[每日编辑要求](daily-prompt.md)从一件值得停留的东西出发。[写作入口和 13 个独立技能](.agents/skills/jianwei-writing/SKILL.md)随项目放在 `.agents/skills/`。按材料挑写法，也可以混用或另创，无须全局安装。`brief` 回看最近 7、14、30 期，提示过于熟悉的叙述动作。短文、图解、散文和未解问题都可以出刊。练习只适用于确有客观答案的材料。

可以直接请 Codex “用 `$jianwei-wang-zengqi` 写一段给修伞铺的短文”，或“用 `$khazix-writer` 把这份试验记录写给朋友看”。不确定选哪种就用 `$jianwei-writing`。只试写不会出刊。自动制作按同一张表读取本地文件，无需联网下载技能。卡兹克的公众号长文有[原版工作法](.agents/skills/khazix-writer/upstream.md)，日更用[见微入口](.agents/skills/khazix-writer/SKILL.md)，保留自己的篇幅、核验和隐私要求。

可选的**独立审稿**让另一个 Codex 会话只读标题和正文文字，指出最想保留与最想跳过的地方。新安装默认关闭。开启会额外用模型额度，最多初审和复审各一次。需要返工时只改一轮，复审未过就保留草稿。作者仍负责查证，程序另做浏览器验收。

## 只用命令行检查站点

在项目根目录运行以下命令。构建只需要 Python 3.9 或以上版本和系统时区数据，已有这些环境时无需额外安装 Python 包。

```sh
python3 -B -m jianwei build
python3 -B -m jianwei check
open index.html
```

最后一行适用于 macOS。其他系统可直接打开生成的首页。阅读、实验、答题和导出都能离线使用。查看外部资料需要网络。

## 制作和维护

推荐使用 Node.js 22+ 和 npm 做浏览器验收。首次安装在项目根目录运行 `npm ci --ignore-scripts`。macOS 已安装 Microsoft Edge 时默认使用它。其他环境执行 `npx playwright install chromium`，也可以指定 `JIANWEI_BROWSER=chromium`。

| 想做什么 | 命令 | 作用范围 |
| --- | --- | --- |
| 调整阅读偏好 | `make preferences` | 打开一次性的本机设置页 |
| 生成本机网站 | `make build` | 依据已验收的源码生成站点，保留本机凭据 |
| 检查站点 | `make check` | 只读比对每期、封面、目录、首页和就绪标记 |
| 核实今天能否阅读 | `make today` | 只认配置时区当天的验收结果 |
| 开始一期 | `make new` | 在工作区填写好日期、下一期号和路径 |
| 预览并核对 | `make preview` | 只写工作区，预览没有就绪标记 |
| 每日执行档案 | `python3 -B -m jianwei audit` | [核对流程、编辑判断和通知结果](docs/automation.md#每日执行档案) |
| 稿件评审 | `make review` 和 `make critic` | 核对自审，按开关独立试读 |
| 出刊 | `make accept` | 复验并归档当天新稿，更新本地站点 |
| 全面检查 | `make verify` | 单元测试、站点比对、全刊浏览器测试、临时出刊演练 |

没有 Make 时，`verify` 以外的上表命令均可用 `python3 -B -m jianwei 命令名`。生成流程、复核责任和故障恢复见[出刊手册](docs/authoring.md)。`make verify` 不要求今天有新刊。

## 项目地图

| 位置 | 维护方式 |
| --- | --- |
| [PRODUCT.md](PRODUCT.md) | 给读者提供什么体验，哪些约定要保留 |
| [daily-prompt.md](daily-prompt.md) · [写作参考](.agents/skills/jianwei-writing/SKILL.md) | 每天如何选题、查证、挑写法、试读和验收 |
| `content/` | 每期原稿、元数据、可选封面、验收记录。按日期归档 |
| [jianwei/](jianwei/) | 读取原稿、检查版本和关联、构建站点、核验当日入口 |
| [shared/](shared/) | 首页、偏好页、选题与读感组件和可选的本机反馈服务 |
| [tests/](tests/) | 可复用测试。浏览器使用独立上下文，服务测试使用临时目录和端口 |

## 哪些东西只留在本机

- `workspace/` 放每日执行档案、研究记录、草稿、预览和测试证据。`learner-profile.md`、`data/editor-preferences.md`、`data/learning-history.json` 和 `data/feedback/` 是私有信息。每日选题前会读取本机的长期选题偏好。迁移时请单独备份这份配置，缺少它仍能从源码还原网站。
- `articles/`、`data/reading/` 下的网页含本机反馈凭据。`data/.feedback-keys/` 保存对应凭据。两者及根首页、生成的目录和封面均由 [.gitignore](.gitignore) 排除。请勿对外分享整个项目目录或强制将这些文件加入 Git。
- 迁移时先对私有资料单独做本地备份。只迁移源码可以生成新站，无法恢复原设备的反馈和浏览器答题记录。需要保留的答题记录请从原浏览器导出。
- 选题反馈和读感可以通过本机 `127.0.0.1:49736` 同步。已有 `local.jianwei.feedback` 登录服务时无需重复启动，更新服务代码后需重启对应服务。新环境如需同步，可在项目根目录另开终端运行 `python3 -B shared/feedback_service.py`。服务离线时，读感可以导出到本机 `data/feedback/`。运行 `python3 -B shared/feedback.py` 可只读查看已同步的有效选题反馈。

## 开源分发

使用 `make dist` 生成独立的源码 ZIP 和同名 `.zip.sha256` 校验文件，清单见 [release-files.txt](tools/release-files.txt)。只分发这个包，勿将个人工作区的 Git 历史直接公开。许可范围见 [NOTICE.md](NOTICE.md)。

默认仅离线阅读。只有主动选择并确认自动模式才准备定时写作环境。联网写作会将上下文交给模型，详见自动化指南。
