"""Build development desktop packages from the public manifest and clean runtimes."""
from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jianwei import brand

WINDOWS = "cda80a9b1e75c0f1b4f9872ca1b417f0d19bce32facc811aea9180e70fad5fb9"
TZDATA = "0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec"


def project(dest):
    for name in (ROOT/"tools/release-files.txt").read_text(encoding="utf-8").splitlines():
        src = ROOT/name
        if (src.resolve()!=src or ROOT not in src.parents or name.startswith(
                ("data/","articles/","content/","workspace/","node_modules/",".env",".git/","shared/covers/","dist/"))
                or name in ("learner-profile.md","index.html") or re.search(
                    rb"(?<![0-9a-f])[0-9a-f]{48}(?![0-9a-f])|-----BEGIN [A-Z ]*PRIVATE KEY-----",src.read_bytes())):
            raise ValueError("拒绝打包 "+name)
        path = dest/name
        path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src,path)
        if name.endswith(".command"):
            path.chmod(0o755)


def windows(tmp,output,options):
    source = tmp/"Jianwei"
    project(source)
    runtime = source/"runtime"
    for path,digest in [(options.windows,WINDOWS),(options.tzdata,TZDATA)]:
        if not path or sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError("请提供文档指定的 Windows Python 和 tzdata 文件")
        with zipfile.ZipFile(path) as archive:
            archive.extractall(runtime)
    (runtime/"python314._pth").write_text("python314.zip\n.\n..\n",encoding="ascii")
    brand.windows_icon(runtime/"Jianwei.ico")
    subprocess.run([options.makensis,"-V2","-DSOURCE="+str(source),"-DOUTPUT="+str(output),
                    str(ROOT/"tools/windows.nsi")],check=True)


LAUNCHER = r'''
#import <Cocoa/Cocoa.h>
int main(int argc, const char *argv[]) {
 @autoreleasepool {
    NSString *resources = NSBundle.mainBundle.resourcePath;
    NSString *home = [NSProcessInfo.processInfo.environment objectForKey:@"HOME"];
    NSString *dest = [home stringByAppendingPathComponent:@"Library/Application Support/Jianwei"];
    NSFileManager *fm = NSFileManager.defaultManager;
    NSError *error = nil;
    BOOL test = argc > 1 && !strcmp(argv[1],"--self-test");
    if (![fm fileExistsAtPath:dest]) {
        NSString *parent = dest.stringByDeletingLastPathComponent;
        NSString *tmp = [parent stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
        if (![fm createDirectoryAtPath:parent withIntermediateDirectories:YES attributes:nil error:&error] ||
            ![fm copyItemAtPath:[resources stringByAppendingPathComponent:@"Project"] toPath:tmp error:&error] ||
            ![fm moveItemAtPath:tmp toPath:dest error:&error]) {
            [fm removeItemAtPath:tmp error:NULL];
            if (!test) [[NSAlert alertWithError:error] runModal];
            return 1;
        }
    }
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:[dest stringByAppendingPathComponent:@"runtime/bin/python3"]];
    task.currentDirectoryURL = [NSURL fileURLWithPath:dest];
    NSMutableDictionary *env = NSProcessInfo.processInfo.environment.mutableCopy;
    env[@"PATH"] = [NSString stringWithFormat:@"%@/runtime/bin:/opt/homebrew/bin:/usr/local/bin:%@",dest,env[@"PATH"]];
    env[@"PYTHONNOUSERSITE"] = @"1";
    [env removeObjectForKey:@"PYTHONPATH"];
    [env removeObjectForKey:@"PYTHONHOME"];
    task.environment = env;
    task.arguments = @[@"-B",@"-X",@"utf8",@"-m",@"jianwei",test ? @"build" : @"desktop"];
    if (![task launchAndReturnError:&error]) {
        if (!test) [[NSAlert alertWithError:error] runModal];
        return 1;
    }
    [task waitUntilExit];
    return task.terminationStatus;
 }
}
'''


