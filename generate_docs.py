"""Script to generate a comprehensive, professionally styled Word document for IPDPO."""
import os
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, fill_hex):
    """Set background color of a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    """Set inner margins (padding) of a cell in dxa (1 pt = 20 dxa)."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}>'
                      f'<w:top w:w="{top}" w:type="dxa"/>'
                      f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
                      f'<w:left w:w="{left}" w:type="dxa"/>'
                      f'<w:right w:w="{right}" w:type="dxa"/>'
                      f'</w:tcMar>')
    tcPr.append(tcMar)

def create_document():
    doc = Document()

    # Page Margins (1 inch all around)
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    # Palette
    COLOR_PRIMARY = RGBColor(14, 43, 92)     # Deep Navy
    COLOR_SECONDARY = RGBColor(30, 86, 160)  # Steel Blue
    COLOR_TEXT = RGBColor(40, 40, 40)        # Charcoal Text
    COLOR_MUTED = RGBColor(100, 100, 100)    # Gray
    HEX_LIGHT_BG = "F4F6F9"
    HEX_HEADER_BG = "0E2B5C"
    HEX_ROW_ALT = "F9FAFC"

    # Set normal style font
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = COLOR_TEXT

    # -------------------------------------------------------------
    # COVER / TITLE SECTION
    # -------------------------------------------------------------
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_before = Pt(36)
    title_p.paragraph_format.space_after = Pt(6)
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_title = title_p.add_run("INTERACTIVE PROJECT DEVELOPMENT\nPROMPT OPTIMIZER (IPDPO)")
    run_title.font.name = 'Calibri'
    run_title.font.size = Pt(26)
    run_title.font.bold = True
    run_title.font.color.rgb = COLOR_PRIMARY

    sub_p = doc.add_paragraph()
    sub_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub_p.paragraph_format.space_after = Pt(24)
    run_sub = sub_p.add_run("A Local-First, Context-Aware Prompt Engineering & RAG Workbench for Software Engineering")
    run_sub.font.name = 'Calibri'
    run_sub.font.size = Pt(13)
    run_sub.font.italic = True
    run_sub.font.color.rgb = COLOR_SECONDARY

    # Metadata card / table
    meta_table = doc.add_table(rows=4, cols=2)
    meta_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_data = [
        ("Project Type:", "College Major Project / Developer Productivity CLI"),
        ("Primary Technology:", "Python 3.11+, Typer, Rich, SQLite FTS5, ChromaDB, Gemini API"),
        ("Architecture Pattern:", "Layered Clean Architecture, Local-First, Hybrid Lexical/Semantic RAG"),
        ("Author / Maintainer:", "Aman (Aman-pixels/prompt_project)")
    ]
    for i, (k, v) in enumerate(meta_data):
        row = meta_table.rows[i]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(2.2)
        c1.width = Inches(4.3)
        set_cell_background(c0, "EAEFF5")
        set_cell_background(c1, "F8FAFC")
        set_cell_margins(c0, 80, 80, 120, 120)
        set_cell_margins(c1, 80, 80, 120, 120)
        p0 = c0.paragraphs[0]
        p0.add_run(k).bold = True
        p0.runs[0].font.color.rgb = COLOR_PRIMARY
        p1 = c1.paragraphs[0]
        p1.add_run(v)

    doc.add_page_break()

    # -------------------------------------------------------------
    # HELPER FUNCTIONS FOR SECTIONS
    # -------------------------------------------------------------
    def add_h1(text):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(18)
        h.paragraph_format.space_after = Pt(6)
        h.paragraph_format.keep_with_next = True
        r = h.add_run(text)
        r.font.name = 'Calibri'
        r.font.size = Pt(18)
        r.font.bold = True
        r.font.color.rgb = COLOR_PRIMARY
        return h

    def add_h2(text):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(12)
        h.paragraph_format.space_after = Pt(4)
        h.paragraph_format.keep_with_next = True
        r = h.add_run(text)
        r.font.name = 'Calibri'
        r.font.size = Pt(14)
        r.font.bold = True
        r.font.color.rgb = COLOR_SECONDARY
        return h

    def add_bullet(p_or_text, bold_prefix="", text=""):
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        if bold_prefix:
            r_bold = p.add_run(bold_prefix)
            r_bold.bold = True
            r_bold.font.color.rgb = COLOR_PRIMARY
        if text:
            p.add_run(" " + text)
        return p

    def add_callout(text, title="KEY HIGHLIGHT"):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.rows[0].cells[0]
        cell.width = Inches(6.5)
        set_cell_background(cell, "EDF4FA")
        set_cell_margins(cell, 120, 120, 180, 180)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        r_t = p.add_run(f"[{title}] ")
        r_t.bold = True
        r_t.font.color.rgb = COLOR_SECONDARY
        p.add_run(text)
        doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # -------------------------------------------------------------
    # 1. EXECUTIVE SUMMARY & TITLE
    # -------------------------------------------------------------
    add_h1("1. Executive Summary")
    p = doc.add_paragraph(
        "The Interactive Project Development Prompt Optimizer (IPDPO) is an intermediate-level Python "
        "command-line application that bridges the critical communication gap between software engineers and "
        "modern Large Language Models (LLMs). As AI coding assistants (such as ChatGPT, Claude, GitHub Copilot, "
        "and Gemini) become integral to daily software development, the effectiveness of their output remains "
        "fundamentally bounded by prompt engineering quality and contextual relevance."
    )
    p.paragraph_format.space_after = Pt(6)
    p2 = doc.add_paragraph(
        "Instead of acting as an unpredictable autonomous coding agent that directly edits code, IPDPO serves as a "
        "dedicated prompt-engineering workbench. It maintains persistent, structured project context across sessions, "
        "retrieves task-relevant facts deterministically or semantically via a hybrid RAG pipeline, constructs "
        "stage-specific prompts using Jinja2 templates, scores prompt completeness using an objective 100-point rubric, "
        "offers AI refinement via the Google Gemini API, and preserves an immutable audit trail of prompt versions."
    )
    p2.paragraph_format.space_after = Pt(6)

    add_callout(
        "Core Philosophy: 'Prompt Engineering Workbench, Not an Autonomous Agent'. IPDPO creates, validates, versions, "
        "and exports rich prompts for developers to use with confidence across external AI tools.",
        "CORE ARCHITECTURAL PRINCIPLE"
    )

    # -------------------------------------------------------------
    # 2. THE PROBLEM & THE NEED
    # -------------------------------------------------------------
    add_h1("2. Project Need & Problem Statement")
    doc.add_paragraph(
        "Modern developers frequently experience frustration when collaborating with LLMs during complex software development. "
        "The root causes stem from human cognitive fatigue and LLM interface constraints:"
    )
    add_bullet("Context Omission:", "Developers repeatedly forget to mention their exact runtime versions, architectural rules, forbidden dependencies, or existing schemas, leading LLMs to invent incompatible solutions.")
    add_bullet("Prompt Repetition & Fatigue:", "In every new chat session, developers must repeatedly re-type or copy-paste project backgrounds, database dialects, and formatting constraints.")
    add_bullet("Vague Instructions & Undefined Boundaries:", "Raw prompts like 'create login for my app' lack negative constraints, security boundaries, acceptance criteria, and deliverable format definitions.")
    add_bullet("Token Bloat & Signal-to-Noise Degradation:", "Dumping an entire codebase or large documentation folders into a chat window exceeds context windows and dilutes the attention of the model.")
    add_bullet("Lack of Version Control for Prompts:", "While source code is versioned with Git, high-performing prompts that generated critical components are usually lost in ephemeral chat histories.")

    doc.add_paragraph(
        "IPDPO solves these challenges by providing a centralized CLI workbench that permanently stores project context, "
        "selectively injects only what is required for the specific engineering phase, and evaluates prompt readiness before submission."
    )

    # -------------------------------------------------------------
    # 3. HOW IT IS MADE (TECHNICAL ARCHITECTURE & IMPLEMENTATION)
    # -------------------------------------------------------------
    add_h1("3. System Architecture & How It Is Made")
    doc.add_paragraph(
        "IPDPO is built with a Layered Clean Architecture in Python 3.11+, ensuring complete decoupling between presentation, "
        "application business logic, database persistence, and external AI adapters."
    )

    add_h2("3.1 Technology Stack")
    tech_table = doc.add_table(rows=1, cols=3)
    tech_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = tech_table.rows[0].cells
    hdr[0].width = Inches(1.8)
    hdr[1].width = Inches(1.8)
    hdr[2].width = Inches(2.9)
    for c, text in zip(hdr, ["Component", "Technology", "Role & Purpose"]):
        set_cell_background(c, HEX_HEADER_BG)
        set_cell_margins(c, 100, 100, 120, 120)
        p = c.paragraphs[0]
        r = p.add_run(text)
        r.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    tech_rows = [
        ("Language & Runtime", "Python 3.11+", "Core runtime environment with strict type annotations"),
        ("CLI Interface", "Typer & Rich", "Command parsing, interactive wizards, colored tables, panels, diffs"),
        ("Data Validation", "Pydantic v2", "Strict schema validation for all domain entities & API payloads"),
        ("Prompt Templating", "Jinja2", "Deterministic, role-based multi-stage prompt templates"),
        ("Local Persistence", "SQLite 3 (WAL)", "Embedded relational database with ACID transactions and foreign keys"),
        ("Full-Text Search", "SQLite FTS5", "Offline BM25 keyword matching for project files and documentation"),
        ("Semantic Vector Search", "ChromaDB", "Local persistent vector store for dense semantic code retrieval"),
        ("LLM Integration", "Google GenAI SDK", "Gemini 2.5 Flash structured refinement and ambiguity critique"),
        ("Analytics & Reporting", "Pandas", "Statistical aggregation of prompt versions, scores, and categories"),
        ("Testing Framework", "pytest & pytest-mock", "14 unit and integration tests covering core, CLI, and RAG")
    ]

    for idx, (comp, tech, role) in enumerate(tech_table.rows[0].cells and tech_rows):
        row = tech_table.add_row()
        c0, c1, c2 = row.cells[0], row.cells[1], row.cells[2]
        c0.width, c1.width, c2.width = Inches(1.8), Inches(1.8), Inches(2.9)
        bg = HEX_ROW_ALT if idx % 2 == 1 else "FFFFFF"
        for c, text in zip([c0, c1, c2], [comp, tech, role]):
            set_cell_background(c, bg)
            set_cell_margins(c, 70, 70, 100, 100)
            p = c.paragraphs[0]
            p.add_run(text)

    add_h2("3.2 Core Modules Breakdown")
    add_bullet("Project Management (core/project_manager.py):", "Handles full project lifecycle (create, select, list, archive, delete) and maintains active session pointer.")
    add_bullet("Persistent Context Manager (core/context_manager.py):", "Organizes context across 10 categories (Overview, Objectives, Functional Requirements, Non-Functional Requirements, Tech Stack, Architecture, DB Design, Progress, Constraints, Design Decisions). Implements the deterministic task-to-context relevance matrix.")
    add_bullet("Prompt Construction Engine (core/prompt_engine.py):", "Renders 8 task-specific Jinja2 templates (Requirements, Architecture, Database, Code, Debugging, Testing, Documentation, Code Review).")
    add_bullet("Quality Evaluator (core/quality_evaluator.py):", "Applies an objective heuristic rubric: Q = 0.25*Clarity + 0.25*Context + 0.20*Specificity + 0.15*Constraints + 0.15*Output.")
    add_bullet("Hybrid Local RAG Subsystem (rag/):", "Document chunker (smart markdown headers and code parser), SQLite FTS5 for BM25 text retrieval, and ChromaDB for dense vector embeddings.")
    add_bullet("Gemini Adapter (llm/gemini_client.py):", "Integrates Google GenAI SDK behind an adapter interface with structured Pydantic response parsing and graceful offline fallbacks.")
    add_bullet("Version & Export Manager (core/version_manager.py & export_manager.py):", "Preserves immutable version history (v1, v2...) with terminal text diffs, and exports to Markdown (.md), Plain Text (.txt), and JSON (.json).")

    # -------------------------------------------------------------
    # 4. PRIMARY USES & SOFTWARE LIFECYCLE STAGES
    # -------------------------------------------------------------
    add_h1("4. What Is the Use of IPDPO?")
    doc.add_paragraph(
        "IPDPO is designed to support every discrete phase of software engineering. It provides dedicated, "
        "expert-crafted templates and automated context injection for 8 development stages:"
    )

    use_table = doc.add_table(rows=1, cols=3)
    use_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    u_hdr = use_table.rows[0].cells
    u_hdr[0].width = Inches(1.8)
    u_hdr[1].width = Inches(2.0)
    u_hdr[2].width = Inches(2.7)
    for c, text in zip(u_hdr, ["Task Stage", "Expert System Persona", "Prompt Focus & Deliverables"]):
        set_cell_background(c, HEX_HEADER_BG)
        set_cell_margins(c, 100, 100, 120, 120)
        p = c.paragraphs[0]
        r = p.add_run(text)
        r.bold = True
        r.font.color.rgb = RGBColor(255, 255, 255)

    use_cases = [
        ("Requirements Analysis", "Lead Product Manager & BA", "Functional & non-functional requirements, Gherkin acceptance criteria, assumptions."),
        ("System Architecture", "Principal Software Architect", "Component boundaries, Mermaid sequence/flowcharts, data flow, ADR trade-offs."),
        ("Database Design", "Principal Database Architect", "Entity-Relationship (ER) diagrams, 3NF normalization, production SQL DDL, indexes."),
        ("Code Generation", "Staff Software Engineer", "Clean, typed, idiomatic code adhering to tech stack; guards against TODO comments."),
        ("Debugging & Triage", "Principal Systems Diagnostician", "Root-cause analysis, reproduction steps, race condition analysis, minimal regression fix."),
        ("Test Automation", "QA Automation Architect", "Test pyramid, fixtures, parameterized tests, boundary value analysis, mocking limits."),
        ("Documentation", "Senior Technical Writer", "High-clarity API references, developer quickstarts, usage runbooks, and error tables."),
        ("Code Review", "Staff Security Auditor", "5-dimension audit: correctness, security, performance, maintainability, and actionable diffs.")
    ]

    for idx, (stage, persona, focus) in enumerate(use_cases):
        row = use_table.add_row()
        c0, c1, c2 = row.cells[0], row.cells[1], row.cells[2]
        c0.width, c1.width, c2.width = Inches(1.8), Inches(2.0), Inches(2.7)
        bg = HEX_ROW_ALT if idx % 2 == 1 else "FFFFFF"
        for c, text in zip([c0, c1, c2], [stage, persona, focus]):
            set_cell_background(c, bg)
            set_cell_margins(c, 70, 70, 100, 100)
            p = c.paragraphs[0]
            p.add_run(text)

    # -------------------------------------------------------------
    # 5. HOW IT IS USEFUL (KEY BENEFITS)
    # -------------------------------------------------------------
    add_h1("5. How It Is Useful & Business Value")
    add_bullet("Eliminates Context Drifting & Hallucination:", "Because the prompt explicitly embeds verified database schemas, language versions, and constraints, the LLM cannot hallucinate unsupported libraries.")
    add_bullet("Massive Time Savings:", "Developers maintain project information once. Crafting a complex, multi-section architecture prompt takes 3 seconds via the CLI instead of 15 minutes of manual writing.")
    add_bullet("Substantially Higher Code Quality:", "By enforcing negative constraints ('do not use deprecated syntax', 'ensure ACID transactions', 'mock all network calls in tests'), the LLM's first-shot generation success rate is dramatically higher.")
    add_bullet("Zero Lock-In & Multi-LLM Usability:", "Generated prompts can be copied to clipboard with one click and pasted into any AI tool: ChatGPT, Claude 3.7, DeepSeek, GitHub Copilot Chat, Cursor, or local Ollama instances.")
    add_bullet("Full Offline Independence:", "Unlike web-based SaaS prompt generators, IPDPO functions 100% offline. Sensitive company or student project context never leaves the developer's laptop unless Gemini refinement is explicitly requested.")

    # -------------------------------------------------------------
    # 6. HOW TO USE (STEP-BY-STEP USER MANUAL)
    # -------------------------------------------------------------
    add_h1("6. How to Use IPDPO (Step-by-Step Guide)")
    doc.add_paragraph("IPDPO can be operated either through interactive terminal prompts or direct command-line arguments.")

    add_h2("Step 1: Installation & Setup")
    doc.add_paragraph("Clone the repository, create a virtual environment, and install dependencies:")
    code_p1 = doc.add_paragraph()
    set_cell_background(doc.add_table(rows=1, cols=1).rows[0].cells[0], "F4F6F9")
    # Add simple preformatted text
    p_code = doc.add_paragraph()
    p_code.paragraph_format.left_indent = Inches(0.4)
    r_c = p_code.add_run(
        "# Clone and set up\n"
        "cd prompt_project\n"
        "python -m venv .venv\n"
        ".venv\\Scripts\\Activate.ps1   # (On Windows PowerShell)\n"
        "pip install -r requirements.txt\n\n"
        "# (Optional) Set up Gemini API key in .env\n"
        "cp .env.example .env"
    )
    r_c.font.name = 'Consolas'
    r_c.font.size = Pt(9.5)

    add_h2("Step 2: Project & Context Initialization")
    p_code2 = doc.add_paragraph()
    p_code2.paragraph_format.left_indent = Inches(0.4)
    r_c2 = p_code2.add_run(
        "# Create and select your project\n"
        "python -m ipdpo.main project create --name \"ECommercePlatform\" --desc \"Microservices shop\"\n\n"
        "# Add structured context\n"
        "python -m ipdpo.main context set --category technology_stack --content \"Python 3.11, FastAPI, PostgreSQL, Redis\"\n"
        "python -m ipdpo.main context set --category constraints --content \"Strictly no proprietary cloud vendor auth; use self-hosted JWT.\"\n\n"
        "# Or import directly from a file\n"
        "python -m ipdpo.main context import --file ./specs/architecture.json"
    )
    r_c2.font.name = 'Consolas'
    r_c2.font.size = Pt(9.5)

    add_h2("Step 3: Indexing Files with RAG (Optional but Powerful)")
    p_code3 = doc.add_paragraph()
    p_code3.paragraph_format.left_indent = Inches(0.4)
    r_c3 = p_code3.add_run(
        "# Index actual source code or documentation files\n"
        "python -m ipdpo.main rag index --path ./ipdpo\n\n"
        "# Verify retrieval\n"
        "python -m ipdpo.main rag query \"How is quality score calculated?\""
    )
    r_c3.font.name = 'Consolas'
    r_c3.font.size = Pt(9.5)

    add_h2("Step 4: Generating, Scoring, and Refining a Prompt")
    p_code4 = doc.add_paragraph()
    p_code4.paragraph_format.left_indent = Inches(0.4)
    r_c4 = p_code4.add_run(
        "# Generate an optimized prompt with RAG semantic snippets\n"
        "python -m ipdpo.main prompt generate --type debugging --title \"Fix Connection Pool Leak\" "
        "--desc \"Investigate connection exhaustion during peak checkout load\" --rag --top-k 3"
    )
    r_c4.font.name = 'Consolas'
    r_c4.font.size = Pt(9.5)

    doc.add_paragraph(
        "Upon running this, IPDPO will:\n"
        "1. Retrieve relevant stored context and search RAG for matching code snippets.\n"
        "2. Render the prompt via the Jinja2 template.\n"
        "3. Evaluate prompt quality (Clarity, Completeness, Specificity, Constraints, Deliverables) and display a Rich score table.\n"
        "4. Display an interactive action menu: [A]pprove & Save, [R]efine with Gemini, [C]opy to Clipboard, [D]iscard."
    )

    add_h2("Step 5: Version History, Diffs & Exports")
    p_code5 = doc.add_paragraph()
    p_code5.paragraph_format.left_indent = Inches(0.4)
    r_c5 = p_code5.add_run(
        "# Inspect prompt history\n"
        "python -m ipdpo.main history list\n\n"
        "# View text diff between v1 and v2\n"
        "python -m ipdpo.main history diff <PROMPT_ID> --v1 1 --v2 2\n\n"
        "# Export prompt to Markdown or JSON\n"
        "python -m ipdpo.main prompt export <PROMPT_ID> --format md\n\n"
        "# View Pandas analytics summary\n"
        "python -m ipdpo.main analytics summary"
    )
    r_c5.font.name = 'Consolas'
    r_c5.font.size = Pt(9.5)

    # -------------------------------------------------------------
    # 7. PROS AND ADVANTAGES
    # -------------------------------------------------------------
    add_h1("7. Advantages and Strengths (Pros)")
    add_bullet("1. 100% Offline-Capable Local-First Design:", "Unlike web SaaS tools that require cloud subscriptions and network access, IPDPO stores everything locally in SQLite and runs offline.")
    add_bullet("2. Transparent, Explainable Heuristic Rubric:", "Prompt quality is scored using an open 5-dimension mathematical model rather than a mysterious black-box rating.")
    add_bullet("3. State-of-the-Art Hybrid RAG:", "Combines instant SQLite FTS5 (BM25 lexical search) with ChromaDB (dense semantic vector search), providing high retrieval accuracy over codebases.")
    add_bullet("4. Immutable Version Control:", "Prompts are never silently modified. Every revision is recorded as a distinct version (v1, v2) with execution metadata and audit notes.")
    add_bullet("5. Graceful LLM Degradation:", "Gemini is strictly an optional enhancement. If API keys are missing, quota is exceeded, or the network is down, local prompt generation and scoring continue seamlessly.")
    add_bullet("6. High Visual Usability in Terminal:", "Powered by Rich and Typer with auto-complete, styled tables, Markdown previews, diff viewers, and progress feedback.")
    add_bullet("7. Robust Engineering Standards:", "100% typed Python, Pydantic schemas, clean separation of concerns, and 14 comprehensive pytest tests.")

    # -------------------------------------------------------------
    # 8. LIMITATIONS AND CONSTRAINTS (CONS)
    # -------------------------------------------------------------
    add_h1("8. Limitations and Potential Drawbacks (Cons)")
    add_bullet("1. CLI-Only Interface:", "There is no graphical user interface (GUI) or web dashboard. Users unfamiliar with terminal environments may face an initial learning curve.")
    add_bullet("2. Heuristic Scoring Nature:", "A 100/100 prompt quality score indicates high structural completeness and constraint definition, but cannot guarantee that an external LLM will never hallucinate.")
    add_bullet("3. Single-User / Local-Only Model:", "Persistence is tied to a local SQLite database file (ipdpo.db). Multi-developer team synchronization currently requires sharing project export files or versioning the database.")
    add_bullet("4. Context Maintenance Overhead:", "The quality of generated prompts directly depends on the quality of context entered by the developer. If the developer enters stale context, prompts will reflect that.")

    # -------------------------------------------------------------
    # 9. FUTURE ENHANCEMENTS ROADMAP
    # -------------------------------------------------------------
    add_h1("9. Future Enhancements & Scope for Extension")
    add_bullet("Git Hook Integration:", "Automatically ingest Git commit messages and branch diffs into the 'development_progress' context category.")
    add_bullet("IDE Extensions:", "Build lightweight VS Code and JetBrains plugins that interact with the IPDPO local SQLite database.")
    add_bullet("Multi-LLM Benchmarking:", "Extend the prompt optimizer to submit the generated prompt concurrently to multiple local and remote LLMs (Ollama, Claude, Gemini) and compare code outputs.")
    add_bullet("Automated Context Extraction:", "Use tree-sitter AST parsers to automatically extract entity schemas and API contracts directly from project code without manual entry.")

    # -------------------------------------------------------------
    # 10. CONCLUSION
    # -------------------------------------------------------------
    add_h1("10. Conclusion")
    doc.add_paragraph(
        "The Interactive Project Development Prompt Optimizer (IPDPO) addresses one of the most prominent "
        "practical challenges in modern software engineering: writing precise, context-rich prompts that extract "
        "maximum utility from AI coding assistants. By treating prompt engineering as a structured, versioned, "
        "and measurable engineering discipline—rather than an ad-hoc trial-and-error process—IPDPO significantly "
        "elevates developer productivity, ensures architectural consistency, and serves as an outstanding, "
        "production-grade major project."
    )

    output_path = os.path.abspath("a:/prompt_project/IPDPO_Project_Documentation.docx")
    doc.save(output_path)
    print(f"Document saved successfully at: {output_path}")

if __name__ == "__main__":
    create_document()
