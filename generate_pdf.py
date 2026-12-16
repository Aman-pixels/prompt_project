"""Generate a clean, monochromatic PDF explaining the CAT / IPDPO project."""
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#111111")
STONE_DARK = colors.HexColor("#555550")
STONE_BORDER = colors.HexColor("#CCCCCC")
PAPER_ALT = colors.HexColor("#F4F4F0")
CALLOUT_BG = colors.HexColor("#EAEAE4")


def add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8.5)
    canvas.setFillColor(STONE_DARK)
    canvas.drawString(20 * mm, 12 * mm, "CAT // Interactive Project Development Prompt Optimizer (IPDPO)")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(output_path: Path):
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=22 * mm,
        title="CAT (IPDPO) - Project Overview & Capabilities",
        author="Aman",
    )

    base = getSampleStyleSheet()
    styles = {
        "kicker": ParagraphStyle(
            "kicker", parent=base["Normal"], fontName="Courier-Bold", fontSize=9,
            textColor=STONE_DARK, spaceAfter=4
        ),
        "title": ParagraphStyle(
            "title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=22,
            leading=26, textColor=INK, spaceAfter=6, alignment=0
        ),
        "subtitle": ParagraphStyle(
            "subtitle", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=11.5,
            leading=16, textColor=STONE_DARK, spaceAfter=16
        ),
        "h1": ParagraphStyle(
            "h1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=14,
            leading=18, textColor=INK, spaceBefore=14, spaceAfter=6
        ),
        "h2": ParagraphStyle(
            "h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11.5,
            leading=15, textColor=INK, spaceBefore=10, spaceAfter=4
        ),
        "body": ParagraphStyle(
            "body", parent=base["Normal"], fontName="Helvetica", fontSize=10,
            leading=14.5, textColor=INK, spaceAfter=6
        ),
        "bullet": ParagraphStyle(
            "bullet", parent=base["Normal"], fontName="Helvetica", fontSize=9.8,
            leading=14, textColor=INK, leftIndent=14, firstLineIndent=-8, spaceAfter=4
        ),
        "code": ParagraphStyle(
            "code", parent=base["Normal"], fontName="Courier", fontSize=8.8,
            leading=12, textColor=INK, leftIndent=10, spaceAfter=6
        ),
    }

    def tbl_style(col_widths, header=True):
        cmds = [
            ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("LEADING", (0, 0), (-1, -1), 12.5),
            ("TEXTCOLOR", (0, 0), (-1, -1), INK),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.5, STONE_BORDER),
        ]
        if header:
            cmds.extend([
                ("BACKGROUND", (0, 0), (-1, 0), INK),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PAPER_ALT]),
            ])
        else:
            cmds.append(("ROWBACKGROUNDS", (0, 0), (-1, -1), [PAPER_ALT, colors.white]))
        return TableStyle(cmds)

    def make_table(data, widths, header=True):
        wrapped = []
        for r_idx, row in enumerate(data):
            w_row = []
            for cell in row:
                if header and r_idx == 0:
                    w_row.append(Paragraph(f"<font color='#FFFFFF'><b>{cell}</b></font>", styles["body"]))
                else:
                    w_row.append(Paragraph(cell, styles["body"]))
            wrapped.append(w_row)
        t = Table(wrapped, colWidths=widths, repeatRows=1 if header else 0)
        t.setStyle(tbl_style(widths, header=header))
        return t

    story = []

    # Cover / Header
    story.append(Paragraph("PROJECT OVERVIEW &amp; CAPABILITIES SPECIFICATION", styles["kicker"]))
    story.append(Paragraph("CAT — Interactive Project Development Prompt Optimizer (IPDPO)", styles["title"]))
    story.append(Paragraph(
        "A local-first, context-aware prompt engineering workbench with Hybrid RAG, heuristic quality scoring, "
        "Gemini 2.5 Flash refinement, immutable versioning, and a minimalistic Web Dashboard + CLI.",
        styles["subtitle"]
    ))

    meta = [
        ["<b>Project Name</b>", "CAT (Interactive Project Development Prompt Optimizer / IPDPO)"],
        ["<b>Core Purpose</b>", "Structured prompt synthesis, quality evaluation, versioning &amp; context retrieval"],
        ["<b>Interfaces</b>", "Minimalistic Web Dashboard UI (FastAPI) &amp; Python CLI (Typer + Rich)"],
        ["<b>AI &amp; Search</b>", "Google GenAI SDK (gemini-2.5-flash) + Hybrid RAG (SQLite FTS5 &amp; ChromaDB)"],
        ["<b>Persistence</b>", "Local SQLite 3 (WAL mode, 6 relational tables + FTS5 virtual table)"],
        ["<b>Verification</b>", "16 automated pytest unit &amp; integration tests passing (100% offline-capable)"],
    ]
    story.append(make_table(meta, [42 * mm, 128 * mm], header=False))
    story.append(Spacer(1, 10))

    # 1. What It Is & Why It Exists
    story.append(Paragraph("1. What Is CAT (IPDPO) &amp; Why Was It Built?", styles["h1"]))
    story.append(Paragraph(
        "Developers increasingly rely on Large Language Models (ChatGPT, Claude, Gemini, Copilot) for software "
        "engineering, yet AI output quality is strictly limited by prompt quality. Developers routinely waste time "
        "re-typing tech stacks, omitting constraints, or pasting entire codebases into chat windows.",
        styles["body"]
    ))
    story.append(Paragraph(
        "<b>CAT (IPDPO)</b> solves this by acting as a dedicated <b>prompt-engineering workbench</b> rather than an "
        "autonomous coding agent. It stores structured project context once, retrieves only what is relevant to the "
        "chosen development stage, compiles task-specific prompts via Jinja2, evaluates them against a transparent "
        "100-point rubric, refines them optionally with Gemini, and preserves immutable prompt versions.",
        styles["body"]
    ))

    # 2. Core Features & Things It Can Do
    story.append(Paragraph("2. Core Features &amp; What It Can Do", styles["h1"]))
    features = [
        ["<b>Feature</b>", "<b>Capabilities &amp; Practical Value</b>"],
        ["<b>Multi-Project Management</b>", "Create, select, archive, and delete isolated software projects. Switch active context instantaneously."],
        ["<b>10-Category Persistent Context</b>", "Store Overview, Objectives, Functional &amp; Non-Functional Requirements, Tech Stack, Architecture, DB Design, Progress, Constraints, and Design Decisions in SQLite."],
        ["<b>Task-Relevant Matrix &amp; Toggles</b>", "Automatically selects only the context categories relevant to the selected task (e.g., DB tasks omit unrelated progress) with interactive click-to-toggle overrides."],
        ["<b>Task-Aware Jinja2 Templates</b>", "8 dedicated templates that prioritize the user's immediate objective and adapt instructions automatically (including Frontend UI/UX vs. Backend engineering detection)."],
        ["<b>Hybrid Local RAG Subsystem</b>", "Index local source code (.py, .sql, .js, .ts) and docs (.md, .txt) into SQLite FTS5 (BM25 lexical search) + ChromaDB (dense vector search) for semantic snippet injection."],
        ["<b>Transparent Quality Rubric</b>", "Scores every prompt out of 100 across 5 weighted dimensions (Clarity, Context, Specificity, Constraints, Output Spec) with actionable improvement tips."],
        ["<b>Gemini 2.5 Flash Refinement</b>", "Optionally sends drafts to Google Gemini using structured JSON output to sharpen constraints and remove ambiguity, with graceful offline fallback."],
        ["<b>Immutable Versioning &amp; Diffs</b>", "Preserves v1, v2, v3... without overwriting history; displays color-coded line-by-line diffs and optimization logs."],
        ["<b>Multi-Format Export &amp; Analytics</b>", "One-click copy to clipboard; export to Markdown (.md), Plain Text (.txt), or JSON (.json); view Pandas-powered analytics."]
    ]
    story.append(make_table(features, [48 * mm, 122 * mm], header=True))

    story.append(PageBreak())

    # 3. 8 Supported Development Stages
    story.append(Paragraph("3. Eight Supported Software Development Stages", styles["h1"]))
    story.append(Paragraph(
        "Every development activity uses a dedicated role persona, tailored engineering instructions, and strict deliverable contracts:",
        styles["body"]
    ))
    stages = [
        ["<b>Stage</b>", "<b>Assigned Role</b>", "<b>Primary Output Focus</b>"],
        ["Requirements Analysis", "Lead Product Manager &amp; BA", "Functional/NFR tables, Gherkin acceptance scenarios, risks."],
        ["System Architecture", "Principal Software Architect", "Component boundaries, Mermaid diagrams, data flow, ADRs."],
        ["Database Design", "Principal Database Architect", "3NF normalization, Mermaid ER diagrams, SQL DDL, indexes."],
        ["Code Generation", "Staff Software / Frontend Engineer", "Typed, production-ready code, UI/CSS layout or backend logic."],
        ["Debugging", "Principal Systems Diagnostician", "Root-cause analysis, reproduction steps, minimal fix, regression tests."],
        ["Testing", "QA Automation Architect", "Test matrix, pytest fixtures, mocks, boundary &amp; failure cases."],
        ["Documentation", "Senior Technical Writer", "Quickstarts, API/CLI parameter references, usage examples."],
        ["Code Review", "Principal Security Auditor", "5-axis audit (correctness, security, performance, style, tests)."],
    ]
    story.append(make_table(stages, [40 * mm, 52 * mm, 78 * mm], header=True))

    # 4. Heuristic Evaluation Rubric
    story.append(Paragraph("4. Transparent Heuristic Quality Rubric", styles["h1"]))
    story.append(Paragraph(
        "Every generated, edited, or Gemini-refined prompt is scored deterministically out of 100 using the weighted formula: "
        "<b>Q = 0.25C + 0.25K + 0.20S + 0.15R + 0.15O</b>. "
        "<i>(Note: This is a transparent structural completeness indicator, not a guarantee of external LLM response perfection.)</i>",
        styles["body"]
    ))
    rubric = [
        ["<b>Dimension</b>", "<b>Weight</b>", "<b>What It Measures Locally</b>"],
        ["Clarity (C)", "25%", "Absence of TODO/TBD placeholders, structural Markdown headings, framing length."],
        ["Context Completeness (K)", "25%", "Ratio of populated vs. expected context categories for the selected task."],
        ["Task Specificity (S)", "20%", "Word depth, actionable engineering verbs (implement, debug, refactor), supplementary inputs."],
        ["Constraint Definition (R)", "15%", "Presence of explicit boundaries and prohibitions ('do not', 'avoid', 'strictly')."],
        ["Output Specification (O)", "15%", "Explicit deliverable format requirements (Markdown tables, diffs, Mermaid, schemas)."],
    ]
    story.append(make_table(rubric, [46 * mm, 20 * mm, 104 * mm], header=True))

    # 5. Architecture & Tech Stack
    story.append(Paragraph("5. System Architecture &amp; Technology Stack", styles["h1"]))
    story.append(Paragraph(
        "CAT (IPDPO) follows a strict <b>Layered Clean Architecture</b> keeping business logic decoupled from CLI/Web presentation and external APIs:",
        styles["body"]
    ))
    story.append(Paragraph("&bull; <b>Presentation Layer:</b> Minimalistic monochromatic Web Dashboard UI (FastAPI + HTML/CSS/JS) and CLI (Typer + Rich).", styles["bullet"]))
    story.append(Paragraph("&bull; <b>Core Services:</b> ProjectManager, ContextManager, TaskManager, PromptEngine (Jinja2), QualityEvaluator, VersionManager, ExportManager.", styles["bullet"]))
    story.append(Paragraph("&bull; <b>Hybrid RAG Layer:</b> DocumentChunker (code/markdown aware), FTS5Store (SQLite BM25), VectorStore (ChromaDB).", styles["bullet"]))
    story.append(Paragraph("&bull; <b>LLM Adapter:</b> GeminiClient wrapping the official <code>google-genai</code> SDK with Pydantic structured output &amp; offline fallback.", styles["bullet"]))
    story.append(Paragraph("&bull; <b>Persistence &amp; Analytics:</b> SQLite 3 (6 relational tables + WAL mode + FTS5) and Pandas statistical aggregations.", styles["bullet"]))

    # 6. How to Run & Demo
    story.append(Paragraph("6. Quickstart &amp; Live Demo Commands", styles["h1"]))
    story.append(Paragraph("<b>Launch the Web Dashboard UI (http://127.0.0.1:8000):</b>", styles["body"]))
    story.append(Paragraph("python -m ipdpo.main ui", styles["code"]))
    story.append(Paragraph("<b>Use the CLI directly:</b>", styles["body"]))
    story.append(Paragraph(
        "python -m ipdpo.main project create --name \"MyApp\"<br/>"
        "python -m ipdpo.main context set --category technology_stack --content \"Python 3.11, FastAPI\"<br/>"
        "python -m ipdpo.main rag index --path ./ipdpo<br/>"
        "python -m ipdpo.main prompt generate --type debugging --rag<br/>"
        "pytest -v   # Runs all 16 automated unit &amp; integration tests",
        styles["code"]
    ))

    doc.build(story, onFirstPage=add_page_number, onLaterPages=add_page_number)


if __name__ == "__main__":
    out = Path("a:/prompt_project/IPDPO_CAT_Project_Overview.pdf")
    build_pdf(out)
    print(f"PDF generated successfully: {out}")
