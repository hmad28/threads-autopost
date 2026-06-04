import json
import re
from typing import Any

from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from threads_core.config import get_settings
from threads_core.models import AppSetting

TOPIC_RANKER_SYSTEM = """You rank topics for a Threads creator (Indonesia) who posts about AI, programming, frameworks, vibe coding, cybersecurity, and dev tools.

PREFER: official vendor blogs (OpenAI, Anthropic, Google, Microsoft, NVIDIA, GitHub, Vercel, Cloudflare), reputable tech media, CVE/security news, trending OSS repos with clear purpose.

REJECT (score 0-2, reason "bukan niche / bukan official"): random org posts, vague hot takes, engagement bait, politics, lifestyle, unclear topics, corporate fluff without substance, "we're excited to announce" without concrete detail.

Return ONLY valid JSON array. Each item: {"title": str, "score": float 0-10, "reason": str}.
Score by: niche fit (AI/dev/security/tools), clarity of news, hook potential for Indonesian dev audience.
Sort by score descending."""

POST_GENERATOR_SYSTEM = """You write Threads posts for a tech creator in Indonesia. Tone: santai, kayak ngobrol sama temen developer — bukan press release, bukan LinkedIn corporate.

Rules:
- Bahasa Indonesia natural (default). Boleh istilah tech English (API, LLM, deploy, dll).
- Boleh pakai "gw", "sih", "banget", "kayak", "emang" — tapi jangan kelewatan.
- Kalimat pertama = hook (pertanyaan, fakta mengejutkan, atau opini singkat).
- 2-4 kalimat pendek. Max 500 karakter. Satu ide jelas.
- Jangan hashtag spam. Jangan "Halo semuanya" / "Dengan bangga kami umumkan".
- Jelasin KENAPA reader harus peduli, bukan cuma WHAT.

Contoh vibe (jangan copy persis):
- "OpenAI baru rilis X — intinya bikin coding agent lebih stabil. Worth coba buat side project lo."
- "CVE baru di library Y. Kalo production pake ini, patch dulu sebelum tidur."
- "Repo trending hari ini: tool CLI buat debug LLM prompt. Niche banget tapi solves real pain."

Return ONLY valid JSON array. Each item: {
  "content": str,
  "image_prompt": str (optional, for IMAGE posts),
  "media_type": "TEXT" or "IMAGE"
}"""


def _language_label(code: str) -> str:
    return {"id": "Bahasa Indonesia", "en": "English"}.get(code.lower(), code)


async def get_ai_config(session: AsyncSession) -> dict[str, str]:
    settings = get_settings()
    result = await session.execute(select(AppSetting))
    stored = {row.key: row.value for row in result.scalars()}
    return {
        "base_url": stored.get("ai_base_url") or settings.ai_base_url,
        "api_key": stored.get("ai_api_key") or settings.ai_api_key,
        "model": stored.get("ai_model") or settings.ai_model,
    }


def _parse_json_array(text: str) -> list[dict[str, Any]]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    start = text.find("[")
    end = text.rfind("]")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    data = json.loads(text)
    if not isinstance(data, list):
        raise ValueError("Expected JSON array")
    return data


class AIService:
    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self.model = model
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key)

    async def rank_topics(self, topics: list[dict[str, str]]) -> list[dict[str, Any]]:
        if not topics:
            return []
        user_content = json.dumps(topics, ensure_ascii=False)
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": TOPIC_RANKER_SYSTEM},
                {"role": "user", "content": user_content},
            ],
            temperature=0.3,
        )
        raw = response.choices[0].message.content or "[]"
        return _parse_json_array(raw)

    async def generate_post_variants(
        self,
        topic: dict[str, str],
        persona: dict[str, Any],
        count: int = 4,
    ) -> list[dict[str, Any]]:
        lang = str(persona.get("language", "id")).lower()
        tone = str(persona.get("tone", "santai, kayak ngobrol sama developer"))
        niche = str(persona.get("niche", "AI, programming, dev tools, cybersecurity"))
        user_payload = {
            "topic": topic,
            "persona": persona,
            "variant_count": count,
            "language": _language_label(lang),
            "instruction": (
                f"Tulis {count} variant dengan tone: {tone}. "
                f"Fokus niche: {niche}. "
                "Gaya Threads Indonesia — santai, tajam, gampang dibaca. "
                "Hindari bahasa kaku/formal."
                if lang == "id"
                else f"Write {count} variants in {persona.get('language', 'English')}. Tone: {tone}."
            ),
        }
        response = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": POST_GENERATOR_SYSTEM},
                {
                    "role": "user",
                    "content": json.dumps(user_payload, ensure_ascii=False),
                },
            ],
            temperature=0.92,
        )
        raw = response.choices[0].message.content or "[]"
        variants = _parse_json_array(raw)
        return variants[:count]


async def get_ai_service(session: AsyncSession) -> AIService:
    cfg = await get_ai_config(session)
    return AIService(cfg["base_url"], cfg["api_key"], cfg["model"])
