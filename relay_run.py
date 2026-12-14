"""Local relay settings and a bounded two-design trial."""
from datetime import datetime
import json
import os
import queue
import threading
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit

from autoverifix.agents.session import atomic
from autoverifix.cases import ROOT, FIXTURES, load_case
from autoverifix.runner import Settings, execute_case
from autoverifix import relay_store

TASKS = ("sat2", "fsm")


def configure(url, model, key):
    url, model, key = url.strip().rstrip("/"), model.strip(), key.strip()
    parts = urlsplit(url)
    if (parts.scheme != "https" or not parts.hostname or parts.username or parts.password
            or parts.query or parts.fragment or not url.isascii() or any(c.isspace() for c in url)):
        raise ValueError("请输入 HTTPS 接口地址，不要附加密钥或查询参数。")
    if not model or not key or not key.isascii() or any(c.isspace() for c in key):
        raise ValueError("请填写模型 ID 和有效密钥。")
    if model == key or key in url or model.startswith("sk-"):
        raise ValueError("密钥只能填入最后一个输入框。")
    if not parts.path:
        url += "/v1"
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    return url, model, key


def trial(url, model, key, root, status, tasks=TASKS):
    for var in list(os.environ):
        if var.startswith("AVF_") and var.endswith("_MODEL"):
            del os.environ[var]
    os.environ.update(AVF_ENDPOINT=url, AVF_MODEL=model, AVF_API_KEY=key)
    report = {"model": model, "status":"running", "results": {}}
    try:
        atomic(root/"trial.json",report)
        for task in tasks:
            status.put(("progress", f"正在运行 {task}，无需操作…"))
            case = load_case(FIXTURES/task/"case.json",with_replay=False)
            result = execute_case(case, root/task, Settings(source="api",review=False,
                                  attempts=4,max_updates=1))
            report["results"][task] = result
            atomic(root/"trial.json",report)
        report["status"] = "complete"
    except Exception as exc:
        report["status"] = "stopped"
        error = str(exc).replace(key,"[redacted]")
        report["error"] = type(exc).__name__ + ": " + error[:220]
    finally:
        os.environ.pop("AVF_API_KEY",None)
        atomic(root/"trial.json",report)
        status.put(("end",report))


def main():
    root = tk.Tk()
    root.title("AutoVeriFix Lab · 加密保存中转站")
    try:
        saved = relay_store.load()
        msg = "已加载加密配置，密钥留空即可复用。" if saved else "首次使用请填写三项。"
    except (ValueError, KeyError, OSError, TypeError):
        saved = None
        msg = "已有配置无法解密，请重新填写。"
    root.resizable(False,False)
    root.attributes("-topmost", True)
    root.after(2500, lambda: root.attributes("-topmost",False))
    panel = ttk.Frame(root,padding=22)
    panel.pack()
    def label(text):
        ttk.Label(panel,text=text,wraplength=490,justify="left").pack(anchor="w",pady=(5,5))
    label("无人值守验证  ·  sat2 + fsm  ·  Icarus Verilog")
    label("配置由 Windows 当前用户加密保存在本机。变更接口地址需要重新输入密钥。")
    indicator = tk.StringVar(value="✓ 已保存并成功读取 API Key，密钥框留空即可复用。" if saved else "尚未加载可用配置。")
    ttk.Label(panel,textvariable=indicator,foreground="#146749",wraplength=490).pack(anchor="w")
    boxes = []
    for title,default in [("Base URL 或完整 Chat Completions 地址（HTTPS）",saved[0] if saved else ""),
                          ("模型 ID（请按中转站实际名称修改）",saved[1] if saved else "deepseek-ai/DeepSeek-V4.1-Flash"),
                          ("API Key（仅首次配置或替换时输入）","")]:
        label(title)
        entry = ttk.Entry(panel,width=64,show="●" if title.startswith("API Key") else "")
        entry.insert(0,default)
        entry.pack(anchor="w",pady=(0,6))
        boxes.append(entry)
    label("点击启动后会发送公开题面及必要的代码与反馈，可能产生费用。两题最多 26 次请求。只运行通过本地格式与代码检查的生成内容，检查不等同于安全沙箱。")
    note = tk.StringVar(value=msg)
    ttk.Label(panel,textvariable=note,wraplength=480,foreground="#155b73").pack(anchor="w",pady=8)
    events = queue.Queue()
    def poll():
        while not events.empty():
            kind,value = events.get()
            if kind=="progress":
                note.set(value)
            elif kind=="end":
                if value["status"]=="complete":
                    note.set("完成。通过 %d / 2，可关闭窗口。" % sum(v["verified"] for v in value["results"].values()))
                    save_only.configure(state="normal")
                else:
                    note.set("运行中止，请检查参数。"+value["error"])
                    for b in boxes:
                        b.configure(state="normal")
                    start.configure(state="normal")
                    save_only.configure(state="normal")
                return
        root.after(300,poll)
    def persist():
        nonlocal saved
        endpoint, model, key = (b.get() for b in boxes)
        try:
            if not key.strip() and saved:
                if endpoint.strip() != saved[0]:
                    raise ValueError("接口地址已改变，请重新输入密钥。")
                key = saved[2]
            params=configure(endpoint,model,key)
            relay_store.save(*params)
            if relay_store.load() != params:
                raise OSError("Profile verification failed")
            saved = params
            indicator.set("✓ 已保存，已从磁盘重新读取并验证。留空即可复用。")
            boxes[0].delete(0,tk.END)
            boxes[0].insert(0,params[0])
            boxes[-1].delete(0,tk.END)
            note.set("保存位置："+str(relay_store.profile_path()))
            return params
        except ValueError as exc:
            note.set(str(exc))
        except OSError:
            note.set("无法加密保存，请检查本机用户权限。")
    def begin():
        params = persist()
        if not params:
            return
        save_only.configure(state="disabled")
        for b in boxes:
            b.configure(state="disabled")
        start.configure(state="disabled")
        dest=ROOT/"outputs"/datetime.now().strftime("relay_%Y%m%d_%H%M%S_%f")
        print(dest,flush=True)
        threading.Thread(target=trial,args=(*params,dest,events),daemon=True).start()
        poll()
    save_only=ttk.Button(panel,text="仅加密保存",command=persist)
    save_only.pack(side="left",pady=5)
    start=ttk.Button(panel,text="保存并启动两题验证",command=begin)
    start.pack(anchor="e",pady=5)
    boxes[0].focus_set()
    root.mainloop()


if __name__=="__main__":
    main()
