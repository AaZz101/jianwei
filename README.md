<h1 align="center">
  <img src="docs/jianwei.svg" width="232" alt="见微 · 每日认知探索">
</h1>

<p align="center">一份可以离线读的中文科普杂志。按你的兴趣选题，每天写一篇，送到桌面。</p>

<p align="center">
  <strong><a href="https://github.com/AaZz101/jianwei/releases/download/v0.6.0/jianwei-0.6.0.zip">下载 v0.6.0 ZIP</a></strong> ·
  <a href="https://github.com/AaZz101/jianwei/releases/download/v0.6.0/jianwei-0.6.0.zip.sha256">SHA-256</a> ·
  <a href="CHANGELOG.md">更新日志</a>
</p>

## 先翻两页

解压后用浏览器打开，免安装、免登录。

- **[一座山的背面](examples/essay/index.html)**　纸一折，铅笔就有了山洞。<br>
  `examples/essay/index.html`
- **[那两只鸭子还在接吻](examples/duck/index.html)**　转个身，你记住的是右边，还是鸭子？<br>
  `examples/duck/index.html`

有的题材适合讲故事，有的只需要一张图。见微会回看前几期，参考 [13 种写法](.agents/skills/jianwei-writing/SKILL.md)，随题材换个讲法。练习随时可以跳过。

## 办一份自己的杂志

安装 **Python 3.9+** 后，在解压目录运行以下命令。macOS 也可直接双击 `打开见微.command`。

```sh
python3 -B -m jianwei desktop
```

Windows 可把 `python3` 换成 `python`。缺少时区数据时，运行 `python -m pip install tzdata`。

1. **打开期刊**　第一次打开会建立本地书架。以后可以搜索、收藏、沿知识地图回读，或导出单篇带到手机上。
2. **设置阅读偏好**　选好篇幅和难度，告诉见微想读什么、想避开什么。是否参考读感、作答和个人画像，由你决定。
3. **设置自动写作**　按[自动化指南](docs/automation.md)启用日程。默认 08:30 制作、09:30 通知。想知道今天为什么选这篇，打开「今日执行档案」。

自动写作需联网，默认使用 Codex。请准备 Node.js 22+、npm 和已登录的 Codex 账号。写作会消耗额度，开启独立审稿还会额外调用模型。

**从 v0.5.0 升级**　先备份旧目录，再按[升级说明](CHANGELOG.md#从-050-解压版升级)操作。已有 Codex 应用日程的用户要更新原来的两条任务指令，保留时间和通知设置。

**分享文章**　请用「导出手机阅读文件」。站内网页含本机反馈凭据，请勿直接分享网页或整个工作目录。

[本机书桌](docs/desktop.md) · [设置指南](docs/settings.md) · [出刊手册](docs/authoring.md) · [参与贡献](CONTRIBUTING.md) · [安全与隐私](SECURITY.md) · [MIT 许可](LICENSE)
