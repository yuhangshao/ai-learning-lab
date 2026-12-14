r"""结构化输出实验：用户输入 → 模型返回 JSON → 解析 → pydantic 校验 → 失败反馈重试。

完整链路（已实现，你可以对照说明逐行读）：

    user_input
       │
       ▼
    call_model()  ──► 模型返回一段 JSON 文本（str）
       │
       ▼
    parse_json()  ──► 去掉 markdown 围栏，json.loads 成 dict
       │
       ▼
    validate()    ──► pydantic 校验，得到 Extraction 对象
       │
       ├─ 成功 → 返回
       └─ 失败 → 把"错误原因"追加进 messages，让模型重试一次

运行：
    .\.venv\Scripts\Activate.ps1
    python -m src.structured_output
"""

from __future__ import annotations

import json
import logging
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from src.chat_cli import build_client, load_settings

log = logging.getLogger("structured")

SYSTEM_PROMPT = """你是一个业务意图抽取器。只输出一个 JSON 对象，不要 markdown 代码块，不要任何解释。
JSON 结构必须严格如下：
{"intent": "<取值见下>", "slots": {"product": <字符串或null>, "warehouse": <字符串或null>, "quantity": <整数或null>}}
intent 只能是这三个之一：query_inventory（查库存）、place_order（下单）、check_price（查价格）。
用户输入含糊、无法确定意图时，intent 填 "unknown"，不确定的字段一律填 null，不要猜测或编造。"""


class Slots(BaseModel):
    product: str | None = None
    warehouse: str | None = None
    quantity: int | None = None


class Extraction(BaseModel):
    intent: Literal["query_inventory", "place_order", "check_price", "unknown"]
    slots: Slots = Field(default_factory=Slots)


def call_model(client, model: str, messages: list[dict]) -> str:
    """调模型拿原始文本。messages 由调用方传进来，这样重试时可以追加内容。"""
    resp = client.chat.completions.create(
        model=model,
        temperature=0,  # 抽取/分类任务要稳定，温度调低
        response_format={"type": "json_object"},  # DeepSeek 只支持 json_object
        messages=messages,
    )
    return resp.choices[0].message.content or ""


def parse_json(raw: str) -> dict:
    """把模型返回的文本解析成 dict。

    模型返回的是字符串，Python 不能直接按字典取字段，所以要 json.loads。
    模型偶尔会包 markdown 围栏（```json ... ```），先剥掉再解析。
    """
    text = raw.strip()

    if text.startswith("```"):
        lines = text.splitlines()
        if lines[-1].strip().startswith("```"):
            lines = lines[1:-1]
        else:
            lines = lines[1:]
        text = "\n".join(lines).strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise ValueError(f"不是合法 JSON：{text[:120]!r}") from e

    if not isinstance(data, dict):
        raise ValueError(f"JSON 顶层必须是对象，实际是 {type(data).__name__}")

    return data


def validate(data: dict) -> Extraction:
    """用 pydantic 把字典校验并转换成 Extraction 对象，不合法时抛 ValidationError。"""
    return Extraction.model_validate(data)


def extract(
    client, model: str, user_input: str, max_attempts: int = 2
) -> Extraction:
    """抽取意图；失败时把错误告诉模型，让它自己修正后重试。"""
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_input},
    ]

    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        raw = call_model(client, model, messages)
        log.info("第 %d 次原始输出: %s", attempt, raw[:300])

        try:
            return validate(parse_json(raw))
        except (ValueError, ValidationError) as e:
            last_error = e
            log.warning("第 %d 次校验失败: %s", attempt, e)

            if attempt == max_attempts:
                break  # 最后一次也失败，跳出循环后抛错

            # 关键两行：把这次的失败过程补进对话，让模型看到"自己错在哪"
            # 1) 它上次的坏输出，作为 assistant 消息
            messages.append({"role": "assistant", "content": raw})
            # 2) 我们的纠正说明，作为 user 消息
            messages.append(
                {
                    "role": "user",
                    "content": (
                        f"你的上一次输出不合法，校验错误是：{e}。"
                        "请修正后重新输出，只输出一个符合格式要求的 JSON 对象。"
                    ),
                }
            )

    assert last_error is not None
    raise last_error


SAMPLES = [
    "帮我查一下上海仓 A01 商品还有多少库存",
    "帮我看看那个东西还有没有",
    "给我来 200 个 B02，价格也看一下",
]


def main() -> None:
    s = load_settings()
    client = build_client(s)
    for text in SAMPLES:
        print("=" * 60)
        print("输入:", text)
        try:
            result = extract(client, s.model, text)
            print("解析成功:", result.model_dump())
        except Exception as e:
            print("失败:", type(e).__name__, e)


if __name__ == "__main__":
    main()
