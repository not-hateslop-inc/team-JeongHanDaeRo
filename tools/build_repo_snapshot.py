"""GitHub 실습 저장소(로컬 clone)를 읽어 data/snapshot/repos.json 을 만든다.

사용법:
    python tools/build_repo_snapshot.py <clone_dir>

clone_dir 아래에 not-hateslop-inc/edu-* 저장소들이 clone 되어 있어야 한다.
원본 저장소는 읽기만 한다.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

EDU_RE = re.compile(r"EDU-\d{4}-H[12]-\d{2}")
CODE_EXT = {".py", ".ipynb"}

PATTERNS = {
    # 공식 대체(마이그레이션 게이트) 후보
    "uses_agentexecutor": r"AgentExecutor|initialize_agent",
    # OPS-035 게이트 5항목
    "has_step_limit": r"recursion_limit|max_iterations|MAX_STEPS|max_steps|MAX_ROUNDS|max_rounds",
    "has_timeout": r"timeout\s*=|TIMEOUT",
    "has_retry": r"max_retries|MAX_RETRIES|retry|Retry",
    "has_trace": r"trace|Trace|tracing|LANGSMITH|langsmith|jsonl",
    # LLM 호출 여부 (OPS-035 게이트 적용 대상 판단)
    "calls_llm": r"OpenAI\(|ChatOpenAI|client\.chat\.completions|client\.responses|anthropic|init_chat_model",
    "is_agent": r"tool_calls|bind_tools|create_agent|create_react_agent|StateGraph|AgentExecutor|@tool",
}
KEY_LABEL_RE = re.compile(r"교육용|행사용|정기 교육용|EDU_KEY|EVENT_KEY")
SELF_DEPRECATION_RE = re.compile(r"새로 시작한다면|새로 시작하면|이전 기준|기준입니다\. 2026|legacy|레거시|deprecated", re.I)


def read_text(p: Path, limit: int = 200_000) -> str:
    try:
        return p.read_text(encoding="utf-8", errors="ignore")[:limit]
    except OSError:
        return ""


def parse_requirements(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        m = re.match(r"([A-Za-z0-9_.\-\[\]]+)\s*(.*)", line)
        if m:
            out.append({"package": m.group(1).split("[")[0].lower(), "spec": m.group(2).strip()})
    return out


def last_commit(repo: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(repo), "log", "-1", "--format=%H %cI"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""


def scan_repo(repo: Path) -> dict:
    readme = read_text(repo / "README.md")
    code_files = [p for p in repo.rglob("*") if p.suffix in CODE_EXT and ".git" not in p.parts
                  and "submissions" not in p.parts]
    code = "\n".join(read_text(p, 60_000) for p in code_files)
    env_example = "\n".join(read_text(p) for p in repo.rglob(".env.example"))
    flags = {k: bool(re.search(v, code)) for k, v in PATTERNS.items()}
    flags["has_key_label"] = bool(KEY_LABEL_RE.search(readme + env_example))
    evidence = {}
    for k, v in PATTERNS.items():
        for p in code_files:
            t = read_text(p, 60_000)
            m = re.search(v, t)
            if m:
                line_no = t[: m.start()].count("\n") + 1
                evidence[k] = f"{p.relative_to(repo)}:{line_no}"
                break
    self_dep = [ln.strip() for ln in readme.splitlines() if SELF_DEPRECATION_RE.search(ln)]
    return {
        "repo": repo.name,
        "url": f"https://github.com/not-hateslop-inc/{repo.name}",
        "edu_ids": sorted(set(EDU_RE.findall(readme))),
        "readme": readme[:6000],
        "requirements": parse_requirements(read_text(repo / "requirements.txt")),
        "flags": flags,
        "evidence": evidence,
        "self_deprecation": self_dep[:3],
        "code_files": len(code_files),
        "last_commit": last_commit(repo),
    }


def main() -> None:
    clone_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "../data_raw/repos")
    repos = sorted(p for p in clone_dir.iterdir() if p.is_dir() and p.name.startswith("edu-"))
    data = {
        "collected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "https://github.com/not-hateslop-inc (public edu-* repositories, read-only)",
        "repos": [scan_repo(r) for r in repos],
    }
    out = Path(__file__).resolve().parents[1] / "data" / "snapshot" / "repos.json"
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {out} ({len(data['repos'])} repos)")


if __name__ == "__main__":
    main()
