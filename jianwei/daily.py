"""The two Codex app jobs share production with the local timer, never a third job."""
from contextlib import contextmanager
from datetime import datetime, timedelta
import subprocess
import time
from zoneinfo import ZoneInfo

from . import audit, automatic, critic, progress, site
from .editions import read_json, require
from .settings import load


DELIVERY = {
    "waiting":"今日文章已通过验收，等待应用通知任务。",
    "codex":"今日文章已交给 Codex 输出，无法确认横幅是否显示。",
    "native":"今日文章已交给系统通知，无法确认横幅是否显示。",
    "uncertain":"今日文章已就绪，无法确认系统是否已接收，未重复发送。",
    "failed":"今日文章已就绪，系统通知失败，请从首页阅读。",
}


def now(root):
    return datetime.now(ZoneInfo(load(root)["timezone"]))


def enabled(root):
    # Existing app jobs can predate the setup wizard. tick itself defers to them.
    return automatic.plan(root)["mode"] != "desktop" or automatic.scheduler.existing_app(root)


def check_day(root, stamp):
    require(now(root).date().isoformat()==stamp, "日期已变化，未继续处理往期。")
    require(enabled(root), "已切换到本机定时器，应用任务停止。")


@contextmanager
def lock(path, *, wait=False):
    require(path.resolve()==path, "调度锁路径无效")
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with path.open("a") as handle:
        for attempt in range(101):
            try:
                critic.lock_file(handle)
                break
            except BlockingIOError:
                if not wait or attempt==100:
                    raise
                time.sleep(.05)
        yield


def state_for(root, stamp):
    path = root/"data/daily-state.json"
    require(path.resolve()==path, "调度状态不能使用链接")
    state = read_json(path) if path.exists() else {}
    require(isinstance(state,dict), "调度状态损坏，请核对 data/daily-state.json")
    return state if state.get("date")==stamp else dict(date=stamp,owner="app")


def result(root, stamp, status, detail, delivery="waiting"):
    audit.event(root,stamp,status,detail,delivery=delivery)
    return dict(date=stamp,status=status,detail=detail,delivery=delivery)


def receipt(path, stamp):
    require(path.resolve()==path,"交付记录不能使用链接")
    row = read_json(path) if path.exists() else dict(date=stamp,delivery="waiting")
    require(isinstance(row,dict) and row.get("date")==stamp and row.get("delivery") in
            ("waiting","pending","codex","native","failed","uncertain"),"交付记录异常，已停止重复通知")
    return row


def dispatch(root):
    """Return article fields exactly once, only while the current edition verifies."""
    stamp = now(root).date().isoformat()
    audit.event(root,stamp,"dispatch_wake","应用通知任务已启动。")
    try:
        if not enabled(root):
            return result(root,stamp,"skipped","由本机定时器负责通知。")
        response = handoff(root,stamp)
        if response.get("verified"):
            # A finished producer has released timer.lock. An active one reads the
            # delivery receipt itself. Never block the app waiting for that producer.
            try:
                with lock(root/"data/timer.lock"):
                    state = state_for(root,stamp)
                    if state.get("owner")=="app" and now(root).date().isoformat()==stamp:
                        state.pop("retry_at",None)
                        state.update(attempted=True,phase="ready",status=DELIVERY["codex"],sent=True)
                        automatic.save_state(root,state)
            except BlockingIOError:
                pass
            except (ValueError,OSError):
                audit.event(root,stamp,"state_failed","交付记录已保存，制作状态未能同步。")
        return response
    except (ValueError,OSError) as exc:
        return result(root,stamp,"failed",automatic.describe_failure(exc)[0])


def report(root, stamp, delivery, ready):
    # A broken optional progress page must not swallow an already reserved handoff.
    try:
        progress.record(root,stamp,5 if delivery in ("codex","native") else 4,DELIVERY[delivery],ready)
    except (OSError,ValueError,KeyError,TypeError):
        audit.event(root,stamp,"progress_failed","进度页未能更新，保留本次交付记录。")


