"""Local, optional setup. Never mix private preferences into generated HTML."""
import re
import subprocess
from .install import node_ready
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .editions import require, read_json

DEFAULTS = dict(version=1, subtitle="每日认知探索", timezone="Asia/Shanghai",
                minutes=4, level="通识", interests="", exclude="", style="随材料变化",
                history=False, feedback=False, provider="codex", browser="auto", critic=False, pace="随材料变化", practice="随材料选择")


def validate(cfg):
    require(isinstance(cfg, dict) and set(cfg) == set(DEFAULTS), "配置字段不匹配，请对照设置说明")
    for key, default in DEFAULTS.items():
        require(type(cfg[key]) is type(default), f"{key} 类型错误")
        if isinstance(default, str):
            value = cfg[key]
            require(value.isprintable() and len(value) <= 200, f"{key} 请填 200 字以内的单行文本")
    require(cfg["version"] == 1, "不支持的配置版本")
    require(1 <= len(cfg["subtitle"].strip()) <= 12, "副标题限 1 到 12 字")
    require(1 <= cfg["minutes"] <= 30, "阅读时长应为 1 到 30 分钟")
    require(cfg["level"] in ("入门", "通识", "进阶"), "难度请选择入门、通识或进阶")
    require(cfg["browser"] in ("auto", "chromium", "msedge", "chrome"), "浏览器选项无效")
    require(cfg["pace"] in ("随材料变化","短读","接近设定时长","周末长读"), "篇幅偏好无效")
    require(cfg["practice"] in ("随材料选择","只阅读","偏好练习"), "练习偏好无效")
    require(cfg["provider"] in ("codex","compatible"), "写作服务无效")
    zone = cfg["timezone"]
    require(re.fullmatch(r"(?:UTC|[A-Za-z]+/[A-Za-z0-9_+/-]+)", zone), "时区格式错误")
    try:
        ZoneInfo(zone)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError("找不到这个时区，请使用 Asia/Shanghai 等 IANA 时区名") from exc
    return cfg


def location(root):
    path = root / "data/settings.json"
    require(path.resolve() == path and not path.is_symlink(), "配置路径不能使用链接")
    return path


def load(root):
    path = location(root)
    if path.exists():
        cfg = read_json(path)
        if isinstance(cfg,dict):
            for key in ("critic","pace","practice","provider","feedback"):
                cfg.setdefault(key, DEFAULTS[key])
        return validate(cfg)
    # Old personal installations already used the local learner profile.
    return dict(DEFAULTS, history=(root / "learner-profile.md").is_file())


def local_day(root):
    return datetime.now(ZoneInfo(load(root)["timezone"])).date().isoformat()


def wizard(root, ask=input):
    from .site import dump, write
    from .automatic import choose, configure, prepare_mode
    path = location(root)
    cfg = load(root)
    print("见微 · 本机设置    回车保留当前值，输入 - 清空兴趣或排除项，Ctrl+C 取消")
    print("已找到 Node.js 22+ 和 npm，可启用自动写作。" if node_ready() else
          "未找到 Node.js 22+ 和 npm。仍可手动阅读，自动写作可在 https://nodejs.org/ 安装后启用。")
    print("偏好保存在本机 data/ 目录。请勿填写密钥或身份信息。")
    if (root / "data/editor-preferences.md").exists():
        print("已有本机长期选题规则，仍然生效。新增排除项与它合并。")

    def field(key, prompt, options=None):
        while True:
            choices = "  ".join(f"{i} {v}" for i, v in enumerate(options, 1)) if options else ""
            current = cfg[key]
            shown = ("是" if current else "仅选题和读感" if cfg["feedback"] else "否") if key == "history" else current
            raw = ask(f"{prompt} {choices} [{shown or '无'}] ").strip()
            if not raw:
                return
            try:
                if options:
                    require(raw in [str(i) for i in range(1, len(options)+1)], "请输入对应序号")
                    raw = options[int(raw)-1]
                if key == "minutes":
                    require(raw.isdecimal() and len(raw) <= 2, "请输入整数分钟")
                    raw = int(raw)
                if key == "history":
                    cfg["feedback"] = raw == "仅选题和读感"
                    raw = raw == "是"
                if raw == "-" and key in ("interests", "exclude"):
                    raw = ""
                validate(dict(cfg, **{key: raw}))
                cfg[key] = raw
                return
            except ValueError as exc:
                print(exc)

    print("\n1/5  站点 · 只有副标题和时区用于首页")
    field("subtitle", "首页副标题，最多 12 字")
    field("timezone", "出刊时区，例如 Asia/Shanghai、Europe/Paris、UTC")
    print("\n2/5  阅读 · 只影响今后的编辑建议")
    field("minutes", "希望每天读几分钟")
    field("level", "起步难度", ["入门", "通识", "进阶"])
    field("style", "更喜欢怎样讲，例如先看实验、短文直说，或随材料变化")
    print("\n3/5  选题与隐私 · 多个主题用逗号分开")
    field("interests", "感兴趣的主题")
    field("exclude", "避开的主题和案例")
    field("history", "允许编辑参考个人画像、对话、反馈和作答记录吗", ["否", "是", "仅选题和读感"])
    print("\n4/5  浏览器 · 只用于制作验收，阅读无需安装")
    field("browser", "验收浏览器", ["auto", "chromium", "msedge", "chrome"])
    schedule = choose(root, ask)
    print(f"\n见微 · {cfg['subtitle']}   {cfg['timezone']}   {cfg['browser']}")
    print(f"{cfg['minutes']} 分钟 · {cfg['level']} · {cfg['style']}")
    print("兴趣", cfg["interests"] or "不限", "  排除", cfg["exclude"] or "无",
          "  参考个人记录", "是" if cfg["history"] else "仅选题和读感" if cfg["feedback"] else "否")
    print("定时模式",schedule["mode"], (schedule["start"]+" 制作 · "+schedule["notify"]+" 通知") if schedule["mode"]!="manual" else "")
    if ask("保存设置并应用所选模式？[y/N] ").strip().lower() not in ("y", "yes", "是"):
        print("已取消，没有写入。")
        return False
    if schedule["mode"] != "manual":
        require(node_ready(),
                "未保存设置。请先安装 Node.js 22+ 和 npm，或重跑 setup 选择手动阅读")
    validate(cfg)
    prepare_mode(root, schedule, cfg["browser"])
    previous = path.read_bytes() if path.exists() else None
    front = root/"index.html"
    old_page = front.read_bytes() if front.is_file() and front.resolve()==front else None
    write(path, dump(cfg))
    try:
        configure(root,schedule)
    except (OSError, ValueError, subprocess.SubprocessError, KeyboardInterrupt):
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            write(path, previous)
        if old_page is not None:
            write(front, old_page)
        raise
    print("更多选项（篇幅、练习、独立审稿）可运行 python3 -B -m jianwei preferences。")
    print("已保存。"+("运行 python3 -m jianwei build 更新首页。" if schedule["mode"]=="manual" else "站点已构建。"))

    return True
