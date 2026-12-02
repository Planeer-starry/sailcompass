"""对话类 Agent：协商改写 / Tab 追问 / 首页自由问答 / 多语翻译。"""
from ..storage import memory as task_manager
from ..storage.llm_trace import llm_scope
from .client import build_info_text, call_llm, call_llm_messages, load_prompt
from .market_copy import build_translation_brief


# ---------- 协商改写 ----------
def revise_section(section: str, current: str, instruction: str, info: dict, cfg=None) -> str:
    """只改当前一段；保持 Markdown 结构，不改事实与数字"""
    system = load_prompt("revision")
    user = build_info_text(info) + f"\n\n===== 当前段落（{section}）=====\n" + current + "\n\n===== 修改要求 =====\n" + instruction
    return call_llm(system, user, temperature=0.3, cfg=cfg)


# ---------- 小海螺 · 追问助手 ----------
CHAT_SYSTEM_PROMPT = (
    "你是出海罗盘的助手小海螺，基于给定的报告内容回答用户追问，"
    "只依据报告内容回答，不知道就说不知道，不要编造。"
    "回答用简体中文，简洁直接，必要时引用报告原文。"
)


def answer_question(task_id: str, tab: str, context: str, question: str, cfg=None) -> str:
    """小海螺：基于当前页报告内容回答追问；多轮历史存内存，每个 task_id+tab 最多保留最近 10 轮"""
    system = CHAT_SYSTEM_PROMPT + "\n\n===== 当前页面报告内容 =====\n" + context
    messages = [{"role": "system", "content": system}]
    messages += task_manager.get_chat_history(task_id, tab)
    messages.append({"role": "user", "content": question})
    with llm_scope(task_id, tab):
        answer = call_llm_messages(messages, temperature=0.3, cfg=cfg)
    task_manager.append_chat(task_id, tab, question, answer)
    return answer


# ---------- 小海螺 · 首页自由问答（独立于 Tab 追问：无需任务/报告，纯常识问答） ----------
def ask_conch(question: str, history: list, cfg=None) -> str:
    """首页自由问答：无报告上下文，history 为前端带来的最近对话（已由路由层截到 6 条）"""
    messages = [{"role": "system", "content": load_prompt("ask")}]
    messages += [{"role": m["role"], "content": m["content"]} for m in history]
    messages.append({"role": "user", "content": question})
    return call_llm_messages(messages, temperature=0.3, cfg=cfg)


# ---------- 05 多语翻译 ----------
def translate_text(
    text: str,
    doc_type: str,
    languages: list,
    terms: str = "",
    market: str = "",
    platform: str = "",
    cfg=None,
) -> str:
    """翻译说明书/上架文案/合同；上架文案按市场本地化，每种语言附中文对照"""
    system = load_prompt("translate")
    lang_text = "、".join(languages) if languages else "未指定"
    user = (
        f"材料类型：{doc_type}\n"
        f"目标市场：{market or '未提供'}\n"
        f"目标平台：{platform or '未提供'}\n"
        f"目标语言：{lang_text}\n"
        f"术语要求：{terms or '无'}\n\n"
    )
    brief = build_translation_brief(doc_type, market, platform, languages)
    if brief:
        user += brief + "\n\n"
    user += f"原文：\n{text}"
    return call_llm(system, user, temperature=0.2, cfg=cfg)