def handoff(root,stamp):
    work = site.work_dir(root,stamp)
    path = work/"dispatch.json"
    # Check and defer under the same short lock the producer takes after publishing.
    # The notification job never waits for writing, browser checks or retry sleeps.
    with lock(work/"dispatch.lock",wait=True):
        check_day(root,stamp)
        row = receipt(path,stamp)
        if row["delivery"] in ("codex","native","uncertain"):
            return result(root,stamp,"skipped","已有交付记录，不重复通知。",row["delivery"])
        if state_for(root,stamp).get("sent"):
            return result(root,stamp,"skipped","本机已有交付记录，不重复通知。","native")
        try:
            ready = site.verify(root,stamp)
        except (OSError,ValueError):
            check_day(root,stamp)
            if row["delivery"]=="waiting":
                row.update(delivery="pending")
                site.write(path,site.dump(row))
            if row["delivery"]=="failed":
                return result(root,stamp,"pending","当期未就绪，系统补推次数已用完。","failed")
            return result(root,stamp,"pending","当期尚未通过核验，已登记就绪后补推。","pending")
        check_day(root,stamp)
        row.update(delivery="codex")
        site.write(path,site.dump(row))
        audit.event(root,stamp,"codex_handoff",DELIVERY["codex"])
        report(root,stamp,"codex",ready)
        return dict(ready,delivery="codex",detail=DELIVERY["codex"])


def fallback(root, stamp, ready, sent):
    """Claim before calling the OS. A crash after that point means delivery is unknown."""
    work = site.work_dir(root,stamp)
    path = work/"dispatch.json"
    while True:
        with lock(work/"dispatch.lock",wait=True):
            check_day(root,stamp)
            row = receipt(path,stamp)
            if sent:
                return "codex" if row["delivery"]=="codex" else "native"
            if row["delivery"]=="waiting":
                report(root,stamp,"waiting",ready)
                return "waiting"
            if row["delivery"]!="pending":
                return row["delivery"]
            delay = (datetime.fromisoformat(row["next"])-now(root)).total_seconds() if row.get("next") else 0
            if delay<=0:
                ready = site.verify(root,stamp)
                check_day(root,stamp)
                attempt = row.get("attempts",0)+1
                require(1<=attempt<=len(automatic.BACKOFF)+1,"系统补推次数已用完。")
                row = dict(date=stamp,delivery="uncertain",attempts=attempt)
                site.write(path,site.dump(row))
        if delay>0:
            pause(root,stamp,delay)
            continue
        audit.event(root,stamp,"native_attempt","正在将迟到的当期交给系统通知。",attempt=attempt)
        try:
            automatic.desktop("见微 · "+ready["title"],ready["intro"],root=root,day=stamp)
        except subprocess.TimeoutExpired:
            audit.event(root,stamp,"native_uncertain","通知工具超时，无法确认是否已接收，不重复发送。")
            return "uncertain"
        except (OSError,subprocess.CalledProcessError):
            current = now(root)
            retry = current+timedelta(minutes=automatic.BACKOFF[attempt-1]) if attempt<=len(automatic.BACKOFF) else None
            if retry and retry.date().isoformat()==stamp:
                row.update(delivery="pending",next=retry.isoformat())
            else:
                row.update(delivery="failed")
        else:
            row.update(delivery="native")
        with lock(work/"dispatch.lock",wait=True):
            site.write(path,site.dump(row))
        if row["delivery"]=="pending":
            audit.event(root,stamp,"native_retry","系统通知调用失败，稍后重试。",retry_at=row["next"])
            continue
        if row["delivery"]=="failed":
            audit.event(root,stamp,"native_failed","系统通知未成功，今日停止补推。")
        else:
            audit.event(root,stamp,"native_handoff","已交给系统通知，无法确认横幅是否显示。")
        return row["delivery"]


