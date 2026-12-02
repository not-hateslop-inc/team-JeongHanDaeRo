"""교육 자료의 최소한의 표식. 코드·본문·식별자는 그대로 둔다."""
import re


def page_icon(cfg: dict, families: list[str] | None = None, *, guide: bool = False) -> dict | None:
    styles = cfg.get("materials", {}).get("presentation", {})
    palette = styles.get("page_icons", {})
    emoji = styles.get("guide_icon") if guide else next((palette[f] for f in families or [] if f in palette), styles.get("default_icon"))
    return {"type": "emoji", "emoji": emoji} if emoji else None


def decorate_headings(markdown: str, cfg: dict) -> str:
    icons = cfg.get("materials", {}).get("presentation", {}).get("section_icons", {})
    lines, in_code = [], False
    for line in markdown.splitlines(keepends=True):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        match = re.fullmatch(r"(## )([^\r\n]+)(\r?\n)?", line) if not in_code else None
        if match and match[2] in icons:
            line = f"{match[1]}{match[2]} {icons[match[2]]}{match[3] or ''}"
        lines.append(line)
    return "".join(lines)
