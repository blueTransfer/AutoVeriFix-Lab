# 双仿真器交叉验证

Icarus Verilog 与 Vivado XSim 2023.2 均使用经过审核的相同回放候选。每题独立运行两次。对照程序检查任务、参考轨迹、生成测试台、每轮 RTL、失败类型、每拍实际输出和错误列表。编译器诊断文字可以不同。

|任务|两套工具的处理顺序|逐轮一致的输出采样数|Icarus|XSim|
|---|---|---:|---|---|
|sat2|功能错误 → 通过|8 + 8|[结果](../outputs/run_20261214_030837_336506/sat2/feedback/result.json)|[结果](../outputs/single_20261214_031049_069975/sat2/result.json)|
|adder_8bit|编译错误 → 功能错误 → 通过|7 + 7|[结果](../outputs/run_20261214_030837_336506/adder_8bit/feedback/result.json)|[结果](../outputs/single_20261214_030938_325919/adder_8bit/result.json)|
|JC_counter|功能错误 → 通过|131 + 131|[结果](../outputs/run_20261214_030837_336506/JC_counter/feedback/result.json)|[结果](../outputs/single_20261214_031107_235809/JC_counter/result.json)|
|fsm|功能错误 → 通过|28 + 28|[结果](../outputs/run_20261214_030837_336506/fsm/feedback/result.json)|[结果](../outputs/single_20261214_030822_124411/fsm/result.json)|

共比对 348 个输出采样点。每拍同时检查全部输出端口。加法器的首次编译失败没有仿真输出，因此未计入。这里统计的是四个案例中每个可编译候选的生成测试轨迹，未将独立测试台内的穷举次数重复计入。

两个后端对所有最终候选均给出独立验证通过的结论。它们使用同一套测试向量，结果一致仅说明这些运行没有显露仿真器差异。参考模型、测试集与判据自身仍可能有盲区。另有 [30 份作者候选的 Icarus 回归](../outputs/run_20261214_030837_336506/REPORT.md)，未对该批候选逐一运行 XSim。

## 从项目根目录重新核对已有结果

    .\.venv\Scripts\python.exe compare_runs.py outputs/run_20261214_030837_336506/sat2/feedback outputs/single_20261214_031049_069975/sat2
    .\.venv\Scripts\python.exe compare_runs.py outputs/run_20261214_030837_336506/adder_8bit/feedback outputs/single_20261214_030938_325919/adder_8bit
    .\.venv\Scripts\python.exe compare_runs.py outputs/run_20261214_030837_336506/JC_counter/feedback outputs/single_20261214_031107_235809/JC_counter
    .\.venv\Scripts\python.exe compare_runs.py outputs/run_20261214_030837_336506/fsm/feedback outputs/single_20261214_030822_124411/fsm

## 生成新结果

    .\.venv\Scripts\python.exe main.py fsm
    .\.venv\Scripts\python.exe main.py fsm --backend xsim

两条命令会打印各自的新目录。把这两个路径依次作为 compare_runs.py 的参数即可。
