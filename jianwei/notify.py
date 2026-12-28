"""Desktop notification adapters. Titles and text are passed as separate arguments."""
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import brand, site


def helper(root):
    return root/"data/见微.app/Contents/MacOS/Jianwei"


def prepare(root):
    if sys.platform != "darwin":
        return
    binary = helper(root)
    if binary.is_file() and binary.resolve()==binary:
        return
    if not shutil.which("clang") or not (root/"shared/notify.m").is_file():
        print("系统没有可用编译工具，将使用系统脚本通知。")
        return
    try:
        with TemporaryDirectory(dir=root/"data") as tmp:
            app = Path(tmp)/"见微.app"
            exe = app/"Contents/MacOS/Jianwei"
            exe.parent.mkdir(parents=True)
            info = dict(CFBundleIdentifier="org.jianwei.reader.notifications",
                        CFBundleExecutable="Jianwei", CFBundleName="见微", CFBundleDisplayName="见微",
                        CFBundleIconFile="Jianwei.icns", CFBundleVersion="1", CFBundlePackageType="APPL", LSUIElement=True)
            brand.mac_icon(app/"Contents/Resources/Jianwei.icns")
            site.write(app/"Contents/Info.plist",plistlib.dumps(info))
            subprocess.run(["/usr/bin/clang","-fobjc-arc","-Wno-deprecated-declarations",
                            "-framework","Cocoa",str(root/"shared/notify.m"),"-o",str(exe)],
                           check=True, capture_output=True,timeout=60)
            subprocess.run(["/usr/bin/codesign","--sign","-",str(app)],check=True,
                           capture_output=True,timeout=15)
            app.rename(root/"data/见微.app")
        print("「见微」通知组件已就绪。请允许系统通知。")
    except (OSError,subprocess.SubprocessError):
        print("无法构建通知组件，改用系统脚本通知。")


def desktop(title, body, *, root=None, day=""):
    root = root or Path(__file__).resolve().parents[1]
    body = " ".join(body.split())
    if len(body)>100:
        body = body[:99]+"…"
    if sys.platform=="darwin":
        binary = helper(root)
        cfg = root/"data/automation.json"
        if (cfg.exists() and site.read_json(cfg).get("native") and
                binary.is_file() and binary.resolve()==binary):
            try:
                result = subprocess.run([str(binary),title,body,day],capture_output=True,timeout=10)
                if result.returncode==0:
                    return "见微"
            except (OSError,subprocess.SubprocessError):
                pass
        script = 'on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run'
        cmd = ["osascript","-e",script,"--",title,body]
    else:
        cmd = ["notify-send","--app-name=见微"]
        try:
            icon = root/"data/jianwei.svg"
            site.write(icon, brand.artwork("tab"))
            cmd.extend(["--icon",str(icon)])
        except (OSError, ValueError):
            pass  # The text notification still works on a read-only volume.
        cmd.extend(["--",title,body])
    subprocess.run(cmd,check=True,timeout=15)
    return "系统通知"
