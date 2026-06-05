from __future__ import annotations

from datetime import datetime
from typing import Dict, List

def clamp_history_for_export(messages: List[Dict], max_messages: int = 500) -> List[Dict]:
    if not isinstance(messages, list):
        return []
    normalized = []
    for msg in messages[-max_messages:]:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", "user")).strip().lower()
        content = str(msg.get("content", "")).strip()
        if role not in {"user", "assistant", "system"}:
            continue
        normalized.append({"role": role, "content": content})
    return normalized

def build_export_text(title: str, messages: List[Dict], metadata: Dict | None = None) -> str:
    lines = []
    lines.append(title)
    lines.append("=" * len(title))
    lines.append(f"Exported: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if metadata:
        for key, value in metadata.items():
            if value not in (None, "", []):
                lines.append(f"{key}: {value}")
    lines.append("")
    for message in messages:
        role = str(message.get("role", "user")).capitalize()
        content = str(message.get("content", "")).strip()
        lines.append(f"{role}:")
        lines.append(content)
        lines.append("")
    return "\n".join(lines).strip() + "\n"
