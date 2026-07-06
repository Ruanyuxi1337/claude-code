#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
claude-code-cli.py - 交互式 Claude Code 命令行客户端

本工具是在 learn-claude-code 的基础上，面向开发者在本地 VSCode 调试与实战而研发的增强型 CLI 工具。
核心亮点：
1. 权限审批门禁 (Permission Hook) - 在执行任何系统级工具前，必须向用户进行显式安全提醒，并经用户手动输入 Y 确认后方可执行。
2. 混合模式 (Hybrid Execution Mode) - 在检测到 ANTHROPIC_API_KEY 时使用真 Anthropic 模型；未检测到时自动降级为高保真 Mock Agent 模式，保障一键可运行性。
3. 交互式 Readline 增强 - 为终端操作提供支持中文及退格的优雅输入流。
"""

import os
import sys
import subprocess
import json
import time
from typing import List, Dict, Any

# 尝试导入 readline 库以支持终端退格和行编辑
try:
    import readline
    # 针对 macOS libedit 的中文和退格行为进行补救性优化设置
    readline.parse_and_bind('set bind-tty-special-chars off')
    readline.parse_and_bind('set input-meta on')
    readline.parse_and_bind('set output-meta on')
    readline.parse_and_bind('set convert-meta off')
except ImportError:
    pass

# 定义工具集 - 本地执行 Bash 命令
TOOLS = [{
    "name": "bash",
    "description": "在当前系统中执行一条 Shell 命令行指令。",
    "input_schema": {
        "type": "object",
        "properties": {"command": {"type": "string", "description": "要执行的完整命令内容"}},
        "required": ["command"],
    },
}]

def run_bash_securely(command: str) -> str:
    """
    在本地安全执行 Bash 命令，过滤极其危险的操作，并捕获输出
    """
    # 简易高危命令过滤清单
    dangerous = ["rm -rf /", "mkfs", "dd if=/dev", "shutdown", "reboot"]
    if any(d in command for d in dangerous):
        return "【安全警告】由于包含危险性指令，此命令已被系统规则强行拦截。"
        
    try:
        # 执行命令，超时时间设置为 60 秒，并合并标准输出与错误输出
        res = subprocess.run(
            command, 
            shell=True, 
            cwd=os.getcwd(),
            capture_output=True, 
            text=True, 
            timeout=60
        )
        output = (res.stdout + res.stderr).strip()
        return output[:30000] if output else "(执行完成，无输出结果)"
    except subprocess.TimeoutExpired:
        return "【错误】命令执行超时（最大限制 60 秒）。"
    except Exception as e:
        return f"【执行错误】{str(e)}"

class ClaudeCodeAgent:
    def __init__(self):
        self.api_key = os.getenv("ANTHROPIC_API_KEY")
        self.base_url = os.getenv("ANTHROPIC_BASE_URL")
        self.model = os.getenv("MODEL_ID", "claude-3-5-sonnet-20241022")
        self.is_mock = not bool(self.api_key)
        
        # 初始化 Anthropic 客户端（如果可用）
        if not self.is_mock:
            try:
                from anthropic import Anthropic
                self.client = Anthropic(api_key=self.api_key, base_url=self.base_url)
            except ImportError:
                print("\033[33m提示: 未安装 anthropic SDK，将强制切换为 Mock 沙箱模式。\033[0m")
                self.is_mock = True

    def _mock_llm_respond(self, messages: List[Dict[str, Any]], step: int) -> Dict[str, Any]:
        """
        在 Mock 模式下，模拟 LLM 根据用户输入生成思考和工具调用，以便离线验证 ReAct 循环
        """
        last_message = messages[-1]["content"]
        
        # 如果是上一轮工具执行完毕的结果，在此生成最终总结响应
        if isinstance(last_message, list) and any(item.get("type") == "tool_result" for item in last_message):
            tool_result = next(item["content"] for item in last_message if item.get("type") == "tool_result")
            return {
                "thought": "我已经获取到了工具的执行结果，现在为用户生成总结回答。",
                "final_answer": f"我已经成功帮您运行了命令。执行输出反馈预览如下：\n{tool_result[:300]}"
            }
            
        user_query = str(last_message).lower()
        
        # 匹配常用的本地查询命令
        if "ls" in user_query or "dir" in user_query or "list" in user_query:
            return {
                "thought": "用户想要查看当前目录下的文件列表，我将调用 bash 工具来运行 ls 命令。",
                "tool_call": {"name": "bash", "arguments": {"command": "ls -la"}}
            }
        elif "pwd" in user_query or "where" in user_query:
            return {
                "thought": "用户想确认当前的工作目录路径。我将调用 bash 工具来运行 pwd 命令。",
                "tool_call": {"name": "bash", "arguments": {"command": "pwd"}}
            }
        elif "git" in user_query:
            return {
                "thought": "用户提到了 git，我将检查当前的代码库提交状态。调用 bash 工具运行 git status。",
                "tool_call": {"name": "bash", "arguments": {"command": "git status"}}
            }
        
        # 默认返回兜底文本响应
        return {
            "thought": "用户发起了一般对话。我将直接以中文进行文本响应。",
            "final_answer": "你好！我是本地 Mock 模式的 Claude Code Agent。你可以对我说 'ls'、'pwd' 或 'git'，我将会演示 ReAct 循环的工具调用与安全审批确认。"
        }

    def execute_loop(self, history: List[Dict[str, Any]]):
        """
        ReAct 思考-行动核心主循环
        """
        step = 0
        while True:
            # 1. 思考与决定
            if self.is_mock:
                # 模拟决策
                time.sleep(0.5)
                decision = self._mock_llm_respond(history, step)
                thought = decision.get("thought", "")
                print(f"\033[90m【Agent 思考】{thought}\033[0m")
                
                if "final_answer" in decision:
                    print(f"\033[32mClaude Code >> \033[0m{decision['final_answer']}")
                    # 保存回答到会话历史
                    history.append({"role": "assistant", "content": decision["final_answer"]})
                    break
                    
                tool_call_info = decision.get("tool_call")
            else:
                # 调用 Anthropic API
                try:
                    response = self.client.messages.create(
                        model=self.model,
                        system=f"You are a coding agent at {os.getcwd()}. Use bash to solve tasks. Act, don't explain.",
                        messages=history,
                        tools=TOOLS,
                        max_tokens=4000
                    )
                    # 追加 assistant 回合
                    history.append({"role": "assistant", "content": response.content})
                    
                    # 打印 Thought 文本
                    for block in response.content:
                        if block.type == "text":
                            print(f"\033[32mClaude Code >> \033[0m{block.text}")
                            
                    if response.stop_reason != "tool_use":
                        break
                        
                    # 获取待调用的工具详情
                    tool_block = next(b for b in response.content if b.type == "tool_use")
                    tool_call_info = {
                        "id": tool_block.id,
                        "name": tool_block.name,
                        "arguments": tool_block.input
                    }
                except Exception as e:
                    print(f"\033[31m【API 错误】{str(e)}\033[0m")
                    break

            # 2. 执行工具（带用户权限审批机制）
            if tool_call_info:
                tool_name = tool_call_info["name"]
                args = tool_call_info["arguments"]
                command = args.get("command", "")
                
                # 权限审批控制点 (Permission Gate)
                print(f"\033[33m⚠️  【安全提醒】Agent 申请执行本地命令:\033[0m \033[1;37m{command}\033[0m")
                try:
                    approve = input("\033[36m👉 是否批准该操作？[y/N]: \033[0m").strip().lower()
                except (EOFError, KeyboardInterrupt):
                    approve = 'n'
                    print()
                
                if approve != 'y':
                    print("\033[31m⛔ 操作已被用户拒绝，终止命令执行。\033[0m")
                    tool_result_content = "【权限被拒】用户拒绝批准此命令在本地执行。"
                else:
                    print("\033[90m⚙️  正在执行命令...\033[0m")
                    tool_result_content = run_bash_securely(command)
                    print(f"\033[90m--- 执行完毕，前 100 字符输出 ---\n{tool_result_content[:100]}\n----------------------------------\033[0m")
                
                # 3. 反馈给上下文并开始下一轮 ReAct 循环
                if self.is_mock:
                    history.append({
                        "role": "user",
                        "content": [{
                            "type": "tool_result",
                            "tool_use_id": "mock_tool_id",
                            "content": tool_result_content
                        }]
                    })
                else:
                    history.append({
                        "role": "user",
                        "content": [{
                            "type": "tool_result",
                            "tool_use_id": tool_call_info["id"],
                            "content": tool_result_content
                        }]
                    })
                
                step += 1
                if step >= 10:
                    print("\033[31m【警告】达到单次操作 ReAct 循环的最大保护上限（10次），被迫终止。\033[0m")
                    break

if __name__ == "__main__":
    print("\033[1;36m=====================================================")
    print("      Claude Code 交互式本地开发客户端 (带安全审批门禁)")
    print("=====================================================\033[0m")
    
    agent = ClaudeCodeAgent()
    if agent.is_mock:
        print("\033[33m[模式指示] ANTHROPIC_API_KEY 为空，当前运行于「沙箱独立模拟模式」。")
        print("可以输入 'ls'、'pwd' 或 'git' 来调试工具调用与安全审批。\033[0m\n")
    else:
        print("\033[32m[模式指示] ANTHROPIC_API_KEY 已检测到，当前运行于「官方 API 连接模式」。\033[0m\n")
        
    print("输入你的问题即可开始对话。输入 'q' 或 'exit' 可随时退出终端。\n")
    
    history_db: List[Dict[str, Any]] = []
    
    while True:
        try:
            user_input = input("\033[1;34mYou >> \033[0m")
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break
            
        if user_input.strip().lower() in ("q", "exit", ""):
            print("退出会话，再见！")
            break
            
        history_db.append({"role": "user", "content": user_input})
        agent.execute_loop(history_db)
        print()
