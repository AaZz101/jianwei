<h1 align="center">
  <img src="docs/jianwei.svg" width="232" alt="见微 · 每日认知探索">
</h1>

<p align="center">一份按你的好奇心选题的中文科普杂志。可以离线读，也可以每天收到一篇新文章。</p>

<p align="center">
  <strong><a href="https://github.com/AaZz101/jianwei/releases/download/v0.6.0/jianwei-0.6.0.zip">下载 v0.6.0 ZIP</a></strong> ·
  <a href="https://github.com/AaZz101/jianwei/releases/download/v0.6.0/jianwei-0.6.0.zip.sha256">SHA-256</a> ·
  <a href="CHANGELOG.md">更新日志</a>
</p>

## 先翻两页

下载 ZIP，解压后用浏览器打开任意一篇。免安装，免登录。

- **《一座山的背面》**　纸一折，铅笔就有了山洞。把纸翻过来，山洞去哪儿了？<br>
  `examples/essay/index.html`
- **《那两只鸭子还在接吻》**　转个身，换张桌子，你还能把三只玩具摆回原样吗？<br>
  `examples/duck/index.html`

有时是一个故事，有时是一张能动手摆弄的图。见微会回看前几期，参考 [13 种写法](.agents/skills/jianwei-writing/SKILL.md)，随题材换个讲法。碰到练习，随时可以跳过。

## 打开本机书桌

想收藏文章或每天收新刊，再安装 **Python 3.9+**。在解压目录运行以下命令，macOS 也可双击 `打开见微.command`。

```sh
python3 -B -m jianwei desktop
```

Windows 可把 `python3` 换成 `python`。缺少时区数据时，运行 `python -m pip install tzdata`。

点 **「打开期刊」** 建立书架。在 **「设置阅读偏好」** 里选好感兴趣的话题、想避开的内容和每次阅读的时长。

分享文章请用「导出手机阅读文件」。站内网页含本机反馈凭据，请勿直接分享网页或整个工作目录。

## 每天收一篇新文章（可选）

自动写作需要联网、Node.js 22+ 和 npm。默认使用 Codex，需要登录并消耗额度。开启独立审稿会额外调用模型。

在书桌展开 **「设置自动写作」**，选择运行方式和时间，点「应用日程」。默认每天 08:30 开始制作，09:30 通知。

- **本机定时**（macOS、Linux）　通过验收后，系统会发出桌面通知。
- **Codex 应用**（支持 Windows）　把弹出的指令粘贴到 Codex 应用，确认创建日程后才会生效。

想知道今天为什么选了这篇？打开书桌里的「今日执行档案」。详细配置见[自动化指南](docs/automation.md)。

[本机书桌](docs/desktop.md) · [设置指南](docs/settings.md) · [出刊手册](docs/authoring.md) · [参与贡献](CONTRIBUTING.md) · [安全与隐私](SECURITY.md) · [MIT 许可](LICENSE)
