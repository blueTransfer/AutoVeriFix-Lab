"""Write a compact report tied to raw files of this run, not to hardcoded outcomes."""
from hashlib import sha256
from pathlib import Path
import platform
import subprocess
import coverage

from autoverifix.reference import write


def render(dest, report, rows, archive):
    root = Path(__file__).resolve().parents[1]
    version = subprocess.run(["iverilog", "-V"], capture_output=True, text=True,
                             errors="replace", timeout=15, check=True).stdout.splitlines()[0]
    files = [*root.glob("*.py"), *root.glob("autoverifix/**/*.py"), *root.glob("tests/*.py"),
             *(p for p in root.glob("fixtures/*/*") if p.is_file())]
    provenance = dict(python=platform.python_version(), coverage=coverage.__version__,
                      iverilog=version, source="reviewed replay", threshold=85,
                      hashes={p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
                              for p in sorted(files)})
    write(dest / "environment.json", provenance)
    items = [
        "# AutoVeriFix 两阶段机制回归", "",
        "本轮使用固定回复，实际执行了 Python、覆盖率采集、RTL 编译和 Icarus 仿真。"
        "表中百分比均为参考模型行覆盖率。三个人工故障和一个特选原始故障仅用于回归，不能估计总体修复率。", "",
        "## 逐题对照", "",
        "|任务|行覆盖率变化|样本数变化|增强测试下的候选顺序|初始组独立测试|反馈组独立测试|",
        "|---|---:|---:|---|---|---|",
    ]
    names = {"compile": "编译错误", "functional": "输出差异", "pass": "通过",
             "simulation": "仿真异常", "parse": "提取失败"}
    def verdict(value):
        return "通过" if value else "失败"
    for a, b in zip(report["initial"], report["feedback"], strict=True):
        name = a["task"]
        assert name == b["task"]
        sequence = " → ".join(names[v] for v in b["sequence"])
        items.append(f"|[{name}]({name}/feedback/result.json)|{a['coverage']:.2f}% → {b['coverage']:.2f}%|"
                     f"{a['samples']} → {b['samples']}|{sequence}|"
                     f"[{verdict(a['independent'])}]({name}/initial/independent/simulation.log)|"
                     f"[{verdict(b['independent'])}]({name}/feedback/independent/simulation.log)|")
    items += [
        "", "两组使用同一组候选，初始组关闭向量补充，仍允许语法或功能修复。"
        "独立评测在修复结束后运行。不同任务的判据如下。", "",
        "- sat2 检查 4 种状态与 8 种命令的组合。",
        "- adder_8bit 枚举全部 131,072 个三元组，同时检查 sum 和 cout。仓库自带测试只检查 sum。",
        "- JC_counter 使用 RTLLM 自带测试。自生成序列检查复位及 128 个工作周期，未验证两个边沿之间的复位响应。",
        "- fsm 枚举全部 1,024 条十位串，每条从复位开始，以滑动窗口在上升沿前判断。"
        "起始候选为作者 t10，因增强测试发现分歧而选入回归。", "",
        "## 作者存档候选的配对检查", "",
        "另取三个 RTLLM 任务各 10 份作者存档，不替换或修复候选。下表用仓库测试作标签。"
        "FP 表示生成测试放行但标签为失败，FN 表示生成测试拒绝但标签为通过。", "",
        "|输入|TP|FP|TN|FN|FP / (TP + FP)|", "|---|---:|---:|---:|---:|---:|",
    ]
    for mode, label in [("initial","初始"), ("feedback","增强")]:
        group = archive[mode]
        rate = group["false_accept_fraction"]
        display = "无放行样本" if rate is None else f"{rate:.2%}"
        items.append(f"|{label}|{group['tp']}|{group['fp']}|{group['tn']}|{group['fn']}|{display}|")
    items += ["", f"{sum(r['official'] for r in rows)}/{len(rows)} 份通过仓库测试。"
              "这三题的存档不能用来估计论文全量 FPR 或新模型的 pass@k。", "",
              "### 换用独立窗口判据检查同一批 fsm 候选", "",
              "|作者候选|初始测试|增强测试|仓库测试|穷举测试|",
              "|---|---|---|---|---|"]
    for r in rows:
        if r["task"] == "fsm":
            idx = r["candidate"]
            items.append(f"|t{idx}|{verdict(r['initial'])}|{verdict(r['feedback'])}|{verdict(r['official'])}|"
                         f"[{verdict(r['window_oracle'])}](archive/fsm/t{idx}/window_oracle/simulation.log)|")
    items += ["", "行覆盖率统计执行过哪些源码行，未度量全部输入历史。即使覆盖率为 100%，某些状态回退错误仍可漏检。", "",
              "[环境与源码哈希](environment.json) · [所有候选](archive/rows.json) · [分组统计](archive/summary.json) · "
              "[论文方法](https://arxiv.org/html/2509.08416#S3)"]
    write(dest / "REPORT.md", "\n".join(items) + "\n")
