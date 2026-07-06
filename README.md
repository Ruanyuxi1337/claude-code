# Claude Code - Interactive CLI Branch (feature-custom-agent)

本项目基于原开源教学项目 [learn-claude-code (https://github.com/shareAI-lab/learn-claude-code)](https://github.com/shareAI-lab/learn-claude-code) 进行扩展与定制开发。

## 🚀 创新与新增功能说明 (Enhancements & New Features)

原项目是一系列从零构建 AI Coding Agent 的实验与教程代码，没有提供一键直观调用的终端 Shell 客户端。我们在该分支根目录下开发并集成了功能完备的交互式 CLI 客户端：

1. **交互式终端客户端 `claude-code-cli.py`**:
   - 彻底封装了教程中的 ReAct（推理-行动）主循环，可在终端/VSCode 控制台直接启动进行多轮对话和工具调用演示。

2. **权限审批确认门禁 (Permission Hook / Gate)**:
   - 完美还原了官方 Claude Code 的核心安全模型。任何系统级工具（如 bash 命令执行）在实机运行前，会拦截并提示 `👉 是否批准该操作？[y/N]: `，只有经用户手动授权后方可执行，拒绝时将友好地向 Agent 上下文反馈“权限拒绝”信息。

3. **离线高保真 Mock 模式 (Offline Mock Sandbox Mode)**:
   - 在检测不到 `ANTHROPIC_API_KEY` 环境变量时，会自动降级为高保真 Mock 决策引擎，演示多步 ReAct 思考与工具调用互动，极大地方便了本地离线验证。

4. **中文注释与 VSCode 友好**:
   - 交互控制台的全部核心代码与事件控制机制**均编写了详细的中文注释**，利于在本地编辑器中阅读、调试和修改。
