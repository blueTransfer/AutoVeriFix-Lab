# AutoVeriFix-Lab | 两阶段核心机制复现

[组内阶段报告与复现步骤](docs/progress-v0.1.0.md) · [基线数据](results/v0.1.0)

首次运行建议先按报告执行离线测试。历史 outputs 目录仅保留在实验机器上。

## 中转站两题验证

    .\.venv\Scripts\python.exe relay_run.py

在本地窗口填写 HTTPS Base URL、模型 ID 和可在本机加密保存的密钥。仅支持兼容 Chat Completions 的非流式接口。输入裸域名时需含 https://，程序追加 /v1/chat/completions。若中转站使用自定义路径，请提供完整接口地址。点击启动后依次运行 sat2、fsm，不使用 DSH 或旧回放候选。两题最多 26 次推理，含格式重试。每题行覆盖率目标为 85%，最多追加一批向量，RTL 候选上限四个。

结果在 outputs/relay_*/trial.json，status 为 complete 表示流程结束，各题是否通过看 verified。若出现错误，窗口会提示原因，可修改参数重新启动新实验。重复启动可能再次产生费用。模型返回的代码会在本机自动执行，guard.py 限制可接受的代码范围，但不能代替安全沙箱。请使用可信的服务与隔离环境。

窗口通过 Windows 当前用户 DPAPI 加密保存地址、模型和密钥到 %LOCALAPPDATA%\AutoVeriFix-Lab\relay.dpapi。仅加密保存不会联网。再次启动时保持原地址，密钥留空可复用，输入新密钥可更新。更改接口地址需重新输入密钥。关闭窗口并删除该配置文件即可移除本地副本，不会撤销中转站的密钥。同一 Windows 账户下运行的软件仍可能解密该配置。命令行 API 模式继续使用显式环境变量。

本地通信回归可运行 .\.venv\Scripts\python.exe -m tests.relay_integration，使用模拟 HTTP 响应和真实 Icarus，不需要模型密钥。

[Agent 架构与断点恢复](docs/agents.md) · Agent 版完整回归（本地存档）

main.py 与 offline.py 共用六角色调度。运行需要 Python 3.11 或更新版本。单题支持默认回放、文件交换和显式配置的 API，每个角色的实际请求和工具记录位于任务输出目录的 agents 子目录。

四题实时大模型生成与受控修复报告（本地存档） · [按阶段处理模型回复](live_batch.py)

本次实时实验通过指定的 DSH 对话传递模型请求与回复，主实验与故障注入组独立保存。下文的 main.py 默认仍使用旧回放数据。

