"""LLM 호출 래퍼. 키가 없으면 오프라인(템플릿·규칙) 모드로 동작한다.

- temperature 0, 프롬프트 해시 캐시(재현성·비용)
- 호출 상한(max_calls) — OPS-035의 중단 조건을 서비스 자신에게도 적용
- 금액·일정 계산은 맡기지 않는다. 모델 출력의 숫자는 validate 단계에서 입력값과 대조한다.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


def _load_dotenv(root: Path) -> None:
    """저장소 루트의 .env를 읽어 환경변수에 넣는다(이미 설정된 값은 덮지 않음). 추가 패키지 없이 동작."""
    fp = root / ".env"
    if not fp.exists():
        return
    for line in fp.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v and not os.getenv(k.strip()):
            os.environ[k.strip()] = v


_load_dotenv(Path(__file__).resolve().parent.parent)


class CallLimitExceeded(RuntimeError):
    pass


class LLM:
    def __init__(self, cfg: dict, root: Path, provider: str | None = None):
        self.cfg = cfg["llm"]
        self.calls = 0
        self.cache = root / self.cfg["cache_dir"]
        self.cache.mkdir(parents=True, exist_ok=True)
        self.provider = provider or self._detect()
        self.log: list[dict] = []

    @staticmethod
    def _detect() -> str:
        if os.getenv("EDURENEW_LLM") == "offline":  # .env에 키가 있어도 규칙·템플릿 모드로(오프라인 기준값 재현용)
            return "offline"
        if os.getenv("ANTHROPIC_API_KEY"):
            return "anthropic"
        if os.getenv("OPENAI_API_KEY"):
            return "openai"
        return "offline"

    @property
    def online(self) -> bool:
        return self.provider in ("anthropic", "openai")

    def complete(self, system: str, prompt: str, max_tokens: int = 1500, *, response_schema: dict | None = None) -> str | None:
        if not self.online:
            return None
        model = os.getenv("EDURENEW_MODEL", "default")
        schema_key = "" if response_schema is None else json.dumps(response_schema, sort_keys=True)
        key = hashlib.sha256(f"{self.provider}|{model}|{self.cfg['temperature']}|{system}|{prompt}{schema_key}".encode()).hexdigest()[:20]
        fp = self.cache / f"{key}.json"
        if fp.exists():
            self.log.append({"key": key, "cached": True, "model": model})
            return json.loads(fp.read_text(encoding="utf-8"))["text"]
        if self.calls >= self.cfg["max_calls"]:
            raise CallLimitExceeded(f"LLM 호출 상한 {self.cfg['max_calls']}회 도달 — 실행을 멈추고 이유를 기록")
        self.calls += 1
        text = self._call(system, prompt, max_tokens, response_schema=response_schema) if response_schema else self._call(system, prompt, max_tokens)
        fp.write_text(json.dumps({"text": text}, ensure_ascii=False), encoding="utf-8")
        self.log.append({"key": key, "cached": False, "model": model})
        return text

    def complete_structured(self, system: str, prompt: str, schema: dict) -> str | None:
        return self.complete(system, prompt, response_schema=schema)

    def _call(self, system: str, prompt: str, max_tokens: int, *, response_schema: dict | None = None) -> str:  # pragma: no cover - 네트워크
        if self.provider == "anthropic":
            import anthropic
            client = anthropic.Anthropic(timeout=60, max_retries=2)
            model = os.getenv("EDURENEW_MODEL") or "claude-sonnet-5-5"
            r = client.messages.create(model=model, max_tokens=max_tokens, temperature=self.cfg["temperature"],
                                       system=system, messages=[{"role": "user", "content": prompt}])
            return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        from openai import OpenAI
        client = OpenAI(timeout=60, max_retries=2)
        model = os.getenv("EDURENEW_MODEL") or "gpt-4o-mini"
        options = {"response_format": {"type": "json_schema", "json_schema": {"name": "d3_evidence_selection", "strict": True, "schema": response_schema}}} if response_schema else {}
        r = client.chat.completions.create(model=model, temperature=self.cfg["temperature"], max_tokens=max_tokens,
                                           **options,
                                           messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}])
        return r.choices[0].message.content or ""
