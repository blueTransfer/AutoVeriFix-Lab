# AutoVeriFix-Lab 初版提取记录（历史快照，当前用法见项目根目录 README）

基于 [AutoVeriFix](https://github.com/HKUSTGZ-MICS-LYU/AutoVeriFix/tree/39a93dd535148b784993d551c6b5e12f90e32210) 提取和改写，保留 MIT LICENSE。原仓库需放在同级 AutoVeriFix-review 目录。Python 3.13 实测，标准库即可执行静态检查。仿真需要 PATH 中的 iverilog 和 vvp。

## 在本目录运行

    python -m unittest -v
    python audit.py
    python smoke.py

前两项只读取数据。最后一项使用固定候选和独立编写的测试台，枚举 8 位加法器的两个操作数和进位输入，检查 9 位结果。先提供语法错误，再提供丢进位的实现，最后使用 Result/RTLLM/t1/adder_8bit.v。作者原测试台只比较 sum，无法识别此处的 cout 故障。仿真只用于可信样例，临时目录不提供执行隔离。

## 源码取舍

| 上游符号 | 本地接口 | 变更 |
|---|---|---|
| 两个生成脚本的 prompt_generation、get_response | core.read_spec、prompt_generation | 同时读取两种题面文件，去掉随机丢弃反馈，显式传入上一轮候选 |
| 两个 code_from_response | core.code_from_response | 根据标签、顶层名选择代码块，保留同块辅助模块。裸 RTL 仅提取常规模块，复杂宏和跨块依赖需另行处理 |
| pythongeneration.coverage_analysis | core.coverage_feedback | 保留默认 80% 阈值，读取 coverage JSON 单文件条目并反馈缺失行。尚未执行采集或向量生成 |
| verilog.run_task | core.repair | 通过 generate(prompt) 和 check(rtl) 注入模型及评测器，最多三次尝试含初次，返回逐轮记录。只有 None 表示通过 |
| verilog.run_compile、run_simulation | icarus.check_rtl、verdict | 替换 VCS，独立临时目录，捕获两路日志，未知结果抛错。仅支持已列出的日志格式 |
| result.cal_atk、误放行统计 | core.cal_atk、paper_fpr | 每题等量采样，语法和功能分别调用。按独立评测统计 FP/(TP+FP)，无放行时返回 None。两个计数需来自同一批自测通过样本 |

未移植写死的服务地址、服务器路径、全局清理命令及由模型判读 CSV 的逻辑。空文件 auto_insert_tb.py 未提供可移植实现。通用测试台生成、真实模型接入和 XSim 后端仍待开发。

## 数据检查

349 份题面可读。303 份同名回复中有 300 份匹配预期模块，仅代表提取成功。VerilogEval_Machine 缺 46 份同名回复。fixed_point_substractor 按题面和测试台使用 fixed_point_subtractor。freq_divbyeven 的题面与回复使用 freq_diveven，但测试台实例化 freq_divbyeven。gshare、timer 回复分别使用 gshare_branch_predictor、countdown_counter，未满足 top_module 要求。这三项保留为异常，未自动修改设计。
