import httpx
from fastapi import HTTPException
from database.config import settings

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


async def call_openrouter(messages: list, max_tokens: int = 1000, model: str | None = None, temperature: float | None = None, timeout: float = 30) -> str:
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY not set in .env")
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": settings.frontend_url,
        "X-Title": "QuiZee",
    }
    payload = {
        "model": model or settings.openrouter_model,
        "messages": messages,
        "max_tokens": max_tokens,
    }
    if temperature is not None:
        payload["temperature"] = temperature
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(OPENROUTER_URL, headers=headers, json=payload)
        r.raise_for_status()
        data = r.json()
        if "choices" not in data:   # OpenRouter sometimes answers 200 with {"error": ...}
            raise RuntimeError(str(data.get("error") or data)[:300])
        return data["choices"][0]["message"]["content"] or ""