def pause(root, stamp, seconds):
    require(0<seconds<=max(automatic.BACKOFF)*60+1,"重试时间异常，已停止。")
    started = now(root)
    time.sleep(seconds)
    check_day(root,stamp)
    require((now(root)-started).total_seconds()+1>=seconds,"等待过程中时钟发生变化，请稍后重试。")


def produce(root, *, resume=False):
    stamp = now(root).date().isoformat()
    audit.event(root,stamp,"produce_wake","应用制作任务已启动。",resume=resume)
    try:
        if not enabled(root):
            return result(root,stamp,"skipped","由本机定时器负责制作。")
        with lock(root/"data/timer.lock"):
            return run(root,stamp,resume)
    except BlockingIOError:
        return result(root,stamp,"skipped","已有任务在处理当期，未重复启动。")
    except KeyboardInterrupt:
        audit.event(root,stamp,"interrupted","应用任务中断，保留进度和已用额度。")
        raise
    except (ValueError,OSError) as exc:
        return result(root,stamp,"failed",automatic.describe_failure(exc)[0])


def run(root, stamp, resume):
    state = state_for(root,stamp)
    if resume:
        require(state.get("owner")=="app" and state.get("snapshot")
                and state.get("phase") in ("reader","browser") and not state.get("sent"),
                "没有可继续的当日自动草稿，未启动新写作。")
    while True:
        check_day(root,stamp)
        try:
            ready = site.verify(root,stamp)
            break
        except (ValueError,OSError):
            if any((root/name/stamp).exists() for name in ("content","articles")):
                return result(root,stamp,"failed","已有当日归档或成品但核验未通过，请核对归档与首页，未覆盖。")
        if state.get("sent") or state.get("owner")!="app":
            return result(root,stamp,"skipped","已有其他流程处理过当期，未重复制作。")
        due = state.get("retry_at")
        if not resume and state.get("attempted") and not due:
            return result(root,stamp,"skipped","今日已尝试过制作。请核对进度和草稿，未重复调用模型。")
        if due and not resume:
            delay = (datetime.fromisoformat(due)-now(root)).total_seconds()
            if delay>0:
                pause(root,stamp,delay)
                continue
        work = site.work_dir(root,stamp)
        if not state.get("snapshot") and ((work/"draft").exists() or any((work/name).exists() for name in automatic.FILES)):
            return result(root,stamp,"skipped","已有当日草稿或编辑记录，请人工核对，未开始新写作。")
        state.pop("retry_at",None)
        state.update(attempted=True,status="应用正在制作")
        automatic.save_state(root,state)
        try:
            if state.get("snapshot"):
                automatic.finish(root,stamp,state,load(root))
            else:
                require(not resume and state.get("phase","writer")=="writer","无可恢复的写作记录。")
                progress.record(root,stamp,0)
                automatic.writer(root,stamp,state)
            check_day(root,stamp)
            state["phase"]="verify"
            ready = site.verify(root,stamp)
            break
        except Exception as exc:
            automatic.stopped(root,state,now(root),exc,manual=resume)
            if not state.get("retry_at"):
                return result(root,stamp,"failed",state["status"])
            audit.event(root,stamp,"produce_retry","制作遇到临时故障，保留进度后重试。",
                        phase=state.get("phase","writer"),retry_at=state["retry_at"],retry=state["retries"])
    check_day(root,stamp)
    state.pop("retry_at",None)
    state.update(attempted=True,phase="ready",status="验收通过")
    automatic.save_state(root,state)
    delivery = fallback(root,stamp,ready,state.get("sent"))
    detail = DELIVERY[delivery]
    check_day(root,stamp)
    if delivery!="waiting":
        state.update(sent=delivery in ("native","codex"),status=detail)
        automatic.save_state(root,state)
        report(root,stamp,delivery,ready)
    return result(root,stamp,"ready",detail,delivery)
