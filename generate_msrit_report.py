"""Generate the MSRIT PBL Project Report Word document preserving all user text, adding names/USNs and screenshots."""
from pathlib import Path
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls
from docx.shared import Inches, Pt, RGBColor

IMG_FIG4 = Path(r"C:/Users/amank/.gemini/antigravity/brain/92c71d3c-4f5e-48bf-93b1-51b68ece7c76/.user_uploaded/media_1797398504561_e060fa63.png")
IMG_FIG5 = Path(r"C:/Users/amank/.gemini/antigravity/brain/92c71d3c-4f5e-48bf-93b1-51b68ece7c76/.user_uploaded/media_1797398515757_0b1c7d42.png")
IMG_FIG6 = Path(r"C:/Users/amank/.gemini/antigravity/brain/92c71d3c-4f5e-48bf-93b1-51b68ece7c76/.user_uploaded/media_1797398539804_9725965e.png")


def style_table(table, header_bg="1F2937"):
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for r_idx, row in enumerate(table.rows):
        for cell in row.cells:
            tcPr = cell._tc.get_or_add_tcPr()
            if r_idx == 0:
                tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{header_bg}"/>'))
                for p in cell.paragraphs:
                    for run in p.runs:
                        run.bold = True
                        run.font.color.rgb = RGBColor(255, 255, 255)
            elif r_idx % 2 == 1:
                tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="F9FAFB"/>'))


def add_table(doc, rows):
    tbl = doc.add_table(rows=len(rows), cols=len(rows[0]))
    for r_i, row in enumerate(rows):
        for c_i, val in enumerate(row):
            p = tbl.rows[r_i].cells[c_i].paragraphs[0]
            p.text = val
            for run in p.runs:
                run.font.size = Pt(10)
    style_table(tbl)
    doc.add_paragraph()
    return tbl


def add_centered(doc, text, size=12, bold=False, italic=False, space_after=4):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(space_after)
    r = p.add_run(text)
    r.font.size = Pt(size)
    r.bold = bold
    r.italic = italic
    return p


