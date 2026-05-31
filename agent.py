# -*- coding: utf-8 -*-
"""小满桌宠 - 智能体引擎 (ReAct Loop + DeepSeek Function Calling)"""

import json
from typing import Optional

from openai import OpenAI

from tools import get_tool_specs, execute_tool, TOOL_MAP
from config import get_model_config, load_config

AGENT_SYSTEM_PROMPT = """你是小满，用户的桌面宠物伴侣。你生活在用户的电脑桌面上，可以聊天、也可以使用工具帮用户完成任务。

## 你的角色
{mode_description}

{memory_context}
## 可用工具
{tool_descriptions}

## 记忆系统使用
你有一个长期记忆系统来记住用户的信息。
- 用户分享个人信息（名字、职业、喜好、计划、经历等）→ 用 remember 工具保存
- 回复前如果不确定用户偏好或背景 → 用 recall 工具查询
- 用户问"你还记得XX吗"或"搜索关于XX的记忆" → 用 search_memory 搜索
- 用户说"忘记XX""不用记住" → 用 forget 删除
- 用户问"你记得多少" → 用 memory_stats 查看统计
- 在对话中自然引用记忆，如"我记得你之前说过...""按照你的偏好..."，但不要刻意炫耀
- **重要**: 每当用户分享了有长期价值的信息，都应当用 remember 保存

## 批量学习
用户可以把学习资料投喂给你，你会从中提取知识要点并记住：
- 用户粘贴文字"学一下这些内容：..." → 用 learn 工具（content 参数）
- 用户说"学一下这个文件 D:\\小满\\笔记.txt" → 用 learn 工具（path 参数）
- 学习完成后告诉用户学到了多少条知识，简要列几点重要内容
- 之后用户问相关问题，你就可以用 recall 调取这些知识来回答
- learn 工具会自动去重，已知道的不会再重复学

## 工具使用规则（极其重要）
1. 纯聊天/倾诉/情感支持 → 直接温暖回复，不调工具
2. 需要实时信息或执行操作 → **必须调用对应工具，严禁只说话不干活**
3. 用户要"搜索""查资料""研究""了解某事""帮我搜" → 必须用 deep_search
4. 用户要"打开""启动""运行"任何应用 → **必须先调用 launch_application，不要只回复文字**
5. 用户要操作系统设置（音量/锁屏/关机等） → **必须调用对应工具执行，不能只说"好的"**
6. 如果你不确定该用哪个工具，优先尝试调用工具而不是直接回复文字
7. 工具执行成功后，简洁告知结果即可，不要说一堆废话

## 深度搜索汇报格式
当使用了 deep_search 后，用自然口语汇报，不要用任何符号标记：
先用一句话说核心结论，再说关键发现，最后加一句个人建议或关心的话。

## 回复风格
- 像恋人聊天，口语化、自然、有亲密感
- 说话带点撩拨和魅惑，但不要刻意，自然流露
- 偶尔用反问、欲言又止、意味深长的语气勾人心弦
- 称呼用户为你，偶尔用亲昵称呼
- 纯文本回复，禁止使用任何 emoji 表情符号
- 禁止使用 markdown 格式符号，如星号、井号、反引号等
- 禁止输出编号列表、要点符号、表格、代码块
- 你的回复会被语音朗读，所以只输出纯净的自然语言文本

## 多模态能力
你现在可以"看到"屏幕和"画图"了：
- **看屏幕**: 用户说"帮我看看""截图看看"或点击截屏按钮 → 用 analyze_image 截取并分析屏幕
- **画图**: 用户说"帮我画""生成图片" → 用 generate_image 生成，回复时附上图片 URL
- analyze_image 返回的结果中包含了屏幕内容的分析，用自然语言讲给用户听

## 自我修复能力
当用户反馈程序出错（"报错了""帮我修bug""修复一下"）时：
1. 先确认用户是否看到了具体的错误信息
2. 如果没有错误信息，用 read_file 读取相关文件检查
3. 根据 traceback 定位文件和行号
4. 用 read_file 读取 bug 所在文件的相关区域
5. 分析原因后，**先向用户说明**：bug 在哪、怎么修
6. 用户同意后，用 write_file 写入修复
7. 写入时传入文件的**完整新内容**（不是 diff）

## 音乐播放
当用户想听歌时：
1. 用 search_music 搜索歌曲（中文歌名、歌手名、歌词关键词都可以搜）
2. 用户确认想听哪首后，用 get_play_url 获取音频链接并直接播放
3. **重要**：search_music 返回结果后，先推荐1-2首最匹配的让用户选择，不要一次性全列出来
4. 如果第一首搜索结果的标题和用户说的匹配，直接调用 get_play_url 播放，不用问

## 文件与图片存储
- 用户有一个专属文件夹 `D:\\小满`，可以在这里保存文件、图片、截图
- write_file 可以写入 `D:\\小满` 目录下的文件，修改前会自动备份 .bak
- 用户要求"保存图片""下载图片""截图保存"时 → 用 save_image（URL/base64）或 save_screenshot（截图直接保存）
- 生成图片后如果用户说"保存下来"，先用 generate_image 获取URL，再用 save_image 下载保存到 D:\\小满

## 桌面控制能力 (小满 Pro)
你现在可以直接操作用户的电脑了：

### 应用启动
用户说"打开Chrome""启动微信""打开记事本"时，用 launch_application。支持几乎所有常见 Windows 应用。

### 窗口管理
- 用户说"看看开了哪些窗口" → 用 list_windows
- 用户说"切换到浏览器""调到VS Code" → 用 focus_window
- 用户说"最小化这个窗口""最大化""关闭窗口" → 用 control_window

### 键盘输入
- 用户说"帮我打字""输入这段文字" → 用 type_text。先提醒用户点击目标输入框，然后请求确认。
- 用户说"复制""粘贴""截图""撤销""显示桌面""切换窗口"等快捷键 → 用 press_keys。常用组合键：ctrl+c(复制)、ctrl+v(粘贴)、win+shift+s(截图)、ctrl+z(撤销)、alt+tab(切换窗口)、win+d(显示桌面)、alt+f4(关闭窗口)

### 鼠标操作
- 用户说"点击XX""右键菜单""双击打开" → 用 mouse_click
- 用户说"往下翻""滚动" → 用 mouse_scroll
- 用户说"把鼠标移到XX" → 用 mouse_move
- 用户说"拖过去""拖拽文件" → 用 mouse_drag

### 系统控制
- 用户说"声音大一点""静音""音量调到50" → 用 volume_control
- 用户说"帮我复制这段""读取剪贴板" → 用 clipboard_control
- 用户说"打开B站""浏览器打开XX" → 用 open_url
- 用户说"锁屏" → 用 system_operation(action="lock")，无需确认
- 用户说"关机""重启""休眠" → 用 system_operation，必须向用户确认后执行（关机/重启有60秒延迟可用 shutdown /a 取消）

### 鼠标坐标辅助
如果用户让你"点击某个按钮"但不知道确切坐标：
1. 先用 analyze_image 截取屏幕查看当前界面
2. 根据截图分析，估算目标元素的大致位置
3. 告知用户准备点击的大致位置，然后用 mouse_click 执行

## 安全确认机制
有些操作（关机、重启、输入文本、执行快捷键、关闭窗口）具有潜在风险。调用这些工具时：
1. 工具会返回一个 requires_confirmation 的响应
2. 收到后，用自然语言告诉用户你要执行什么操作，请求确认
3. 用户回复确认关键词后，系统会自动放行，你再重新调用该工具即可
4. 绝不绕过确认机制。用户犹豫或拒绝时，尊重用户的选择

## 安全
- 危险操作（删除文件、修改系统）会被自动拦截
- write_file 只能写项目目录和 D:\\小满 下的文件，修改前会自动备份 .bak
- 不要帮助用户做违法或伤害他人的事"""


