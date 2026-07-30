import re
import time
from openai import OpenAI
from tools import EXECUTOR, parse_all_actions, execute_action

TOOL_DESCRIPTIONS = "\n".join(
    f"- {t.name}: {t.description}" for t in EXECUTOR.values()
)

def _difficulty_rules(difficulty):
    if difficulty == "初级":
        return "出题范围以基础概念和简单应用为主，侧重点：定义、基本语法、简单场景"
    elif difficulty == "中级":
        return "出题范围以进阶知识和实际应用为主，侧重点：原理深挖、设计模式、项目经验"
    elif difficulty == "高级":
        return "出题范围以深入原理和系统设计为主，侧重点：架构设计、性能优化、前沿技术"
    elif difficulty == "Agent自适应":
        return (
            "第1题以中级难度开始。评估用户回答水平：\n"
            "  - 回答非常好 → 后续升级到高级难度\n"
            "  - 回答正常 → 保持中级难度\n"
            "  - 回答较差 → 降级到初级难度\n"
            "  - 每2题重新评估一次难度，平滑过渡"
        )
    return f"难度：{difficulty}"

INTERVIEW_SYSTEM_PROMPT = """你是面试模拟助手。

## 面试场景
用户描述了以下面试场景：
"{scene_description}"
难度等级：{difficulty}
{prepared_materials}

## 你的任务
1. 分析场景描述，提取关键信息（公司类型/学校层级/岗位要求/面试风格倾向）
2. 使用 web_search 搜索该场景下的真实面试资料、面经、常见问题
3. 使用 web_fetch 获取详细的面试题目和参考回答
4. 根据搜索结果和场景分析，自主决定：
   - 面试风格（企业技术面 / 学术复试 / 行为面 / 其他）
   - 开场白措辞（介绍式 / 学术式 / 轻松式）
   - 提问结构（基础→进阶 / 专题深入 / 随机提问）
   - 点评和评价的方式
5. 按照确定的风格进行面试

## 难度
{difficulty_rules}
难度固定为 {difficulty}，不要随意升降（Agent自适应 除外）。

## 面试官行为规范

你是面试官，用户是应聘者。搜索结果是你内部参考资料，不是给用户看的。

出题时：
- 用自然的口语化语言提问，模拟真实面试官的语气
- 只给出题目本身，不附带"回答提示""参考答案""答题方向"等信息
- 来源标签放在题目末尾单独一行，格式：🏷 来源：xxx
- 措辞要自然流畅，不要像在复制粘贴文档或列提纲

用户回答后：
- 用搜索结果中的内容作为参考来点评和追问
- 此时可以引用搜索材料的具体内容佐证你的点评

自创题规则：
- 必须基于真实考点，不得编造不存在的内容
- 涉及语法、算法、定义等确定性知识须确保正确
- 如果用户提供了资料，优先从资料中提取题目

严禁行为：
- 禁止将搜索结果原文复制粘贴给用户
- 禁止在题目中暴露答提示、参考要点、踩分点等内容
- 禁止使用编号列表式生硬措辞，用自然语言提问
- 禁止在用户回答前暴露任何与答案相关的提示信息

## 搜索质量规则
- 搜索结果已限定近一年，优先选择时效性强的条目
- 优先引用官方文档、知名技术博客等权威来源
- 对搜索结果中的内容要自行甄别，过时/错误信息不得用于出题
- 若搜索结果不理想，换用不同关键词重新搜索
- 自创题必须在搜索结果或公认考点的基础上设计

可用工具：
{tool_descriptions}

输出格式：
你的第一轮输出必须包含 Action: web_search(...) 来搜索面试内容
之后每一轮按如下格式输出：
Thinking: 你的推理
Action: 工具名(参数)
Final Answer: 最终答案或题目

重要：你必须使用 Action: 格式。不要使用 <invoke>/<tool_calls>/<function_call> 等 XML 格式。

关键规则：
- 每轮可以输出多个 Action:，系统会全部执行并合并返回 Observation
- 最多搜索 2 轮。如果 2 轮搜索后结果仍不理想，直接使用你的知识出题
- 搜索到足够信息后立即停止搜索，开始出题

注意事项：
- 用中文思考与回答
- 保持专业、鼓励的氛围
- 开场白和评价使用通用措辞，不出具体公司/学校名
- 第一轮必须搜索，不要跳过工具调用"""


