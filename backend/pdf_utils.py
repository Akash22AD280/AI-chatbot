from __future__ import annotations

import io
from datetime import datetime
from typing import Dict, List

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.styles import ParagraphStyle

def build_chat_pdf(title: str, messages: List[Dict], metadata: Dict | None = None) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=0.65 * inch,
        leftMargin=0.65 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
        title=title,
        author="AI Chatbot",
    )

    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    title_style.textColor = colors.HexColor("#0ea5e9")
    normal = ParagraphStyle(
        "ChatBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=10.5,
        leading=14,
        spaceAfter=4,
        alignment=TA_LEFT,
    )
    label_style = ParagraphStyle(
        "ChatLabel",
        parent=styles["Heading4"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#111827"),
        spaceAfter=2,
    )
    meta_style = ParagraphStyle(
        "Meta",
        parent=styles["BodyText"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#6b7280"),
    )

    story = []
    story.append(Paragraph(title, title_style))
    story.append(Spacer(1, 0.12 * inch))
    story.append(Paragraph(f"Exported: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", meta_style))
    if metadata:
        meta_lines = [f"{k}: {v}" for k, v in metadata.items() if v not in (None, "", [])]
        if meta_lines:
            story.append(Paragraph(" | ".join(_escape(m) for m in meta_lines), meta_style))
    story.append(Spacer(1, 0.18 * inch))

    for idx, message in enumerate(messages, start=1):
        role = str(message.get("role", "user")).capitalize()
        content = message.get("content", "")
        story.append(Paragraph(f"{idx}. {role}", label_style))
        story.append(Paragraph(_escape(content).replace("\n", "<br/>"), normal))
        story.append(Spacer(1, 0.12 * inch))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes

def _escape(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
