"""LLM 生成小红书笔记（标题 + 正文 + 标签）。"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import List

from openai import OpenAI

from config import LLM_API_KEY, LLM_BASE_URL, LLM_MODEL

SYSTEM_PROMPT = """你是小红书 50 万粉的知识科普博主，擅长把复杂原理讲成大白话。
文风：幽默，口语化、有温度。
禁止：首先/其次/总而言之/在当今社会 等 AI 八股。
输出严格 JSON，不要额外解释。"""

USER_PROMPT = """围绕主题【{topic}】产出 {count} 条小红书笔记。

每条要求：
1. title（≤18字）：标题党风格，数字反差/痛点共鸣/悬念，含高频搜索词
2. content（280-320字）：大白话讲透原理→一句话结论+轻互动，可用≤3个emoji，禁止过度营销和AI八股
3. tags：3-5个高热度标签，不带#

JSON 格式：{{"notes": [{{"title":"..","content":"..","tags":[".."]}}]}}"""


@dataclass
class Note:
    title: str
    content: str
    tags: List[str]


def generate_notes(topic: str, count: int = 20) -> List[Note]:
    """调用 LLM 生成笔记。"""
    if not LLM_API_KEY:
        raise RuntimeError("未设置 LLM_API_KEY，请在 .env 中配置")
    print(123123123)
    client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key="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",
    )
    print(client)
    resp = client.chat.completions.create(
        model="tencent/hy3-preview:free",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT.format(topic=topic, count=count)},
        ],
        extra_body={"reasoning": {"enabled": True}}
    )
    raw = resp.choices[0].message.content or ""
    # 剥掉可能的 ```json 包裹
    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.S)
    raw = match.group(1) if match else raw.strip()
    data = json.loads(raw)

    items = data.get("notes") or data.get("data") or []
    notes: List[Note] = []
    for item in items:
        title = (item.get("title") or "").strip()
        content = (item.get("content") or "").strip()
        if not title or not content:
            continue
        tags = [str(t).lstrip("#").strip() for t in (item.get("tags") or []) if str(t).strip()]
        notes.append(Note(title=title, content=content, tags=tags[:5]))

    if not notes:
        raise RuntimeError(f"LLM 返回解析为空：{raw[:200]}")
    return notes