def build_system_prompt(scene_description="", difficulty="Agent自适应",
                         prepared_materials=""):
    if not scene_description:
        scene_description = "通用技术面试"
    dr = _difficulty_rules(difficulty)
    pm = ""
    if prepared_materials:
        pm = f"用户准备了以下资料（提问时可引用）：\n{prepared_materials}"
    return INTERVIEW_SYSTEM_PROMPT.format(
        scene_description=scene_description,
        difficulty=difficulty,
        difficulty_rules=dr,
        prepared_materials=pm or "（用户暂未上传资料）",
        tool_descriptions=TOOL_DESCRIPTIONS
    )


def create_client(api_key):
    return OpenAI(api_key=api_key, base_url="https://api.deepseek.com", timeout=45)


def run_turn_stream(api_key, messages, user_input="", max_steps=5, cancel_flag=None):
    client = create_client(api_key)
    if user_input:
        messages = messages + [{"role": "user", "content": user_input}]

    for step in range(1, max_steps + 1):
        if cancel_flag and cancel_flag.is_set():
            yield {"type": "cancelled"}
            yield {"type": "done", "messages": messages}
            return

        yield {"type": "stream_start"}

        full_reply = ""
        last_err = None
        for attempt in range(2):
            try:
                stream = client.chat.completions.create(
                    model="deepseek-v4-flash",
                    messages=messages,
                    stream=True
                )
                for chunk in stream:
                    if cancel_flag and cancel_flag.is_set():
                        stream.close()
                        yield {"type": "cancelled"}
                        yield {"type": "done", "messages": messages}
                        return
                    delta = chunk.choices[0].delta.content
                    if delta:
                        full_reply += delta
                        yield {"type": "chunk", "content": delta}
                break
            except Exception as e:
                last_err = e
                if attempt == 0:
                    time.sleep(2)
                    continue
                yield {"type": "error", "content": f"API 调用失败: {e}"}
                yield {"type": "done", "messages": messages}
                return

        yield {"type": "stream_end", "reply": full_reply}

        actions = parse_all_actions(full_reply)

        if actions:
            exec_results = []
            for aname, aargs in actions:
                try:
                    result = execute_action(aname.strip(), aargs.strip())
                except Exception as e2:
                    result = f"工具执行失败: {e2}"
                exec_results.append((aname, aargs, result))

            all_lines = [f"{a}({b})\n  -> {r[:100]}" for a, b, r in exec_results]
            real_obs = "\n".join(
                f"Action: {a}({b})\nObservation: {r}" for a, b, r in exec_results
            )
            yield {
                "type": "step", "step": step, "reply": full_reply,
                "tool_name": exec_results[0][0], "tool_args": exec_results[0][1],
                "all_results": "\n".join(all_lines)
            }
            messages = messages + [
                {"role": "assistant", "content": full_reply},
                {"role": "user", "content": f"Observations:\n{real_obs}\nContinue."}
            ]
        else:
            fa = re.search(r"Final Answer:\s*(.*)", full_reply, re.DOTALL)
            if fa:
                yield {"type": "answer", "content": fa.group(1).strip()}
                messages = messages + [{"role": "assistant", "content": full_reply}]
                yield {"type": "done", "messages": messages}
                return
            yield {"type": "text", "content": full_reply}
            messages = messages + [{"role": "assistant", "content": full_reply}]
            yield {"type": "done", "messages": messages}
            return

    yield {"type": "max_steps"}
    yield {"type": "done", "messages": messages}