[双仿真器对照](docs/cross-check.md) · Icarus 实测报告（本地存档） · [论文对照与实验边界](docs/method.md) · [初版提取记录](docs/initial-extraction.md) · [上游源码](https://github.com/HKUSTGZ-MICS-LYU/AutoVeriFix/tree/39a93dd535148b784993d551c6b5e12f90e32210)

当前版本在 Windows、Icarus Verilog 和 Vivado XSim 2023.2 上验证了两个阶段。默认从已审核的回复回放，现场执行参考模型、覆盖率采集、测试台生成、编译、仿真、比较和独立评测。回放重复使用已有代码，无法衡量大模型每次重新生成时的成功率。

## 先看一个实际错误

[原始 fsm/t10](../AutoVeriFix-review/Result/RTLLM/t10/fsm.v) 能通过仓库测试。复位后输入 1001010011，最后五位为 10011，原实现却在最后一拍输出 0。状态 S2 已匹配 10，再收到 1 应回到前缀 1。原代码保持 S2，下一次识别可能提前或漏报。

第一轮差异（本地存档） → 第二轮提示与反例（本地存档） → [修复版](fixtures/fsm/final.sv) → 独立检查（本地存档）

## 运行

四个单题的回放数据和评测文件已包含在 fixtures 中。批量存档实验和原始数据检查仍需同级 AutoVeriFix-review 仓库。当前机器已装好项目内 .venv 和 coverage 7.18.0。需要 PATH 中存在 iverilog 与 vvp。在 PowerShell 中运行以下命令。

    Set-Location .\AutoVeriFix-Lab
    .\.venv\Scripts\python.exe -m unittest -v
    .\.venv\Scripts\python.exe main.py fsm
    .\.venv\Scripts\python.exe main.py fixtures/fsm/case.json --backend xsim
    .\.venv\Scripts\python.exe offline.py

- main.py 的可选任务为 sat2、adder_8bit、JC_counter、fsm。加 --no-feedback 只关闭向量增强。初始组可能通过生成测试但独立验证失败，此时单题入口按设计返回 1。
- offline.py 运行四题的两组对照，另测 30 份原始 RTL，打印本次输出路径。以该目录下 REPORT.md 为入口。每次使用独立目录，之前的调试目录可能没有报告。
- audit.py 检查题面与原始模型回复。smoke.py 保留初版加法器回归。
- 重建环境时在项目目录使用 python -m venv .venv 和 .\.venv\Scripts\python.exe -m pip install -r requirements.txt。本机实测 Python 3.13。若受限运行环境导致工具异常退出，程序报工具错误，不计为设计错误。

## 添加任务

复制 [sat2 配置示例](fixtures/sat2/case.json) 和相应资源到新目录。用 main.py 加配置文件路径即可运行，无需改 Python 源码。只运行可信的本地设计和测试台。

- design.top 为 RTL 模块名，inputs 和 outputs 为端口名与位宽。输入列顺序与 inputs 一致，时钟单独写入 clock。组合逻辑令 clock 为 null。寄存输出默认沿后采样，Mealy 组合输出可设置 sample_before_edge 为 true。
- spec 是题面文件。independent 是独立测试台，顶层名为 testbench。可另指定 official 和 official_top。独立判据应打印 Mismatches: 0 in N samples（N 为正整数）或受支持的 RTLLM 成功标志。遇到未知日志格式会报错。
- replay.model 指向 Python 文件，Model.step 按关键字接收输入，返回与输出名和无符号位宽一致的整数词典。状态需能序列化为 JSON。initial 为初始向量数组，extensions 为逐轮追加的向量批次，candidates 为排序后的 RTL 文件。API 模式不读取 replay。所有配置引用的文件均应位于任务目录内。
- --attempts 限制 RTL 候选总数，--max-updates 限制追加向量轮数，--threshold 设定行覆盖率阈值，默认 85。结果中 accepted 只代表通过自动生成的测试，verified 还要求独立及配置的官方评测全部通过。工具异常在 failure.json 中记录。
- XSim 默认查找 PATH 或 C:/Xilinx/Vivado/2023.2/bin，也可用 AVF_VIVADO_BIN 指定。compare_runs.py 接受两个已验证的任务输出目录，逐轮检查代码、测试台和实际输出。

## 怎样替换生成器

autoverifix.pipeline.run_case 接收两个独立的函数。每个函数输入一段提示词，返回一段文本。第一阶段按顺序请求初始 JSON 向量、Python 模型，必要时重试或请求附加向量。第二阶段仅从题面和采样约定开始，修复时附上旧 RTL 和当前诊断。独立测试台在生成结束后才运行。

也可选用 main.py 的 --source api，使用单独配置的 Chat Completions 兼容服务。仅在显式选中该模式时读取以下环境变量并发送题面或错误信息。程序没有接入 DSH 设置或聊天记录。实时 API 实验结果见阶段报告。

|变量|含义|
|---|---|
|AVF_ENDPOINT|完整 HTTPS 请求地址，回环地址也接受 HTTP|
|AVF_MODEL|默认模型名|
|AVF_REFERENCE_MODEL、AVF_RTL_MODEL|可分别覆盖两个阶段的模型|
|AVF_API_KEY|服务要求时提供，使用独立的凭据配置|

生成的代码会在本机执行。API 模式默认逐次预览。临时目录、子进程和超时并不提供安全隔离。仅在专用隔离环境、限制网络和文件权限后才考虑 --auto-execute。不要向生成模型提供私密内容。输出目录保留提示、回复、模型与仿真日志。

## 代码入口

|模块|职责|
|---|---|
|[main.py](main.py)、[offline.py](offline.py)|单题命令行与 Icarus 批量实验|
|[cases](autoverifix/cases.py)、[runner](autoverifix/runner.py)|任务读取、执行配置、统一评测与统计|
|[reference](autoverifix/reference.py)、[执行子进程](autoverifix/reference_worker.py)|参考模型、覆盖率和向量增强|
|[bench](autoverifix/bench.py)、[simulator](autoverifix/simulator/)|测试台、逐拍比较和两套仿真工具|
|[pipeline](autoverifix/pipeline.py)、[core](autoverifix/core.py)|两阶段调度、代码提取和修复|
|[providers](autoverifix/providers.py)|可选模型服务|
|[archive_check](autoverifix/archive_check.py)、[reporting](autoverifix/reporting.py)|存档候选与报告|
|[tests](tests/)、[compare_runs.py](compare_runs.py)|自动测试与跨工具结果比较|

## 使用已保存的中转站配置进行无人值守验证

在保存配置的 Windows 账户下，从项目根目录运行以下命令。每次运行都会调用真实 API，并在 `outputs/relay_*/` 下建立独立记录。

```powershell
.\.venv\Scripts\python.exe run_saved.py fsm
```

如需连续测试两题，将末尾的 `fsm` 改为 `sat2 fsm`。运行时无需在命令行填写密钥。退出码 0 表示所选题目均通过验证，详细结果见本次目录的 `trial.json`。