def add_heading_p(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(13 if level == 1 else 11)
    return p


def add_body(doc, text):
    p = doc.add_paragraph(text)
    p.paragraph_format.space_after = Pt(5)
    return p


def add_screenshot(doc, img_path: Path, caption: str):
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    if img_path.exists():
        p_img.add_run().add_picture(str(img_path), width=Inches(6.2))
    else:
        p_img.add_run(f"[Screenshot missing: {img_path.name}]")
    add_centered(doc, caption, size=9.5, italic=True, space_after=8)


def build_report(output_path: Path):
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.9)
        sec.bottom_margin = Inches(0.9)
        sec.left_margin = Inches(0.9)
        sec.right_margin = Inches(0.9)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)

    # ---------------- COVER PAGE ----------------
    add_centered(doc, "RAMAIAH INSTITUTE OF TECHNOLOGY", size=14, bold=True, space_after=2)
    add_centered(doc, "DEPARTMENT OF COMPUTER SCIENCE AND ENGINEERING", size=12, bold=True, space_after=16)
    add_centered(doc, "A PROJECT REPORT ON", size=11, bold=True, space_after=6)
    add_centered(doc, "IPDPO", size=20, bold=True, space_after=2)
    add_centered(doc, "Interactive Project Development Prompt Optimizer", size=14, bold=True, space_after=14)
    add_centered(doc, "For the Course – Prompt Engineering (24CSAEC510)", size=11, space_after=2)
    add_centered(doc, "20 Marks Component – Project Based Learning (PBL)", size=11, bold=True, space_after=16)

    add_centered(doc, "Submitted by", size=11, bold=True, space_after=6)
    add_table(doc, [
        ["Sl. No.", "Name", "USN"],
        ["1.", "Aman Kundal", "1MS24CS016"],
        ["2.", "Chetan Kumar", "1MS24CS053"],
    ])

    add_centered(doc, "Under the guidance of", size=11, space_after=2)
    add_centered(doc, "Prof. Brunda G", size=12, bold=True, space_after=2)
    add_centered(doc, "Assistant Professor, Department of CSE", size=11, space_after=20)
    add_centered(doc, "M S RAMAIAH INSTITUTE OF TECHNOLOGY", size=12, bold=True, space_after=2)
    add_centered(doc, "(Autonomous Institute, Affiliated to Visvesvaraya Technological University)", size=10, space_after=2)
    add_centered(doc, "MSR Nagar, MSRIT Post, Bengaluru – 560054", size=10, space_after=6)
    add_centered(doc, "Academic Year 2026–2027", size=11, bold=True, space_after=6)
    doc.add_page_break()

    # ---------------- TABLE OF CONTENTS ----------------
    add_centered(doc, "TABLE OF CONTENTS", size=13, bold=True, space_after=8)
    add_table(doc, [
        ["Sl. No.", "Contents", "Page No."],
        ["1.", "Abstract", "3"],
        ["2.", "Introduction", "4"],
        ["3.", "Related Work", "7"],
        ["4.", "Proposed Methodology", "9"],
        ["5.", "Experimental Setup", "17"],
        ["6.", "Results and Discussion", "21"],
        ["7.", "Conclusion and Future Work", "26"],
        ["8.", "References", "27"],
        ["9.", "Appendix A – Prompt Template and Response Design", "28"],
        ["10.", "Appendix B – Implementation Checklist", "29"],
        ["11.", "Appendix C – Team Contribution", "29"],
    ])
    doc.add_page_break()

    # ---------------- ABSTRACT ----------------
    add_centered(doc, "IPDPO: A Local-First, Context-Aware Prompt Engineering Workbench for Software Development", size=14, bold=True, space_after=10)
    add_heading_p(doc, "Abstract")
    add_body(doc, "Developers now use large language models such as ChatGPT, Claude, Gemini and GitHub Copilot throughout software development, but the usefulness of the output depends on the prompt they write. In practice the same project details are typed again in every new chat, important rules are forgotten, and prompts that worked well are lost in chat history. The Interactive Project Development Prompt Optimizer (IPDPO, working name CAT) is a prompt-engineering workbench that prepares, checks, versions and exports prompts. It is not an autonomous coding agent; the developer decides where each prompt is used.")
    add_body(doc, "The system is a local-first Python 3.11+ application with a Typer and Rich command-line interface and a FastAPI web dashboard. Project knowledge is stored once in SQLite under ten context categories. For a chosen development stage, a task-to-context relevance matrix selects only the categories that matter, and one of eight role-based Jinja2 templates compiles them into a structured prompt. A hybrid retrieval-augmented generation (RAG) subsystem indexes local source code and documents in SQLite FTS5 for BM25 keyword search and in ChromaDB for dense vector search.")
    add_body(doc, "Every prompt is scored out of 100 by a transparent rubric over clarity, context completeness, task specificity, constraint definition and output specification. The score is computed locally and deterministically, without a language model. Gemini 2.5 Flash can optionally refine a draft through structured JSON output; if the key, quota or network is unavailable, the tool continues with the local draft. Approved prompts are kept as immutable versions with line-by-line diffs and can be exported as Markdown, plain text or JSON.")
    add_body(doc, "All 16 automated pytest unit and integration tests pass, and the suite runs fully offline. An analysis of the rubric shows that a one-line request with no project context, constraints or output format cannot score above 45 out of 100, however clearly it is worded. The score measures structural completeness and does not guarantee a correct answer from an external model. Retrieval accuracy and the effect on model responses have not yet been measured and are left as future work.")
    add_body(doc, "Index Terms— Prompt engineering, large language models, software engineering, prompt templates, retrieval-augmented generation, hybrid retrieval, prompt quality scoring, prompt versioning.")

    # ---------------- I. INTRODUCTION ----------------
    add_heading_p(doc, "I. INTRODUCTION")
    add_body(doc, "AI coding assistants have become part of everyday software development. They are asked to write requirements, propose architectures, design databases, generate code, explain failures and draft tests. These models know a great deal about programming in general but nothing about a particular project unless the prompt says so. The runtime version, the agreed architecture, the forbidden dependencies and the existing schema must all be supplied by the developer, and any detail left out is filled in by the model with a guess.")
    add_body(doc, 'A request such as "create login for my app" shows the difficulty. It does not say which framework is used, how sessions are handled, which security rules apply or what form the answer should take. The model will still produce an answer, but the answer is likely to fit some other project. Writing the full prompt by hand each time is slow, and people who are tired or in a hurry leave things out.')
    add_body(doc, 'IPDPO treats the prompt as an engineering artefact that is built from stored facts, checked against a rubric, versioned and reused. Its guiding principle is "Prompt Engineering Workbench, Not an Autonomous Agent": the tool never edits the project code, and the developer reviews every prompt before it is used in an external AI tool.')

    add_heading_p(doc, "A. Problem Statement", level=2)
    add_body(doc, "Developers lack a structured way to supply project context to AI assistants. Five recurring problems were identified:")
    for b in [
        "Forgotten context: runtime versions, architectural rules, forbidden dependencies and existing schemas are omitted, so the model proposes incompatible solutions.",
        "Repetition: the project background, database dialect and formatting rules are typed or pasted again in every new chat session.",
        "Weak prompts: short requests contain no prohibitions, security boundaries, acceptance criteria or deliverable format.",
        "Context overload: pasting an entire codebase or documentation folder exceeds the context window or dilutes the attention of the model.",
        "Lost prompts: source code is versioned with Git, while the prompts that produced important components disappear in chat history.",
    ]:
        doc.add_paragraph(b, style="List Bullet")
    add_body(doc, "The project therefore aims to build a workbench that stores project context permanently, injects only what a given engineering stage needs, evaluates the readiness of a prompt before it is submitted, and keeps a history of every version.")

    add_heading_p(doc, "B. Objectives", level=2)
    for b in [
        "Store structured project context once, under ten categories, and reuse it across sessions and projects.",
        "Select only the context relevant to the chosen development stage, with manual overrides.",
        "Generate stage-specific prompts for eight software development activities using role-based templates.",
        "Index local code and documents and add only the most relevant snippets through hybrid keyword and semantic retrieval.",
        "Score every prompt out of 100 with an open, deterministic rubric and give actionable improvement tips.",
        "Offer optional refinement with Gemini while keeping all core functions usable offline.",
        "Preserve every prompt version without overwriting, and support diffs, export and analytics.",
        "Provide both a command-line interface and a minimal web dashboard over the same core services.",
    ]:
        doc.add_paragraph(b, style="List Bullet")

    add_heading_p(doc, "C. Scope", level=2)
    add_body(doc, "IPDPO supports eight development stages: requirements analysis, system architecture, database design, code generation, debugging, testing, documentation and code review. It creates, evaluates, refines, versions and exports prompts for use in any external AI tool, including ChatGPT, Claude, Gemini, GitHub Copilot Chat, Cursor and local Ollama models. It does not write to the project source code, run generated code, submit prompts automatically to external assistants, or verify the responses they return. It is a single-user tool whose data is stored on the developer's own computer.")

    add_heading_p(doc, "D. Contributions", level=2)
    for b in [
        "A persistent ten-category project context store with a deterministic task-to-context relevance matrix.",
        "Eight role-based Jinja2 templates, each with its own persona, engineering instructions and deliverable contract.",
        "A local hybrid RAG subsystem that combines BM25 keyword search in SQLite FTS5 with dense vector search in ChromaDB.",
        "A transparent 100-point rubric that scores prompts without calling a language model.",
        "An optional Gemini refinement step with structured output and a graceful offline fallback.",
        "Immutable prompt versioning with diffs, three export formats and Pandas-based analytics.",
    ]:
        doc.add_paragraph(b, style="List Bullet")
    add_body(doc, "The remainder of this report is organized as follows. Section II reviews prompt engineering, retrieval and related tools. Section III describes the architecture, retrieval pipeline, prompt design, rubric and versioning. Section IV explains the inputs, environment, test cases and verification method. Section V presents the application, the recorded results, an analysis of the rubric and the known limitations. Section VI concludes and outlines future work.")

    # ---------------- II. RELATED WORK ----------------
    add_heading_p(doc, "II. RELATED WORK")
    add_heading_p(doc, "A. Prompt Engineering for Software Development", level=2)
    add_body(doc, "Prompt engineering is the practice of writing instructions so that a language model produces the required result. Brown et al. [1] showed that large models can perform new tasks from instructions and examples placed in the prompt, which made the prompt itself part of system design. White et al. [2] described a catalogue of reusable prompt patterns, comparable to software design patterns, including patterns that assign a persona to the model and patterns that fix the form of the output. IPDPO applies both ideas: each of its templates assigns an expert role and ends with an explicit output specification.")
    add_body(doc, "Other work automates the search for better prompts. Zhou et al. [3] used a language model to propose and select instructions, and DSPy [4] compiles declarative pipelines and tunes their prompts against a metric. These methods need an evaluation set and repeated model calls. IPDPO addresses a different situation, in which a developer needs one good prompt for the current task, with project facts included and no dataset available.")
    add_heading_p(doc, "B. Retrieval-Augmented Generation", level=2)
    add_body(doc, "Retrieval-augmented generation retrieves relevant passages from an external collection and places them in the model's context instead of relying only on knowledge held in its parameters. Lewis et al. [5] introduced this approach for knowledge-intensive language tasks. In software development the external collection is the project itself: its source files, schemas and documents. IPDPO uses retrieval to build the prompt, and the generation step takes place later in whichever AI tool the developer chooses.")
    add_heading_p(doc, "C. Lexical, Dense and Hybrid Retrieval", level=2)
    add_body(doc, "BM25 [6] ranks text by shared terms, with corrections for term frequency and document length. It is precise for identifiers such as function names, table names and error codes, but it misses text that expresses the same idea in other words. Dense retrieval, for example with sentence embeddings [7], compares meaning and can match a description to code that uses different vocabulary, although it may blur exact names. Source code search needs both abilities. IPDPO therefore keeps a lexical index in SQLite FTS5 and a vector index in ChromaDB, and uses the two together.")
    add_heading_p(doc, "D. Context Length and Selection", level=2)
    add_body(doc, "A larger context window does not remove the need to choose what goes into a prompt. Liu et al. [8] found that models use information at the beginning or end of a long input better than information in the middle, so adding unrelated material can hide the facts that matter. This finding supports two design choices in IPDPO: the relevance matrix, which leaves out context categories that a task does not need, and top-k retrieval, which adds a few snippets instead of whole files.")
    add_heading_p(doc, "E. Comparison of Related Approaches", level=2)
    add_table(doc, [
        ["Approach", "Strength", "Limitation", "Relevance to IPDPO"],
        ["Manual prompting in a chat window", "Immediate; no setup", "Context retyped; rules forgotten; no history", "Context stored once and injected automatically"],
        ["Pasting the whole codebase", "Nothing is left out", "Exceeds context limits; dilutes attention", "Relevance matrix and top-k snippets"],
        ["Web-based prompt generators", "Easy to start", "Need a network connection; project details leave the computer", "Local SQLite storage; core functions work offline"],
        ["Automatic prompt optimizers [3], [4]", "Tune prompts against a metric", "Need evaluation data and many model calls", "Deterministic rubric needs neither"],
        ["Autonomous coding agents", "Act directly on the code", "Changes can be unpredictable and need review", "Developer reviews and approves every prompt"],
    ])
    add_heading_p(doc, "F. Research and Engineering Gap", level=2)
    add_body(doc, "The gap addressed is not the generation of text but the preparation of a good request. A useful tool must remember project facts between sessions, choose the facts that suit the current task, state constraints and deliverables explicitly, show why a prompt is strong or weak, and keep earlier versions. It should do this without sending project data to a third party by default. IPDPO combines a structured context store, stage-specific templates, local hybrid retrieval, an open scoring rubric and immutable versioning in a single local tool.")

    # ---------------- III. PROPOSED METHODOLOGY ----------------
    add_heading_p(doc, "III. PROPOSED METHODOLOGY")
    add_heading_p(doc, "A. System Architecture", level=2)
    add_body(doc, "IPDPO follows a layered clean architecture in which business logic is kept separate from the user interfaces, the database and the external AI service. The presentation layer contains the web dashboard and the command-line interface, and both call the same core services. The core services manage projects, context, tasks, prompt generation, quality evaluation, versions and exports. The hybrid RAG layer chunks and indexes local files and returns relevant snippets. The LLM adapter isolates the Gemini SDK behind one client, so the rest of the system does not depend on it. The persistence layer stores all records in a local SQLite database, and Pandas computes the analytics summary from them.")
    add_body(doc, "Because of this separation, either interface can be changed without touching the scoring or template logic, and the language model can be removed without affecting local prompt generation. Fig. 1 shows the components and the main flow of data between them.")
    add_table(doc, [
        ["Core module", "Responsibility"],
        ["ProjectManager", "Creates, selects, lists, archives and deletes projects and tracks the active project"],
        ["ContextManager", "Stores the ten context categories and applies the task-to-context relevance matrix"],
        ["TaskManager", "Handles the task type, title and description supplied by the developer"],
        ["PromptEngine", "Renders the eight stage-specific Jinja2 templates"],
        ["QualityEvaluator", "Scores a prompt on five weighted dimensions and returns improvement tips"],
        ["VersionManager", "Saves immutable versions and produces text diffs between them"],
        ["ExportManager", "Writes prompts as Markdown, plain text or JSON"],
    ])
    add_centered(doc, "Fig. 1. Component architecture of IPDPO.", size=9.5, italic=True, space_after=8)

    add_heading_p(doc, "B. User Interaction and Prompt Generation", level=2)
    add_body(doc, "A developer creates a project, stores its context and, if required, indexes local files. To generate a prompt, the developer selects one of the eight task types and enters a title and description. IPDPO loads the context categories that the relevance matrix marks as relevant; in the dashboard, each category can be switched on or off before generation. If retrieval is enabled, matching snippets are added. The draft is then rendered, scored and displayed with its improvement tips.")
    add_body(doc, "The developer next chooses an action: approve and save the prompt, refine it with Gemini, copy it to the clipboard, or discard it. The main commands are listed below; the dashboard offers the same services through the browser.")
    add_table(doc, [
        ["Purpose", "Command (prefix: python -m ipdpo.main)"],
        ["Start the web dashboard", "ui"],
        ["Create a project", 'project create --name "ECommercePlatform"'],
        ["Store context", 'context set --category constraints --content "..."'],
        ["Import context from a file", "context import --file ./specs/architecture.json"],
        ["Index local files", "rag index --path ./ipdpo"],
        ["Test retrieval", 'rag query "How is quality score calculated?"'],
        ["Generate a prompt", "prompt generate --type debugging --rag --top-k 3"],
        ["List saved prompts", "history list"],
        ["Compare two versions", "history diff <PROMPT_ID> --v1 1 --v2 2"],
        ["Export a prompt", "prompt export <PROMPT_ID> --format md"],
        ["View analytics", "analytics summary"],
    ])

    add_heading_p(doc, "C. Hybrid Retrieval-Augmented Generation Pipeline", level=2)
    add_body(doc, "Retrieval lets a prompt quote the project's real code and documents instead of the developer's recollection of them. The pipeline has an indexing stage and a retrieval stage, shown in Fig. 2.")
    for b in [
        "Sources: the developer indexes a chosen path. Source code (.py, .sql, .js, .ts) and documents (.md, .txt) are supported.",
        "Chunking: DocumentChunker splits files with awareness of their structure, using headings for Markdown and code structure for source files.",
        "Lexical index: FTS5Store keeps the chunks in an SQLite FTS5 virtual table and ranks them with BM25.",
        "Dense index: VectorStore keeps embeddings of the chunks in a persistent local ChromaDB store.",
        "Retrieval: the task text is searched in both indexes, so exact identifiers and related meaning can both be found.",
        "Injection: the top-k snippets are passed to the prompt template. The number is set with --top-k, and retrieval is used only when --rag is given.",
    ]:
        doc.add_paragraph(b, style="List Bullet")
    add_centered(doc, "Fig. 2. Hybrid RAG pipeline from local files to the snippet section of the prompt.", size=9.5, italic=True, space_after=8)

    add_heading_p(doc, "D. Prompt Design and Template Engine", level=2)
    add_body(doc, "Prompts are rendered from Jinja2 templates and not written freely by a model, so the same inputs always give the same draft. Each of the eight stages has its own template with a role persona, engineering instructions and a strict deliverable contract (Table II). A prompt is assembled in a fixed order: the role, the immediate objective, the relevant project context, any retrieved snippets, the constraints and the required output format.")
    add_body(doc, 'The templates place the user\'s immediate objective ahead of background information. They also adapt to the task. For example, the code-generation template distinguishes frontend UI/UX work from backend engineering and changes its instructions accordingly, and it guards against placeholder TODO comments in the generated code. Constraints are written as explicit prohibitions, such as "do not use deprecated syntax" or "mock all network calls in tests", because a model cannot respect a rule it has not been given.')

    add_heading_p(doc, "E. Quality Evaluation Without the Language Model", level=2)
    add_body(doc, "QualityEvaluator scores each generated, edited or refined prompt on five dimensions (Table III). The total is a weighted sum:")
    add_centered(doc, "Q = 0.25C + 0.25K + 0.20S + 0.15R + 0.15O", size=11, bold=True, space_after=6)
    add_body(doc, "where Q is the final score out of 100, C is clarity, K is context completeness, S is task specificity, R is constraint definition and O is output specification, each scored from 0 to 100. The weights add up to 1.00. Clarity and context carry the most weight, since an unclear request or a missing technology stack affects every part of the answer.")
    add_body(doc, "The checks are heuristics that run locally, such as looking for TODO or TBD placeholders, comparing the populated context categories with those expected for the task, and searching for prohibition words. The result is repeatable, costs nothing and can be explained to the user. It is a measure of structural completeness, not a prediction of how well a model will answer.")

    add_heading_p(doc, "F. Gemini Refinement and Offline Fallback", level=2)
    add_body(doc, "If the developer selects refinement, GeminiClient sends the draft to Gemini 2.5 Flash through the official google-genai SDK and asks it to sharpen the constraints and remove ambiguity. The reply is requested as structured JSON and validated with Pydantic, so a malformed response is not accepted as a prompt. The refined text is scored with the same rubric, which allows the two versions to be compared.")
    add_body(doc, "Refinement is strictly optional. If the API key is missing, the quota is exhausted or the network is down, the client falls back gracefully, and local generation, scoring, versioning and export continue to work.")

    add_heading_p(doc, "G. Versioning, Diffs, Export and Analytics", level=2)
    add_body(doc, "Saved prompts are never overwritten. Each revision becomes a new version (v1, v2, v3 and so on) with execution metadata and an optimization log, so the developer can trace how a prompt changed and return to an earlier one. Two versions can be compared with a colour-coded, line-by-line diff. A prompt can be copied to the clipboard or exported as Markdown (.md), plain text (.txt) or JSON (.json). The analytics view uses Pandas to summarize prompt versions, scores and categories.")

    add_heading_p(doc, "H. Technology Stack", level=2)
    add_table(doc, [
        ["Layer", "Technology / Component", "Role"],
        ["Language", "Python 3.11+ with type annotations", "Core runtime"],
        ["Web interface", "FastAPI, HTML, CSS, JavaScript", "Minimal monochromatic dashboard"],
        ["Command line", "Typer, Rich", "Commands, wizards, coloured tables, panels and diffs"],
        ["Validation", "Pydantic v2", "Schemas for domain entities and API payloads"],
        ["Templating", "Jinja2", "Deterministic, role-based prompt templates"],
        ["Persistence", "SQLite 3 in WAL mode", "Relational storage with ACID transactions and foreign keys"],
        ["Lexical search", "SQLite FTS5", "Offline BM25 keyword matching"],
        ["Semantic search", "ChromaDB", "Local persistent vector store"],
        ["Refinement", "Google GenAI SDK, Gemini 2.5 Flash", "Optional structured refinement"],
        ["Analytics", "Pandas", "Aggregation of versions, scores and categories"],
        ["Testing", "pytest, pytest-mock", "Unit and integration tests"],
    ])
    add_heading_p(doc, "I. Request Sequence for Prompt Generation", level=2)
    add_centered(doc, "Fig. 3. Sequence of a prompt generate request, from task input to the chosen action.", size=9.5, italic=True, space_after=8)

    add_heading_p(doc, "J. Model and Configuration Strategy", level=2)
    add_body(doc, "IPDPO uses one cloud model, gemini-2.5-flash, and only for refinement. It is accessed through a single adapter, so the model can be changed without altering the templates, the rubric or the interfaces. The Gemini API key is read from a .env file created from the supplied .env.example template, and it is needed only if refinement is wanted.")
    add_body(doc, "All project data is held in one local SQLite file, ipdpo.db, containing six relational tables and an FTS5 virtual table. Write-ahead logging (WAL) allows reading to continue while a write is in progress, and foreign keys keep prompts, versions and context linked to the correct project. The dashboard is served at http://127.0.0.1:8000, which is reachable only from the same computer.")

    add_heading_p(doc, "K. Safety and Design Guardrails", level=2)
    for b in [
        "Act as a workbench only: never modify the project source code.",
        "Keep the developer in control: every prompt is shown and scored before it is saved, copied or refined.",
        "Keep project context on the local computer unless the developer explicitly requests Gemini refinement.",
        "Never overwrite a saved prompt; record each revision as a new version.",
        "Show how the score is calculated, and do not present it as a guarantee of the model's answer.",
        "Validate structured model output before using it, and fall back to the local draft on failure.",
        "Read the API key from the environment file and never from the source code.",
    ]:
        doc.add_paragraph(b, style="List Bullet")

    # ---------------- IV. EXPERIMENTAL SETUP ----------------
    add_heading_p(doc, "IV. EXPERIMENTAL SETUP")
    add_heading_p(doc, "A. Project Inputs", level=2)
    add_body(doc, "IPDPO does not use a fixed dataset. Its inputs are the context entered for a project, the task selected by the developer and, optionally, the local files that have been indexed. Table I lists the context categories, Table II the supported stages and Table III the rubric applied to every prompt.")
    add_body(doc, "Table I. Context categories stored for each project.")
    add_table(doc, [
        ["No.", "Category", "Information stored"],
        ["1", "Overview", "What the project is and who it serves"],
        ["2", "Objectives", "Goals the project must achieve"],
        ["3", "Functional requirements", "Features and behaviour expected of the system"],
        ["4", "Non-functional requirements", "Performance, security, reliability and similar qualities"],
        ["5", "Technology stack", 'Languages, frameworks and services, e.g. "Python 3.11, FastAPI, PostgreSQL, Redis"'],
        ["6", "Architecture", "Components, boundaries and data flow"],
        ["7", "Database design", "Entities, relationships and schema decisions"],
        ["8", "Development progress", "Work completed and work in hand"],
        ["9", "Constraints", 'Rules and prohibitions, e.g. "use self-hosted JWT"'],
        ["10", "Design decisions", "Choices already made and the reasons for them"],
    ])
    add_body(doc, "Table II. Supported development stages and template roles.")
    add_table(doc, [
        ["Stage", "Assigned role", "Primary output focus"],
        ["Requirements analysis", "Lead Product Manager and BA", "Functional and non-functional requirement tables, Gherkin acceptance scenarios, risks"],
        ["System architecture", "Principal Software Architect", "Component boundaries, Mermaid diagrams, data flow, architecture decision records"],
        ["Database design", "Principal Database Architect", "Third normal form, Mermaid ER diagrams, SQL DDL, indexes"],
        ["Code generation", "Staff Software / Frontend Engineer", "Typed, production-ready code; UI layout or backend logic"],
        ["Debugging", "Principal Systems Diagnostician", "Root-cause analysis, reproduction steps, minimal fix, regression tests"],
        ["Testing", "QA Automation Architect", "Test matrix, pytest fixtures, mocks, boundary and failure cases"],
        ["Documentation", "Senior Technical Writer", "Quickstarts, API and CLI parameter references, usage examples"],
        ["Code review", "Principal Security Auditor", "Audit of correctness, security, performance, style and tests"],
    ])
    add_body(doc, "Table III. Prompt quality rubric.")
    add_table(doc, [
        ["Dimension", "Weight", "What is checked locally"],
        ["Clarity (C)", "25%", "No TODO/TBD placeholders, structural Markdown headings, framing length"],
        ["Context completeness (K)", "25%", "Populated context categories compared with those expected for the task"],
        ["Task specificity (S)", "20%", "Depth of wording, action verbs such as implement, debug and refactor, supplementary inputs"],
        ["Constraint definition (R)", "15%", 'Explicit boundaries and prohibitions: "do not", "avoid", "strictly"'],
        ["Output specification (O)", "15%", "Stated deliverable format: Markdown tables, diffs, Mermaid diagrams, schemas"],
    ])

    add_heading_p(doc, "B. Software and Execution Environment", level=2)
    add_body(doc, "The application runs on Python 3.11+ in a virtual environment, with dependencies installed from requirements.txt. The documented setup uses Windows PowerShell. SQLite and ChromaDB run locally, so no database server is needed, and a network connection is used only for Gemini refinement. Table IV gives the configuration.")
    add_body(doc, "Table IV. System configuration.")
    add_table(doc, [
        ["Parameter", "Value", "Component"],
        ["Command entry point", "python -m ipdpo.main", "CLI (Typer)"],
        ["Dashboard address", "http://127.0.0.1:8000", "FastAPI"],
        ["Database", "ipdpo.db; WAL mode; 6 relational tables and 1 FTS5 virtual table", "SQLite 3"],
        ["Indexed file types", ".py, .sql, .js, .ts, .md, .txt", "DocumentChunker"],
        ["Lexical ranking", "BM25", "FTS5Store"],
        ["Vector store", "Local and persistent", "ChromaDB"],
        ["Retrieval depth", "Set by --top-k (3 in the sample task)", "Hybrid RAG"],
        ["Prompt templates", "8, one for each development stage", "Jinja2"],
        ["Rubric weights", "C 0.25, K 0.25, S 0.20, R 0.15, O 0.15", "QualityEvaluator"],
        ["Refinement model", "gemini-2.5-flash (optional)", "google-genai SDK"],
        ["API key", ".env file; optional", "GeminiClient"],
        ["Export formats", ".md, .txt, .json", "ExportManager"],
        ["Automated tests", "16 unit and integration tests", "pytest, pytest-mock"],
    ])

    add_heading_p(doc, "C. Evaluation Objectives", level=2)
    add_body(doc, "The evaluation asks whether the core functions behave as specified, whether the tool remains usable without a network or API key, whether the rubric rewards the parts of a prompt that developers usually omit, and whether the prompt history is preserved. These questions are answered through the automated test suite, functional acceptance checks and an arithmetic analysis of the rubric. The evaluation does not measure the accuracy of retrieval or the quality of answers returned by external models, since no annotated dataset has been prepared for either.")
    add_heading_p(doc, "D. Test Cases and Acceptance Criteria", level=2)
    add_body(doc, "The automated suite has a recorded numerical result (T1 and T2). T3 to T12 are functional acceptance checks; the last column gives the feature or command with which each one can be demonstrated.")
    add_table(doc, [
        ["ID", "Test", "Expected result", "Evidence"],
        ["T1", "Automated unit and integration suite", "All tests pass", "Pass: 16/16 (pytest -v)"],
        ["T2", "Suite without a network connection", "No test needs the network or an API key", "Pass: suite is 100% offline-capable"],
        ["T3", "Project lifecycle", "Create, select, list, archive and delete; data of each project stays separate", "project commands; dashboard"],
        ["T4", "Context storage", "Each of the ten categories is saved and reloaded", "context set, context import"],
        ["T5", "Task-relevant selection", "Unrelated categories are left out, e.g. progress for a database task", "Relevance matrix; dashboard toggles"],
        ["T6", "Stage templates", "Each stage gives its own role and deliverables", "prompt generate --type"],
        ["T7", "Hybrid retrieval", "Relevant chunks returned for a question about indexed files", "rag index, rag query"],
        ["T8", "Quality scoring", "Same prompt gives the same score, with tips", "Score table after generation"],
        ["T9", "Gemini fallback", "Local draft kept when the key, quota or network is missing", "Refine without an API key"],
        ["T10", "Immutable versions", "A revision creates v2; v1 is unchanged", "history list, history diff"],
        ["T11", "Export", "Valid .md, .txt and .json files", "prompt export --format"],
        ["T12", "Analytics", "Summary of versions, scores and categories", "analytics summary"],
    ])
    add_heading_p(doc, "E. Verification Method", level=2)
    add_body(doc, "The automated tests are run with pytest -v and cover the core services, the command-line interface and the RAG subsystem. External calls are replaced by mocks, so the results do not depend on Gemini. The rubric analysis in Section V is calculated directly from the published weights and can be checked by hand. In this report a test is stated as passed only when a result is recorded in the project documentation; the remaining rows describe what should be observed during a demonstration.")

    # ---------------- V. RESULTS AND DISCUSSION ----------------
    add_heading_p(doc, "V. RESULTS AND DISCUSSION")
    add_heading_p(doc, "A. Application Screens", level=2)
    add_body(doc, "Figs. 4–6 show the application. The dashboard runs locally at http://127.0.0.1:8000 and is started with python -m ipdpo.main ui.")
    add_screenshot(doc, IMG_FIG4, "Fig. 4. Web dashboard: overview, project selection and analytics.")
    add_screenshot(doc, IMG_FIG5, "Fig. 5. Prompt Workbench: task detection, technique selection, quality evaluation and prompt draft.")
    add_screenshot(doc, IMG_FIG6, "Fig. 6. Project & Context manager: persistent context across the ten categories.")

    add_heading_p(doc, "B. Functional Results", level=2)
    add_body(doc, "The completed system covers the full path from stored context to exported prompt. A developer can manage several projects, record context in ten categories, generate prompts for eight development stages, add code snippets by hybrid search, read the score and tips, refine the draft, and save, compare and export versions. Both the dashboard and the command line provide this workflow.")
    add_body(doc, "All 16 automated tests pass without a network connection. This matters for the local-first claim, since it shows that the tested functions do not depend on a cloud service. The project documentation estimates that a multi-section architecture prompt takes about 3 seconds to produce from stored context, compared with about 15 minutes of manual writing. This is an estimate by the developers and not the result of a controlled user study.")

    add_heading_p(doc, "C. Evaluation Results Summary", level=2)
    add_table(doc, [
        ["Measure", "Result", "Evidence boundary"],
        ["Automated tests", "16 / 16 passed", "Covers core services, CLI and RAG"],
        ["Offline operation", "Suite runs fully offline", "Gemini refinement itself needs a network"],
        ["Development stages", "8 of 8 with dedicated templates", "Roles and deliverables in Table II"],
        ["Context categories", "10", "Stored separately for each project"],
        ["Rubric", "5 dimensions, 100 points", "Deterministic; structural completeness only"],
        ["Indexed file types", "6", "4 code and 2 document formats"],
        ["Export formats", "3", ".md, .txt and .json"],
        ["Interfaces", "2", "Web dashboard and CLI"],
        ["Time to create a prompt", "About 3 s against about 15 min by hand", "Developer estimate; no user study"],
        ["Retrieval accuracy", "Not measured", "Needs an annotated query set"],
        ["Effect on model answers", "Not measured", "Needs a controlled comparison"],
    ])

    add_heading_p(doc, "D. Analysis of the Quality Rubric", level=2)
    add_body(doc, "Since the rubric is an open formula, its behaviour can be analysed directly. Fig. 7(a) shows the maximum contribution of each dimension. Fig. 7(b) shows the highest total that is still possible when a dimension scores zero. A prompt with no project context cannot exceed 75, and a prompt with no constraints or no output format cannot exceed 85.")
    add_body(doc, 'A raw request such as "create login for my app" supplies no context, no constraints and no output format. Even if its clarity and specificity were perfect, its total could not exceed 25 + 20 = 45. The rubric therefore penalizes exactly those omissions identified in the problem statement. Adding the three missing parts raises the possible score by 55 points.')
    add_centered(doc, "Fig. 7. Rubric analysis: (a) maximum points for each dimension; (b) highest possible score when the stated dimension scores zero.", size=9.5, italic=True, space_after=8)
    add_body(doc, "Table V works through the formula for two sets of dimension scores. The inputs are assumed values chosen to show the calculation; they are not output recorded from the tool.")
    add_body(doc, "Table V. Worked example of the scoring formula (assumed dimension scores).")
    add_table(doc, [
        ["Dimension", "Weight", "Short request: score", "Short request: points", "Structured prompt: score", "Structured prompt: points"],
        ["Clarity (C)", "0.25", "40", "10.00", "95", "23.75"],
        ["Context (K)", "0.25", "0", "0.00", "90", "22.50"],
        ["Specificity (S)", "0.20", "20", "4.00", "85", "17.00"],
        ["Constraints (R)", "0.15", "0", "0.00", "90", "13.50"],
        ["Output (O)", "0.15", "0", "0.00", "100", "15.00"],
        ["Total (Q)", "1.00", "", "14.00", "", "91.75"],
    ])

    add_heading_p(doc, "E. Sample Output Format", level=2)
    add_body(doc, 'For a debugging task titled "Fix Connection Pool Leak" with the description "Investigate connection exhaustion during peak checkout load", IPDPO is designed to produce a prompt containing: (1) the role of a systems diagnostician; (2) the objective taken from the title and description; (3) the relevant project context, such as the technology stack and constraints; (4) up to three retrieved code snippets when --rag --top-k 3 is used; (5) explicit constraints; and (6) the required deliverables, namely root-cause analysis, reproduction steps, a minimal fix and regression tests. The score table and action menu follow the prompt. Appendix A gives an illustrative layout; the actual content depends on the stored context and indexed files.')

    add_heading_p(doc, "F. Error Analysis and Limitations", level=2)
    for b in [
        "A score of 100 indicates a structurally complete prompt. It cannot guarantee that an external model will not hallucinate.",
        "The rubric uses surface signals such as headings, action verbs and prohibition words, so a well-formatted prompt with wrong facts can still score highly.",
        "Prompt quality depends on the stored context. If the context is out of date, the prompt will repeat the outdated information.",
        "The database is a single local file. Teams must share exported files or version the database, as there is no live synchronization.",
        "New users must enter the project context before they see the main benefit.",
        "Indexing is limited to six text and code formats; PDF, Word and other source languages are not covered.",
        "Retrieval accuracy has not been measured, and the two search methods have not been compared on annotated questions.",
        "The saving in time and the improvement in model answers have not been tested with users.",
        "Refinement depends on the availability, quota and behaviour of a third-party model.",
    ]:
        doc.add_paragraph(b, style="List Bullet")

    add_heading_p(doc, "G. Ethical and Privacy Considerations", level=2)
    add_body(doc, "Project context may include unpublished designs, internal rules or client information. IPDPO stores this data on the developer's computer and does not send it elsewhere during local generation, scoring, retrieval or export. When the developer requests refinement, the draft prompt, including any context and code snippets in it, is sent to Google Gemini. The developer should therefore remove passwords, keys and personal data before refining a prompt or pasting it into any external assistant.")
    add_body(doc, "AI-generated code and designs also need human review. IPDPO improves the request, but responsibility for checking the correctness, security and licensing of the answer remains with the developer.")

    # ---------------- VI. CONCLUSION AND FUTURE WORK ----------------
    add_heading_p(doc, "VI. CONCLUSION AND FUTURE WORK")
    add_body(doc, "IPDPO shows that prompt writing for software development can be handled as a structured engineering activity. Project facts are stored once, selected according to the task, combined with retrieved code, compiled through role-based templates, scored by an open rubric and preserved as immutable versions. The developer receives a prompt that states the context, constraints and deliverables explicitly and can be used in any AI assistant.")
    add_body(doc, "The local-first design keeps project data on the developer's computer and keeps the core workflow available without a network connection. Gemini refinement adds value when it is available but is not required. All 16 automated tests pass offline, and the analysis of the rubric confirms that prompts lacking context, constraints and an output format are limited to 45 points. The main limitations are the heuristic nature of the score, the dependence on accurate context, single-user storage and the absence of a measured evaluation of retrieval and model responses.")
    add_heading_p(doc, "A. Future Work", level=2)
    for b in [
        "Read Git commit messages and branch diffs automatically into the development-progress category.",
        "Build lightweight VS Code and JetBrains plugins that use the local IPDPO database.",
        "Send one prompt to several local and remote models, such as Ollama, Claude and Gemini, and compare the code they return.",
        "Use tree-sitter parsers to extract entity schemas and API contracts directly from source code.",
        "Prepare an annotated query set and compare BM25, vector and hybrid retrieval.",
        "Compare model answers to raw and IPDPO-generated prompts in a controlled study with developers.",
        "Add synchronization so that a team can share project context and prompt history.",
        "Warn the user when stored context has not been updated for a long time.",
    ]:
        doc.add_paragraph(b, style="List Bullet")
    add_body(doc, "IPDPO is a working and tested foundation for context-aware prompt engineering. A measured study of its effect on model responses is needed before its benefit can be stated in numbers.")

    # ---------------- REFERENCES ----------------
    add_heading_p(doc, "REFERENCES")
    refs = [
        '[1] T. B. Brown et al., “Language Models are Few-Shot Learners,” Advances in Neural Information Processing Systems, vol. 33, 2020, pp. 1877–1901.',
        '[2] J. White et al., “A Prompt Pattern Catalog to Enhance Prompt Engineering with ChatGPT,” arXiv:2302.11382, 2023.',
        '[3] Y. Zhou et al., “Large Language Models Are Human-Level Prompt Engineers,” in Proc. ICLR, 2023.',
        '[4] O. Khattab et al., “DSPy: Compiling Declarative Language Model Calls into Self-Improving Pipelines,” arXiv:2310.03714, 2023.',
        '[5] P. Lewis et al., “Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks,” Advances in Neural Information Processing Systems, vol. 33, 2020, pp. 9459–9474.',
        '[6] S. Robertson and H. Zaragoza, “The Probabilistic Relevance Framework: BM25 and Beyond,” Foundations and Trends in Information Retrieval, vol. 3, no. 4, 2009, pp. 333–389.',
        '[7] N. Reimers and I. Gurevych, “Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks,” in Proc. EMNLP-IJCNLP, 2019.',
        '[8] N. F. Liu et al., “Lost in the Middle: How Language Models Use Long Contexts,” Transactions of the Association for Computational Linguistics, vol. 12, 2024, pp. 157–173.',
        '[9] Google, “Gemini API Documentation” and “Google Gen AI SDK,” Google AI for Developers.',
        '[10] SQLite, “SQLite FTS5 Extension” and “Write-Ahead Logging,” official documentation.',
        '[11] Chroma, “Chroma Documentation”; Pallets Projects, “Jinja Documentation.”',
        '[12] FastAPI, Typer, Rich, Pydantic, pandas and pytest, official project documentation.',
    ]
    for r in refs:
        add_body(doc, r)

    # ---------------- APPENDICES ----------------
    add_heading_p(doc, "APPENDIX A – PROMPT TEMPLATE AND RESPONSE DESIGN")
    add_heading_p(doc, "A. Prompt Construction Rules (Summary)", level=2)
    add_body(doc, "Assign one expert role that matches the development stage. State the user's immediate objective first. Include only the context categories relevant to the task. Add retrieved snippets as reference material when retrieval is enabled. Write constraints as explicit prohibitions and boundaries. End with the exact deliverables and their format. Leave no TODO or TBD placeholder. (This is a summary of the design; the full wording is maintained in the eight Jinja2 templates.)")
    add_heading_p(doc, "B. Illustrative Prompt Layout for a Debugging Task", level=2)
    add_body(doc, "The layout below was composed for this report from the sample project in the documentation. It shows the order of the sections and is not a verbatim output of the tool.")
    add_table(doc, [[
        "Role: You are a Principal Systems Diagnostician.\n"
        "Objective: Fix Connection Pool Leak. Investigate connection exhaustion during peak checkout load.\n"
        "Project context: Project: ECommercePlatform, a microservices shop. Technology stack: Python 3.11, FastAPI, PostgreSQL, Redis.\n"
        "Retrieved snippets: [Up to three code or document chunks from the local index, each with its file path]\n"
        "Constraints: Strictly no proprietary cloud vendor authentication; use self-hosted JWT. Do not change unrelated code. Avoid deprecated syntax.\n"
        "Required output: 1. Root-cause analysis. 2. Steps to reproduce. 3. Minimal fix as a diff. 4. Regression tests that mock all network calls."
    ]])
    add_heading_p(doc, "C. Scoring, Refinement and Saving Rules", level=2)
    add_body(doc, "Every draft is scored before any action is offered. Editing or refining a prompt triggers a new score. A Gemini reply is accepted only if it matches the expected structure; otherwise the local draft is kept. Saving creates a new version and never replaces an old one. A discarded draft is not added to the history.")

    add_heading_p(doc, "APPENDIX B – IMPLEMENTATION CHECKLIST")
    add_table(doc, [
        ["Item", "Acceptance evidence"],
        ["Project management", "Create, select, list, archive and delete projects"],
        ["Context store", "Ten categories saved in SQLite; import from a file"],
        ["Relevance matrix", "Relevant categories selected by task; manual toggles"],
        ["Prompt templates", "Eight Jinja2 templates, one for each stage"],
        ["Hybrid RAG", "Local files indexed in SQLite FTS5 and ChromaDB"],
        ["Quality rubric", "Five weighted dimensions, total of 100, with tips"],
        ["Gemini refinement", "Structured JSON output; offline fallback"],
        ["Versioning", "Immutable versions with line-by-line diffs"],
        ["Export and analytics", ".md, .txt and .json; Pandas summary"],
        ["Interfaces", "Web dashboard at port 8000; Typer and Rich CLI"],
        ["Automated tests", "16 of 16 pytest tests pass, fully offline"],
    ])

    add_heading_p(doc, "APPENDIX C – TEAM CONTRIBUTION")
    add_body(doc, "The following table lists the team members, their university seat numbers and their work allocation.")
    add_table(doc, [
        ["Name", "USN", "Contribution"],
        ["Aman Kundal", "1MS24CS016", "System architecture, FastAPI web dashboard (CAT UI), Hybrid RAG subsystem, automated testing"],
        ["Chetan Kumar", "1MS24CS053", "CLI implementation, Jinja2 prompt templates, quality evaluation rubric, report & documentation"],
    ])
    add_body(doc, "Project Repository / Demo Link: https://github.com/Aman-pixels/prompt_project")

    doc.save(str(output_path))
    print(f"Saved report to: {output_path}")


if __name__ == "__main__":
    build_report(Path("a:/prompt_project/IPDPO_MSRIT_Project_Report.docx"))
