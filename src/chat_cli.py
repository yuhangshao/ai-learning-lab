"""多轮对话 CLI —— 第 3 周的第一个真实可跑程序。

目标不是"能聊天"，而是把四个工程习惯一次练到：
1. 密钥从环境变量读，绝不写死在代码里；
2. 有日志（不是 print 调试）；
3. 网络调用有超时与重试；
4. 对话历史自己管理（messages 列表就是 LLM 的记忆）。

运行：
    python -m src.chat_cli
    （在项目根目录，即 ai-learning-lab/ 下执行）
"""

from __future__ import annotations

import logging
import os
import sys
import time
from dataclasses import dataclass

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

# ---------------------------------------------------------------- 日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stderr,  # 日志走 stderr，stdout 留给正文输出
)
log = logging.getLogger("chat")


# ---------------------------------------------------------------- 配置
@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    model: str
    timeout: float = 60.0
    max_retries: int = 3


def load_settings() -> Settings:
    """从 .env / 环境变量读配置，缺关键项直接报错退出。"""
    load_dotenv()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        log.error("缺少 LLM_API_KEY：请复制 .env.example 为 .env 并填入密钥")
        raise SystemExit(1)
    return Settings(
        api_key=api_key,
        base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").strip(),
        model=os.getenv("LLM_MODEL", "deepseek-chat").strip(),
    )


# ---------------------------------------------------------------- 客户端
def build_client(s: Settings) -> OpenAI:
    return OpenAI(
        api_key=s.api_key,
        base_url=s.base_url,
        timeout=s.timeout,
        max_retries=0,  # 重试逻辑自己写，便于加日志和退避
    )


# ---------------------------------------------------------------- 调用
def chat_once(client: OpenAI, model: str, messages: list[dict], max_retries: int) -> str:
    """带指数退避重试的单次调用。返回完整回复文本并打印 usage。"""
    for attempt in range(1, max_retries + 1):
        try:
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.7,
                stream=True,
            )
            return _consume_stream(resp)
        except AuthenticationError:
            # 鉴权错误：密钥错了重试多少次都一样，直接失败
            log.error("鉴权失败：检查 LLM_API_KEY 是否正确、是否过期")
            raise SystemExit(1)
        except BadRequestError as e:
            # 400：请求本身不合法（上下文超长、参数错误等），重试没有意义
            log.error("请求不合法：%s", e.message)
            raise SystemExit(1)
        except (RateLimitError, APITimeoutError, APIConnectionError, InternalServerError) as e:
            # 只有“暂时性错误”才重试：限流 429、超时、网络断开、服务端 5xx
            wait = 2 ** (attempt - 1)
            if attempt == max_retries:
                log.error("重试 %d 次仍失败：%s", max_retries, e)
                raise
            log.warning("第 %d 次失败（%s），%ds 后重试", attempt, type(e).__name__, wait)
            time.sleep(wait)
        except Exception as e:  # 兜底：未知错误打印类型+消息，不吞异常
            log.error("未预期错误 %s: %s", type(e).__name__, e)
            raise
    raise RuntimeError("unreachable")


def _consume_stream(resp) -> str:
    """消费流式响应：边收边打印，最后返回完整文本。"""
    parts: list[str] = []
    usage = None
    for chunk in resp:
        if chunk.usage:
            usage = chunk.usage
        if not chunk.choices:
            continue  # 有些兼容接口最后一个 chunk 不带 choices
        delta = chunk.choices[0].delta
        if delta and delta.content:
            parts.append(delta.content)
            print(delta.content, end="", flush=True)
    print()
    if usage:
        log.info(
            "usage: prompt=%s completion=%s total=%s",
            usage.prompt_tokens,
            usage.completion_tokens,
            usage.total_tokens,
        )
    return "".join(parts)


# ---------------------------------------------------------------- 主循环
def main() -> None:
    # 管道/重定向输入时，shell 可能用系统本地编码解码，产生孤立代理字符（\udcxx），
    # 直接发给 API 会抛 UnicodeEncodeError。非终端场景统一按 UTF-8 重读，坏字节替换掉。
    if not sys.stdin.isatty():
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    s = load_settings()
    client = build_client(s)
    log.info("模型=%s base_url=%s", s.model, s.base_url)

    system_prompt = "你是一个严谨的技术助手，回答简洁、先给结论再给依据。不懂就直说。"
    messages: list[dict] = [{"role": "system", "content": system_prompt}]

    print("输入问题开始对话；命令：/clear 清空历史，/history 查看历史，/exit 退出\n")
    while True:
        try:
            user_input = input("你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见")
            break

        if not user_input:
            continue
        if user_input == "/exit":
            break
        if user_input == "/clear":
            messages = [{"role": "system", "content": system_prompt}]
            log.info("历史已清空")
            continue
        if user_input == "/history":
            for i, m in enumerate(messages):
                print(f"[{i}] {m['role']}: {m['content'][:80]}")
            continue

        messages.append({"role": "user", "content": user_input})
        try:
            reply = chat_once(client, s.model, messages, s.max_retries)
        except Exception:
            # 失败时把这条 user 消息撤回，避免污染下一轮上下文
            messages.pop()
            log.error("本轮调用失败，已回滚该条消息。可重试或检查网络/额度。")
            continue

        messages.append({"role": "assistant", "content": reply})
        log.info("当前轮次=%d，历史消息数=%d", len(messages) // 2, len(messages))


if __name__ == "__main__":
    main()