def mac(tmp,output,options):
    app = tmp/"见微.app"
    base = app/"Contents"
    project_dir = base/"Resources/Project"
    project(project_dir)
    runtime = project_dir/"runtime"
    (runtime/"bin").mkdir(parents=True)
    interpreter = options.mac/"bin/python3.12"
    if "arm64" not in subprocess.check_output(["file",str(interpreter)],text=True):
        raise ValueError("需要 Apple Silicon 版 Python 3.12")
    shutil.copy(interpreter,runtime/"bin/python3")
    # The standalone build statically links libpython. Omit third-party site packages.
    shutil.copytree(options.mac/"lib/python3.12",runtime/"lib/python3.12",
        ignore=shutil.ignore_patterns("site-packages","__pycache__","*.pyc","test","tests",
                                     "idlelib","ensurepip","tkinter","_tkinter*","config-*"))
    # uv expands the install prefix in sysconfig. Resolve that prefix on the
    # recipient's computer instead of shipping the build machine's paths.
    for config in (runtime/"lib/python3.12").glob("_sysconfigdata_*.py"):
        text = config.read_text(encoding="utf-8")
        for path in (options.mac.absolute(),options.mac.resolve()):
            text = text.replace(str(path),"@RUNTIME_PREFIX@")
        config.write_text(text+"""
import sys
build_time_vars = {k: v.replace("@RUNTIME_PREFIX@",sys.prefix) if isinstance(v,str) else v
                   for k,v in build_time_vars.items()}
""",encoding="utf-8")
    for path in runtime.rglob("*"):
        if path.is_symlink() or (path.is_file() and str(Path.home()).encode() in path.read_bytes()):
            raise ValueError("运行时中存在构建机路径，请使用全新安装的 Python")
    brand.mac_icon(base/"Resources/Jianwei.icns")
    (base/"MacOS").mkdir()
    (base/"Info.plist").write_bytes(plistlib.dumps(dict(CFBundleIdentifier="org.jianwei.desktop",
        CFBundleExecutable="Jianwei",CFBundleIconFile="Jianwei.icns",CFBundleName="见微",CFBundlePackageType="APPL",
        CFBundleVersion="1",CFBundleShortVersionString=json.loads((ROOT/"package.json").read_text())["version"],
        LSUIElement=True)))
    source = tmp/"launcher.m"
    source.write_text(LAUNCHER)
    subprocess.run(["clang","-fobjc-arc","-framework","Cocoa","-arch","arm64",str(source),
                    "-o",str(base/"MacOS/Jianwei")],check=True)
    subprocess.run(["codesign","--force","--deep","--sign","-",str(app)],check=True)
    subprocess.run(["codesign","--verify","--deep","--strict",str(app)],check=True)
    home = tmp/"private test"
    subprocess.run([str(base/"MacOS/Jianwei"),"--self-test"],check=True,env=dict(os.environ,HOME=str(home)))
    root = home/"Library/Application Support/Jianwei"
    subprocess.run([str(root/"runtime/bin/python3"),"-B","-m","jianwei","check"],cwd=root,check=True)
    subprocess.run(["ditto","-c","-k","--norsrc","--keepParent",str(app),str(output)],check=True)


if __name__=="__main__":
    parser = ArgumentParser()
    parser.add_argument("--mac",type=Path,help="clean uv-managed Apple Silicon Python 3.12 installation")
    parser.add_argument("--windows",type=Path,help="official CPython 3.14.4 x64 embedded ZIP")
    parser.add_argument("--tzdata",type=Path)
    parser.add_argument("--makensis",default="makensis")
    args = parser.parse_args()
    if bool(args.mac)==bool(args.windows):
        parser.error("choose one target")
    dest = ROOT/"dist"/("Jianwei-macOS-arm64-preview.zip" if args.mac else "Jianwei-Windows-x64-preview.exe")
    if dest.resolve()!=dest:
        raise ValueError("拒绝写入链接")
    dest.parent.mkdir(exist_ok=True)
    with TemporaryDirectory() as temp:
        out = Path(temp)/dest.name
        (mac if args.mac else windows)(Path(temp),out,args)
        shutil.copyfile(out,dest)
    proof = dest.with_suffix(dest.suffix+".sha256")
    if proof.resolve()!=proof:
        raise ValueError("拒绝写入链接")
    proof.write_text(sha256(dest.read_bytes()).hexdigest()+"  "+dest.name+"\n",encoding="ascii")
    print(dest)
