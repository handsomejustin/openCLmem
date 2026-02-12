#!/usr/bin/env python3
"""
Hook 调用包装脚本

Claude Code 通过 stdin 传递 JSON 数据给 hook 命令。
"""

import sys
import json
import urllib.request
import urllib.error
import os


def read_user_message_from_transcript(transcript_path: str) -> str:
    """
    从 transcript 文件中读取用户消息

    transcript 文件是 JSONL 格式，每行一个 JSON 对象。
    用户消息在 message.content 中。
    """
    debug_file = "D:\\python\\openclmem\\hook_debug2.log"

    try:
        if not transcript_path or not os.path.exists(transcript_path):
            with open(debug_file, 'a', encoding='utf-8') as f:
                f.write(f"transcript_path 不存在或为空\n")
            return ""

        with open(debug_file, 'a', encoding='utf-8') as f:
            f.write(f"开始读取 transcript 文件: {transcript_path}\n")

        # 读取 transcript 文件
        with open(transcript_path, 'r', encoding='utf-8') as f:
            lines = f.readlines()

        with open(debug_file, 'a', encoding='utf-8') as f:
            f.write(f"文件共有 {len(lines)} 行\n")

        # 从后往前找，获取最后一个用户消息
        found_count = 0
        for line in reversed(lines):
            try:
                data = json.loads(line)
                with open(debug_file, 'a', encoding='utf-8') as f:
                    f.write(f"处理第 {found_count + 1} 行, keys: {list(data.keys())}\n")

                # 检查是否有 message 字段
                if 'message' in data:
                    message = data.get('message', {})
                    with open(debug_file, 'a', encoding='utf-8') as f:
                        f.write(f"找到 message 字段\n")

                    # 如果是用户消息，返回 content
                    if isinstance(message, str):
                        with open(debug_file, 'a', encoding='utf-8') as f:
                            f.write(f"message 是字符串: {message[:50]}\n")
                        return message
                    elif isinstance(message, dict):
                        with open(debug_file, 'a', encoding='utf-8') as f:
                            f.write(f"message 是 dict, keys: {list(message.keys())}\n")
                        if 'content' in message:
                            content = message.get('content', '')
                            with open(debug_file, 'a', encoding='utf-8') as f:
                                f.write(f"content 类型: {type(content)}, 值: {str(content)[:100]}\n")
                            if isinstance(content, dict) and 'input' in content:
                                result = str(content['input'])
                                with open(debug_file, 'a', encoding='utf-8') as f:
                                    f.write(f"返回工具输入: {result[:50]}\n")
                                return result
                            elif isinstance(content, str):
                                with open(debug_file, 'a', encoding='utf-8') as f:
                                    f.write(f"返回字符串内容: {content[:50]}\n")
                                return content
                found_count += 1
            except Exception as e:
                with open(debug_file, 'a', encoding='utf-8') as f:
                    f.write(f"解析失败: {e}\n")
                continue

        with open(debug_file, 'a', encoding='utf-8') as f:
            f.write(f"未找到用户消息\n")

        return ""
    except Exception as e:
        with open(debug_file, 'a', encoding='utf-8') as f:
            f.write(f"读取失败: {e}\n")
        return ""


def read_hook_data_from_stdin() -> dict:
    """
    从 stdin 读取 Claude Code 传递的 hook 数据

    Returns:
        解析后的数据字典
    """
    try:
        # 读取 stdin
        raw_data = sys.stdin.read()

        if not raw_data or not raw_data.strip():
            # 如果没有 stdin 数据，返回空数据
            return {
                'conversation_id': '',
                'user_message': '',
                'agent_response': '',
                'event_name': 'empty'
            }

        # 解析 JSON 数据
        hook_data = json.loads(raw_data)

        # 获取 transcript 路径
        transcript_path = hook_data.get('transcript_path', '')

        # 从 transcript 文件中读取用户消息
        user_message_from_transcript = ""
        if transcript_path:
            user_message_from_transcript = read_user_message_from_transcript(transcript_path)

        # 如果 transcript 中有消息，使用它；否则尝试从 JSON 中获取
        user_message = user_message_from_transcript or (
            hook_data.get('userMessage') or
            hook_data.get('user_message') or
            ''
        )

        # 映射字段名 - 支持多种可能的字段名
        conversation_id = (
            hook_data.get('conversationId') or
            hook_data.get('session_id') or
            hook_data.get('conversation_id') or ''
        )

        agent_response = (
            hook_data.get('agentResponse') or
            hook_data.get('agent_response') or
            ''
        )

        return {
            'conversation_id': conversation_id,
            'user_message': user_message,
            'agent_response': agent_response,
            'event_name': hook_data.get('eventName') or hook_data.get('event_name') or '',
        }
    except json.JSONDecodeError:
        # JSON 解析失败，返回空数据
        return {
            'conversation_id': '',
            'user_message': '',
            'agent_response': '',
            'event_name': 'parse_error'
        }
    except Exception as e:
        # 其他错误，返回空数据
        return {
            'conversation_id': '',
            'user_message': '',
            'agent_response': '',
            'event_name': 'error'
        }


def build_request_data(hook_data: dict, hook_type: str) -> dict:
    """
    根据不同的 Hook 类型，构建请求数据

    Args:
        hook_data: 从 stdin 读取的 hook 数据
        hook_type: Hook 类型

    Returns:
        构建好的数据字典
    """
    conversation_id = hook_data['conversation_id']
    user_message = hook_data['user_message']
    agent_response = hook_data['agent_response']

    data = {'conversation_id': conversation_id}

    if hook_type == 'on_user_prompt':
        data['message'] = user_message
    elif hook_type == 'on_agent_response':
        data['user_message'] = user_message
        data['agent_response'] = agent_response
        data['metadata'] = {}
    # on_conversation_end 只需要 conversation_id

    return data


def call_hook(hook_type: str, data: dict):
    """
    调用 Hook 端点

    Args:
        hook_type: Hook 类型 (on_user_prompt, on_agent_response, on_conversation_end)
        data: 要发送的数据字典
    """
    url = f"http://127.0.0.1:8765/hooks/{hook_type}"

    try:
        # 使用 JSON 编码数据，ensure_ascii=False 保持中文
        json_data = json.dumps(data, ensure_ascii=False).encode('utf-8')

        # 创建请求
        req = urllib.request.Request(
            url,
            data=json_data,
            headers={
                'Content-Type': 'application/json; charset=utf-8',
                'Content-Length': str(len(json_data))
            }
        )

        # 发送请求
        with urllib.request.urlopen(req, timeout=5) as response:
            result = json.loads(response.read().decode('utf-8'))

            # 输出上下文到 stdout（Claude Code 会读取这个）
            if result.get('success') and result.get('context'):
                print(result['context'], end='')

            return 0

    except urllib.error.URLError as e:
        # 连接错误（服务器可能未启动）
        # 静默失败，不影响主流程
        return 0
    except Exception as e:
        # 静默失败，不影响主流程
        return 0


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(0)

    hook_type = sys.argv[1]

    # 从 stdin 读取 hook 数据
    hook_data = read_hook_data_from_stdin()

    # 构建请求数据
    data = build_request_data(hook_data, hook_type)

    # 调用 hook
    sys.exit(call_hook(hook_type, data))