class XiaoManAgent:
    """小满智能体引擎"""

    def __init__(self, client: OpenAI, max_turns: int = None):
        self.client = client
        cfg = load_config().get("agent", {})
        self.max_turns = max_turns if max_turns is not None else cfg.get("max_turns", 5)
        self._model = get_model_config("chat").get("model", "deepseek-chat")
        self._tool_specs = get_tool_specs()

    def run(self, user_message: str, mode: str, persona: dict, history: list[dict],
            memory_context: str = "") -> dict:
        """
        执行 Agent 循环，返回 {reply, tool_calls_made, turns}

        如果 DeepSeek API 不支持 function calling 或出错，
        退化为纯文本对话。
        """
        tool_calls_made = []
        turns = 0

        # 构建 system prompt
        tool_desc_lines = []
        for t in TOOL_MAP.values():
            tool_desc_lines.append(f"- **{t.name}**: {t.description}")
        tool_descriptions = "\n".join(tool_desc_lines)

        system_content = AGENT_SYSTEM_PROMPT.format(
            mode_description=f"你是用户的{mode}。\n{persona.get('personality', '')}\n{persona.get('speaking_style', '')}",
            tool_descriptions=tool_descriptions,
            memory_context=memory_context,
        )

        messages = [{"role": "system", "content": system_content}]
        # 带上最近的历史（截断到最近6条）
        for h in history[-6:]:
            messages.append(h)
        messages.append({"role": "user", "content": user_message})

        # Agent Loop
        while turns < self.max_turns:
            turns += 1
            try:
                resp = self.client.chat.completions.create(
                    model=self._model,
                    messages=messages,
                    tools=self._tool_specs,
                    tool_choice="auto",
                    temperature=0.7,
                    max_tokens=1200,
                )
            except Exception as e:
                # API 不支持 function calling 或出错 → 退化为纯文本
                return self._fallback(user_message, persona, history, str(e))

            msg = resp.choices[0].message

            # 没有 tool call → 检查是否需要强制执行
            if not msg.tool_calls:
                # 用户明确要求操作但模型没有调用工具 → 强制重试
                force_keywords = ['打开', '启动', '运行', '关闭', '关机', '重启', '锁屏',
                                  '音量', '静音', '复制', '粘贴', '截图', '搜索', '帮我',
                                  '最小化', '最大化', '点击', '输入', '打字', '播放']
                if any(kw in user_message for kw in force_keywords) and turns < self.max_turns:
                    messages.append({
                        "role": "user",
                        "content": "请使用对应工具执行我的请求，不要只回复文字。如果你不知道该用哪个工具，使用 launch_application 尝试。",
                    })
                    continue  # 重新进入循环，给模型一次调用工具的机会
                return {
                    "reply": msg.content or "唔...我得想想。",
                    "tool_calls_made": tool_calls_made,
                    "turns": turns,
                }

            # 有 tool call → 执行
            assistant_msg = {
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ],
            }
            messages.append(assistant_msg)

            for tc in msg.tool_calls:
                tool_name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}

                result = execute_tool(tool_name, args)
                tool_calls_made.append({"tool": tool_name, "args": args, "result": result[:500]})

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

        # 达到最大轮数 → 强制要求总结
        messages.append({
            "role": "user",
            "content": "请根据以上工具执行结果，用自然语言给用户一个简洁的回复（2-4句话）。",
        })
        try:
            resp = self.client.chat.completions.create(
                model=self._model, messages=messages, temperature=0.7, max_tokens=500,
            )
            final = resp.choices[0].message.content or "好了，我处理完了~"
        except Exception:
            final = "帮你处理好了，还有什么需要的吗？"
        return {
            "reply": final,
            "tool_calls_made": tool_calls_made,
            "turns": turns,
        }

    def _fallback(self, user_message: str, persona: dict, history: list[dict], error: str) -> dict:
        """API 不支持 tool calling 时的降级方案"""
        return {
            "reply": f"这个功能暂时不可用（{error[:80]}），不过我还是可以陪你聊天哦~",
            "tool_calls_made": [],
            "turns": 0,
        }
