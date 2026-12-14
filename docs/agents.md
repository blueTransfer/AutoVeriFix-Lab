# AutoVeriFix Agent 架构与实测结果

[调度入口](../autoverifix/runner.py) · [角色实现](../autoverifix/agents/engine.py) · [持久化与模型路由](../autoverifix/agents/session.py) · [回归报告](../outputs/run_20261214_035918_964746/REPORT.md)

程序用有上限的顺序流程协调六个模型角色。各角色可映射到同一模型或不同模型，每次请求仅传入本角色当前提示。Python 执行、仿真和验收由本地工具负责。覆盖率与仿真反馈的具体计算依然复用已有代码。

## 角色和边界

|角色|接收的内容|输出与下一步|
|---|---|---|
|stimulus|题面、输入列与位宽|初始向量，格式校验不通过时补充错误信息再请求|
|reference|题面、向量、step 协议和时钟语义|Python 类，执行失败时反馈原代码和诊断|
|coverage|未命中行、分支、模型、已有输入和末态|只追加输入，检查已有轨迹前缀不变|
|rtl|题面与采样约定|首个 RTL 候选，不传递 Python 源码和独立测试台|
|syntax|旧候选与提取、编译或展开错误|完整替代 RTL，重新编译|
|functional|旧候选、仿真诊断、差异与上下文|完整替代 RTL，重新编译和运行全部当前向量|

每次通过生成测试后退出修复循环。独立验收读取被冻结的候选，生成角色不接收验收结果。若尝试耗尽且最后一份代码能运行但功能失败，仍可独立评测以分析误判，最终 verified 保持 false。执行工具抛出的异常停止流程并记入 failure.json，不消耗下一次模型修复。默认行覆盖率门槛 85%，补充上限三轮，RTL 候选上限四份，包含首次生成。

## 三个入口模式

    .\.venv\Scripts\python.exe main.py adder_8bit
    .\.venv\Scripts\python.exe main.py sat2 --source exchange
    .\.venv\Scripts\python.exe main.py sat2 --resume "已打印的任务输出目录"

1. replay 默认使用已审核的样例回复。提示、执行和仿真仍由本地框架完成。
2. exchange 在缺少回复时打印 prompt.txt 和对应的 reply.txt，返回退出码 2。把经审核的纯文本回复保存到所指路径，再按打印的命令恢复。此适配器不会访问任何聊天应用。人工传递时请使用专用实验会话。共享对话仍具有历史上下文。
3. api 显式使用 --source api。遵循主 README 中的独立服务配置。AVF_STIMULUS_MODEL、AVF_REFERENCE_MODEL、AVF_COVERAGE_MODEL、AVF_RTL_MODEL、AVF_SYNTAX_MODEL、AVF_FUNCTIONAL_MODEL 分别对应六个角色。若未指定单独模型，前三者回退到 AVF_REFERENCE_MODEL，后三者回退到 AVF_RTL_MODEL，最后取 AVF_MODEL。不会自动读取 DSH 配置。默认逐次确认模型返回的代码。

## 断点行为

- 同一运行目录只用一个进程。checkpoint.json 保存本轮配置指纹、状态、下一项等待回复的位置和动作清单。agents 下每一步保留独立目录。模型请求可以在 prompt.txt 查看，已提交的输出以 output.json 为准。result.json 的 agent_path 给出实际路径。
- 恢复时从头重建控制流，校验任务、设置、模型标识和已记录动作的输入及输出摘要。已完成的模型请求、Python 执行和仿真直接读取对应记录。变更题面、任务顺序、评测材料或模型配置时应另起目录。完整运行恢复后直接返回已保存结果。elapsed_seconds 仅计最后一次调用耗时。
- 若服务已处理请求而进程尚未来得及持久化回复，重试可能再次调用服务。断点不保证远端计费恰好一次。不得从陌生运行目录恢复，也不应在回复中包含凭据。临时目录和子进程不构成安全隔离。

## 验证证据

- [加法器调度路径](../outputs/run_20261214_035918_964746/adder_8bit/feedback/result.json) 先补充向量，再经过编译失败、语法修复、输出不符、功能修复、独立与仓库验收。
- [sat2 文件交换实测](../outputs/single_20261214_035912_159905/sat2/checkpoint.json) 分三次补入上次已审核的向量、模型和 RTL。真实 Python 与 Icarus 运行完成，[独立检查通过](../outputs/single_20261214_035912_159905/sat2/result.json)。没有额外发送 DSH 请求。
- 四题两组摘要、30 份存档逐项结果和分组统计与重构前一致。两套仿真器在先前版本均已验证，本次新架构实际回归使用 Icarus。
- [新增测试](../tests/test_agents.py) 覆盖动态修复路由、预算耗尽、拒绝配置漂移、工具异常续跑、交换模式去重、角色级 API 选择和提示隔离。API 校验采用模拟客户端，未发起在线推理。
