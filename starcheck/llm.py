# -*- coding: utf-8 -*-
"""可选的大模型接口（OpenAI 兼容 / DeepSeek）。

没有 API Key 时，整个项目会自动使用离线规则模式。
"""
import json
import os
import urllib.error
import urllib.request


def get_api_key():
    return os.getenv("STARCHECK_API_KEY") or os.getenv("DEEPSEEK_API_KEY")


def is_available() -> bool:
    return bool(get_api_key())


def chat(messages, model=None, temperature=0.2, timeout=40):
    """调用兼容 OpenAI 的 chat/completions 接口，失败返回 None。"""
    api_key = get_api_key()
    if not api_key:
        return None
    base = os.getenv("STARCHECK_BASE_URL", "https://api.deepseek.com").rstrip("/")
    url = base + "/chat/completions"
    model = model or os.getenv("STARCHECK_MODEL", "deepseek-chat")
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"].strip()
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, IndexError, TimeoutError, ValueError):
        # 网络/密钥/接口异常时静默降级到离线规则回答。
        return None
