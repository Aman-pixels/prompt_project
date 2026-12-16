/* IPDPO Web Dashboard Frontend Logic */

const state = {
  activeProjectId: null,
  projects: [],
  currentPromptId: null,
  currentMethod: "local_template",
  currentModelName: null,
  currentRefinementNotes: null,
  currentLatencyMs: 0,
  selectedHistoryPromptId: null,
  expectedCategories: [],
  excludedCategories: new Set(),
};

// --- Helpers ---

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err.detail || msg;
    } catch (_) {}
    throw new Error(msg);
  }
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return res.json();
  }
  return res.text();
}

function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toastContainer");
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

// --- Navigation ---

function switchTab(tabName) {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });

  if (tabName === "overview") loadAnalytics();
  if (tabName === "context") loadContextView();
  if (tabName === "workbench") refreshRelevanceMatrix();
  if (tabName === "history") loadHistory();
}

// --- Health & Projects ---

async function loadHealth() {
  try {
    const data = await api("/api/health");
    document.getElementById("appVersionTag").textContent = `v${data.version}`;
    const badge = document.getElementById("geminiStatusBadge");
    if (data.gemini_available) {
      badge.className = "status-pill status-online";
      badge.textContent = `Gemini Ready (${data.gemini_model})`;
    } else {
      badge.className = "status-pill status-offline";
      badge.textContent = "Offline / Local Deterministic Mode";
    }
  } catch (err) {
    showToast(`Health check failed: ${err.message}`, "error");
  }
}

async function loadProjects() {
  const data = await api("/api/projects");
  state.projects = data.projects;
  state.activeProjectId = data.active_project_id;

  const select = document.getElementById("activeProjectSelect");
  select.innerHTML = "";

  if (!state.projects.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = "No projects yet — click + New or Load Demo";
    select.appendChild(opt);
  } else {
    state.projects.forEach((p) => {
      const opt = document.createElement("option");
      opt.value = p.project_id;
      opt.textContent = `${p.name} (${p.context_count || 0}/10 ctx)`;
      if (p.project_id === state.activeProjectId) opt.selected = true;
      select.appendChild(opt);
    });
  }

  await refreshCurrentTab();
}

async function refreshCurrentTab() {
  const activeBtn = document.querySelector(".nav-item.active");
  const tab = activeBtn ? activeBtn.dataset.tab : "overview";
  if (tab === "overview") await loadAnalytics();
  if (tab === "context") await loadContextView();
  if (tab === "workbench") await refreshRelevanceMatrix();
  if (tab === "history") await loadHistory();
}

// --- Analytics ---

async function loadAnalytics() {
  try {
    const globalData = await api("/api/analytics/global");
    document.getElementById("kpiGlobalProjects").textContent = globalData.total_projects;
    document.getElementById("kpiGlobalPrompts").textContent = `${globalData.total_prompts} total prompts`;
    document.getElementById("kpiGlobalAvgScore").textContent = globalData.overall_average_score;
    document.getElementById("kpiGlobalVersions").textContent = `${globalData.total_versions} versions preserved`;

    renderDistribution(
      "methodDistributionChart",
      globalData.generation_methods,
      null,
      "No prompt versions saved yet."
    );

    if (state.activeProjectId) {
      const projData = await api(`/api/analytics/summary/${state.activeProjectId}`);
      document.getElementById("kpiProjectPrompts").textContent = projData.total_prompts;
      document.getElementById("kpiProjectVersions").textContent = `${projData.total_versions} immutable versions`;
      document.getElementById("kpiProjectAvgScore").textContent = projData.average_score;

      renderDistribution(
        "taskDistributionChart",
        projData.task_distribution,
        projData.score_by_task,
        "No prompts generated yet for this project."
      );
    } else {
      document.getElementById("kpiProjectPrompts").textContent = "0";
      document.getElementById("kpiProjectVersions").textContent = "No active project";
      document.getElementById("kpiProjectAvgScore").textContent = "0.0";
    }
  } catch (err) {
    showToast(`Failed to load analytics: ${err.message}`, "error");
  }
}

function renderDistribution(containerId, countsMap, avgScoresMap, emptyMsg) {
  const el = document.getElementById(containerId);
  const entries = Object.entries(countsMap || {});
  if (!entries.length) {
    el.innerHTML = `<p class="empty-state">${escapeHtml(emptyMsg)}</p>`;
    return;
  }
  const maxVal = Math.max(...entries.map(([, v]) => v), 1);
  el.innerHTML = entries
    .map(([key, count]) => {
      const pct = Math.round((count / maxVal) * 100);
      const extra = avgScoresMap && avgScoresMap[key] !== undefined ? ` (${avgScoresMap[key]} pts)` : "";
      return `
        <div class="chart-row">
          <span>${escapeHtml(key)}</span>
          <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>
          <strong>${count}${extra}</strong>
        </div>
      `;
    })
    .join("");
}

// --- Project & Context Manager ---

async function loadContextView() {
  const projContainer = document.getElementById("projectListContainer");
  projContainer.innerHTML = state.projects.length
    ? state.projects
        .map((p) => {
          const isActive = p.project_id === state.activeProjectId;
          return `
            <div class="project-item ${isActive ? "active-proj" : ""}">
              <div>
                <strong>${escapeHtml(p.name)}</strong>
                <div class="subtitle">${escapeHtml(p.description || "No description")}</div>
                <small class="badge badge-neutral">${escapeHtml(p.status)} • ${p.context_count || 0}/10 context</small>
              </div>
              <div class="draft-actions">
                ${
                  isActive
                    ? `<span class="badge badge-ok">Active</span>`
                    : `<button class="btn btn-primary btn-sm" onclick="selectProject('${p.project_id}')">Select</button>`
                }
                <button class="btn btn-danger btn-sm" onclick="deleteProject('${p.project_id}', '${escapeHtml(p.name)}')">Delete</button>
              </div>
            </div>
          `;
        })
        .join("")
    : `<p class="empty-state">No projects found.</p>`;

  const ctxContainer = document.getElementById("contextCategoriesContainer");
  if (!state.activeProjectId) {
    document.getElementById("ctxCompletenessPill").textContent = "0 / 10 Categories Set";
    ctxContainer.innerHTML = `<p class="empty-state">Select or create a project to manage its context.</p>`;
    return;
  }

  const data = await api(`/api/projects/${state.activeProjectId}/context`);
  document.getElementById("ctxCompletenessPill").textContent = `${data.populated_count} / ${data.total_count} Categories Set`;

  ctxContainer.innerHTML = data.categories
    .map((item) => {
      const badge = item.is_set
        ? `<span class="badge badge-ok">Populated</span>`
        : `<span class="badge badge-warn">Empty</span>`;
      return `
        <div class="ctx-card">
          <div class="ctx-card-header">
            <strong>${escapeHtml(item.category.replaceAll("_", " ").toUpperCase())}</strong>
            ${badge}
          </div>
          <textarea id="ctx-input-${item.category}" class="textarea-input" rows="3" placeholder="Enter ${escapeHtml(item.category)} details...">${escapeHtml(item.content)}</textarea>
          <div class="ctx-card-actions">
            ${
              item.is_set
                ? `<button class="btn btn-secondary btn-sm" onclick="clearContextCategory('${item.category}')">Clear</button>`
                : ""
            }
            <button class="btn btn-primary btn-sm" onclick="saveContextCategory('${item.category}')">Save</button>
          </div>
        </div>
      `;
    })
    .join("");
}

window.selectProject = async (projectId) => {
  await api(`/api/projects/${projectId}/select`, { method: "POST" });
  showToast("Active project switched", "success");
  await loadProjects();
};

window.deleteProject = async (projectId, name) => {
  if (!confirm(`Delete project "${name}" and all its prompts/context?`)) return;
  await api(`/api/projects/${projectId}`, { method: "DELETE" });
  showToast(`Deleted project "${name}"`, "info");
  await loadProjects();
};

window.saveContextCategory = async (category) => {
  const val = document.getElementById(`ctx-input-${category}`).value;
  try {
    await api(`/api/projects/${state.activeProjectId}/context/${category}`, {
      method: "PUT",
      body: JSON.stringify({ content: val }),
    });
    showToast(`Saved ${category}`, "success");
    await loadProjects();
  } catch (err) {
    showToast(err.message, "error");
  }
};

window.clearContextCategory = async (category) => {
  await api(`/api/projects/${state.activeProjectId}/context/${category}`, { method: "DELETE" });
  showToast(`Cleared ${category}`, "info");
  await loadProjects();
};

// --- Prompt Workbench ---

async function refreshRelevanceMatrix() {
  const taskType = document.getElementById("wbTaskType").value;
  const pillsEl = document.getElementById("wbRelevantPills");
  const missingBadge = document.getElementById("wbMissingBadge");

  if (!state.activeProjectId) {
    pillsEl.innerHTML = `<span class="empty-state">Select a project first.</span>`;
    missingBadge.className = "badge badge-warn";
    missingBadge.textContent = "No Active Project";
    return;
  }

  try {
    const data = await api(`/api/projects/${state.activeProjectId}/context/relevant/${taskType}`);
    state.expectedCategories = data.expected_categories || [];
    renderContextPills(data.missing_categories || []);

    if (data.missing_categories.length === 0) {
      missingBadge.className = "badge badge-ok";
      missingBadge.textContent = "All Relevant Context Present";
    } else {
      missingBadge.className = "badge badge-warn";
      missingBadge.textContent = `${data.missing_categories.length} Missing`;
    }
  } catch (err) {
    pillsEl.innerHTML = "";
  }
}

function renderContextPills(missingList = []) {
  const pillsEl = document.getElementById("wbRelevantPills");
  pillsEl.innerHTML = state.expectedCategories
    .map((cat) => {
      const isMissing = missingList.includes(cat);
      const isExcluded = state.excludedCategories.has(cat);
      const cls = isExcluded ? "excluded" : isMissing ? "missing" : "present";
      const prefix = isExcluded ? "[-] " : isMissing ? "[!] " : "[+] ";
      return `<span class="ctx-pill ${cls}" onclick="toggleContextPill('${cat}')">${prefix}${escapeHtml(cat)}</span>`;
    })
    .join("");
}

window.toggleContextPill = (cat) => {
  if (state.excludedCategories.has(cat)) {
    state.excludedCategories.delete(cat);
  } else {
    state.excludedCategories.add(cat);
  }
  refreshRelevanceMatrix();
};

function renderEvaluation(ev) {
  if (!ev) return;
  const overall = document.getElementById("wbOverallScore");
  overall.textContent = ev.overall_score;

  const dims = [
    ["c", ev.clarity.score],
    ["k", ev.context_completeness.score],
    ["s", ev.task_specificity.score],
    ["r", ev.constraint_definition.score],
    ["o", ev.output_specification.score],
  ];

  dims.forEach(([key, score]) => {
    const bar = document.getElementById(`bar-${key}`);
    bar.style.width = `${score}%`;
    bar.style.background =
      score >= 80 ? "#111111" : score >= 60 ? "#5c5c57" : "#9b9b94";
    document.getElementById(`val-${key}`).textContent = `${score}`;
  });

  const recBox = document.getElementById("wbRecommendationsBox");
  const recs = [...(ev.weaknesses || []), ...(ev.recommendations || [])];
  if (recs.length) {
    recBox.classList.remove("hidden");
    recBox.innerHTML = `<strong>Improvement Suggestions:</strong><ul>${recs
      .slice(0, 6)
      .map((r) => `<li>${escapeHtml(r)}</li>`)
      .join("")}</ul>`;
  } else {
    recBox.classList.add("hidden");
  }
}

function setWorkbenchButtonsEnabled(enabled, isSaved = false) {
  document.getElementById("btnRefineGemini").disabled = !enabled;
  document.getElementById("btnReEvaluate").disabled = !enabled;
  document.getElementById("btnCopyPrompt").disabled = !enabled;
  document.getElementById("btnSaveVersion").disabled = !enabled;
  document.getElementById("btnOpenPlayground").disabled = !enabled;
  document.getElementById("btnOpenCompare").disabled = !enabled;
  document.querySelectorAll(".export-btn").forEach((b) => {
    b.disabled = !isSaved;
  });
}

function getSelectedTechniques() {
  return Array.from(document.querySelectorAll(".tech-check:checked")).map((el) => el.value);
}

function getFewShotExamples() {
  return Array.from(document.querySelectorAll(".fewshot-item"))
    .map((item) => ({
      input: item.querySelector(".fs-input").value.trim(),
      output: item.querySelector(".fs-output").value.trim(),
    }))
    .filter((ex) => ex.input || ex.output);
}

function addFewShotRow(inputVal = "", outputVal = "") {
  const list = document.getElementById("wbFewShotList");
  const div = document.createElement("div");
  div.className = "fewshot-item";
  div.innerHTML = `
    <input type="text" class="text-input fs-input" placeholder="Example Input (e.g., POST /login with valid credentials)" value="${escapeHtml(inputVal)}" />
    <input type="text" class="text-input fs-output" placeholder="Expected Output (e.g., 200 OK with JWT access_token)" value="${escapeHtml(outputVal)}" />
    <button type="button" class="btn btn-secondary btn-sm" onclick="this.parentElement.remove()">Remove</button>
  `;
  list.appendChild(div);
}

async function detectTaskStage() {
  const desc = document.getElementById("wbDescription").value.trim();
  if (!desc) {
    showToast("Enter a task description first.", "error");
    return;
  }
  const useGemini = document.getElementById("wbDetectGemini").checked;
  try {
    const data = await api("/api/tasks/detect", {
      method: "POST",
      body: JSON.stringify({ task_description: desc, use_gemini_fallback: useGemini }),
    });
    const det = data.detection;
    document.getElementById("wbTaskType").value = det.task_type;
    state.excludedCategories.clear();
    await refreshRelevanceMatrix();

    const ind = document.getElementById("wbDetectIndicator");
    ind.classList.remove("hidden");
    ind.textContent = `Detected: ${det.task_type} (${det.method}, ${Math.round(det.confidence * 100)}% conf) — ${det.reason}`;
    showToast(`Detected stage: ${det.task_type}`, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function recommendTechniques() {
  const taskType = document.getElementById("wbTaskType").value;
  const desc = document.getElementById("wbDescription").value.trim();
  const hasExamples = getFewShotExamples().length > 0;
  try {
    const data = await api("/api/tasks/recommend-techniques", {
      method: "POST",
      body: JSON.stringify({ task_type: taskType, task_description: desc, has_examples: hasExamples }),
    });
    const rec = data.recommendation;
    document.querySelectorAll(".tech-check").forEach((cb) => {
      cb.checked = rec.recommended_techniques.includes(cb.value);
    });
    document.getElementById("wbFewShotBox").classList.toggle(
      "hidden",
      !document.getElementById("techFewShotCheck").checked
    );
    const reasonEl = document.getElementById("wbTechniqueReason");
    reasonEl.classList.remove("hidden");
    reasonEl.textContent = `Recommended: ${rec.recommended_techniques.join(", ")} — ${rec.explanation}`;
    showToast("Applied recommended techniques", "info");
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function generatePrompt() {
  if (!state.activeProjectId) {
    showToast("Please select or create a project first.", "error");
    return;
  }
  const taskType = document.getElementById("wbTaskType").value;
  const title = document.getElementById("wbTitle").value.trim() || `${taskType} prompt`;
  const desc = document.getElementById("wbDescription").value.trim();
  const supp = document.getElementById("wbSupplementary").value;
  const useRag = document.getElementById("wbUseRag").checked;
  const ragLimit = parseInt(document.getElementById("wbRagLimit").value || "3", 10);

  if (!desc) {
    showToast("Please enter an immediate task description.", "error");
    return;
  }

  document.getElementById("wbTitle").value = title;
  const btn = document.getElementById("btnGeneratePrompt");
  btn.disabled = true;
  btn.textContent = "Generating...";

  try {
    const includedCategories = state.expectedCategories.filter((c) => !state.excludedCategories.has(c));
    const techniques = getSelectedTechniques();
    const fewShotExamples = getFewShotExamples();
    const data = await api("/api/prompts/preview", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        task_type: taskType,
        task_description: desc,
        supplementary_input: supp,
        use_rag: useRag,
        rag_limit: ragLimit,
        included_categories: includedCategories,
        techniques: techniques,
        few_shot_examples: fewShotExamples,
      }),
    });

    document.getElementById("wbAnalysisCard").classList.add("hidden");

    state.currentPromptId = null;
    state.currentMethod = "local_template";
    state.currentModelName = null;
    state.currentRefinementNotes = null;
    state.currentLatencyMs = 0;

    document.getElementById("wbPromptOutput").value = data.prompt_content;
    document.getElementById("wbMethodBadge").textContent = "Local Jinja2 Template";
    document.getElementById("wbMethodBadge").className = "badge badge-neutral";
    document.getElementById("wbSavedPromptBadge").classList.add("hidden");

    renderEvaluation(data.evaluation);
    setWorkbenchButtonsEnabled(true, false);

    // Run Requirement Validation automatically
    await validateCurrentPrompt(data.prompt_content);
    document.getElementById("wbCandidatesCard").classList.add("hidden");

    // RAG Hits display
    const ragCard = document.getElementById("wbRagHitsCard");
    const ragList = document.getElementById("wbRagHitsList");
    if (data.rag_hits && data.rag_hits.length) {
      ragCard.classList.remove("hidden");
      document.getElementById("wbTokenReductionBadge").textContent = "RAG Active";
      document.getElementById("wbRagNotices").textContent =
        "Ranking scores are uncalibrated retrieval scores. Retrieved documents are treated as untrusted data.";
      ragList.innerHTML = renderRagHitCards(data.rag_hits);
    } else {
      ragCard.classList.add("hidden");
    }

    showToast("Prompt generated and evaluated!", "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Generate & Evaluate";
  }
}

async function refineWithGemini() {
  const promptText = document.getElementById("wbPromptOutput").value;
  if (!promptText.trim()) return;

  const btn = document.getElementById("btnRefineGemini");
  btn.disabled = true;
  btn.textContent = "Refining...";

  try {
    const data = await api("/api/prompts/refine", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        task_type: document.getElementById("wbTaskType").value,
        task_description: document.getElementById("wbDescription").value,
        prompt_content: promptText,
        supplementary_input: document.getElementById("wbSupplementary").value,
      }),
    });

    if (!data.success) {
      showToast(data.message || "Gemini unavailable — keeping local draft.", "info");
      return;
    }

    document.getElementById("wbPromptOutput").value = data.refined_prompt;
    state.currentMethod = "gemini_refined";
    state.currentModelName = data.model_name;
    state.currentLatencyMs = data.latency_ms;
    state.currentRefinementNotes = {
      weaknesses: data.weaknesses_identified,
      improvements: data.suggested_improvements || data.improvements_made,
      explanation: data.explanation_of_changes,
    };

    document.getElementById("wbMethodBadge").textContent = `Gemini Refined (${data.latency_ms}ms)`;
    document.getElementById("wbMethodBadge").className = "badge badge-ok";
    renderEvaluation(data.evaluation);

    const analysisCard = document.getElementById("wbAnalysisCard");
    const analysisBody = document.getElementById("wbAnalysisBody");
    analysisCard.classList.remove("hidden");
    analysisBody.innerHTML = `
      ${data.weaknesses_identified?.length ? `<div><strong>Weaknesses Identified:</strong><ul>${data.weaknesses_identified.map((w) => `<li>${escapeHtml(w)}</li>`).join("")}</ul></div>` : ""}
      ${(data.suggested_improvements || data.improvements_made)?.length ? `<div><strong>Improvements Applied:</strong><ul>${(data.suggested_improvements || data.improvements_made).map((i) => `<li>${escapeHtml(i)}</li>`).join("")}</ul></div>` : ""}
      ${data.explanation_of_changes ? `<div><strong>Explanation:</strong> ${escapeHtml(data.explanation_of_changes)}</div>` : ""}
    `;
    showToast("Refined with Gemini!", "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Refine (Gemini)";
  }
}

async function reEvaluatePrompt() {
  const promptText = document.getElementById("wbPromptOutput").value;
  if (!promptText.trim()) return;

  const data = await api("/api/prompts/evaluate", {
    method: "POST",
    body: JSON.stringify({
      project_id: state.activeProjectId,
      task_type: document.getElementById("wbTaskType").value,
      task_description: document.getElementById("wbDescription").value || "Manual prompt edit",
      prompt_content: promptText,
      supplementary_input: document.getElementById("wbSupplementary").value,
    }),
  });
  if (state.currentMethod === "local_template") {
    state.currentMethod = "user_edited";
  }
  renderEvaluation(data.evaluation);
  showToast("Re-evaluated prompt score", "info");
}

async function savePromptVersion() {
  const promptText = document.getElementById("wbPromptOutput").value;
  const title = document.getElementById("wbTitle").value.trim() || "Untitled Prompt";
  if (!promptText.trim()) return;

  try {
    const data = await api("/api/prompts/save", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        prompt_id: state.currentPromptId,
        title: title,
        task_type: document.getElementById("wbTaskType").value,
        prompt_content: promptText,
        task_description: document.getElementById("wbDescription").value,
        supplementary_input: document.getElementById("wbSupplementary").value,
        generation_method: state.currentMethod,
        model_name: state.currentModelName,
        refinement_notes: state.currentRefinementNotes,
        execution_time_ms: state.currentLatencyMs,
      }),
    });

    state.currentPromptId = data.version.prompt_id;
    const savedBadge = document.getElementById("wbSavedPromptBadge");
    savedBadge.textContent = `Saved v${data.version.version_number}`;
    savedBadge.classList.remove("hidden");

    setWorkbenchButtonsEnabled(true, true);
    showToast(`Saved Prompt Version v${data.version.version_number}!`, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
}

// --- RAG Tab ---

function renderRagHitCards(hits) {
  return hits
    .map((h, i) => {
      const fileName = h.source_file ? h.source_file.split(/[\\/]/).pop() : "unknown";
      return `
        <div class="rag-hit-card">
          <div class="rag-hit-meta">
            <span>#${i + 1} • ${escapeHtml(fileName)} (${escapeHtml(h.engine)})</span>
            <span>Score: ${escapeHtml(h.score)}</span>
          </div>
          <div class="rag-hit-content">${escapeHtml(h.content)}</div>
        </div>
      `;
    })
    .join("");
}

async function indexRagPath() {
  if (!state.activeProjectId) {
    showToast("Select a project first.", "error");
    return;
  }
  const pathVal = document.getElementById("ragIndexPath").value.trim();
  if (!pathVal) return;

  const btn = document.getElementById("btnRagIndex");
  btn.disabled = true;
  btn.textContent = "Indexing...";
  try {
    const data = await api("/api/rag/index", {
      method: "POST",
      body: JSON.stringify({ project_id: state.activeProjectId, path: pathVal }),
    });
    const banner = document.getElementById("ragIndexResult");
    banner.textContent = `Indexed ${data.indexed_chunks} chunks from "${data.path}" into SQLite FTS5 & ChromaDB.`;
    banner.classList.remove("hidden");
    showToast(`Indexed ${data.indexed_chunks} chunks`, "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Index Path";
  }
}

async function queryRagIndex() {
  if (!state.activeProjectId) {
    showToast("Select a project first.", "error");
    return;
  }
  const query = document.getElementById("ragQueryInput").value.trim();
  if (!query) return;

  try {
    const data = await api("/api/rag/query", {
      method: "POST",
      body: JSON.stringify({ project_id: state.activeProjectId, query, limit: 5 }),
    });
    const el = document.getElementById("ragQueryResults");
    el.innerHTML = data.hits.length
      ? renderRagHitCards(data.hits)
      : `<p class="empty-state">No matching chunks found. Try indexing a directory first.</p>`;
  } catch (err) {
    showToast(err.message, "error");
  }
}

// --- History & Version Diff ---

async function loadHistory() {
  const listEl = document.getElementById("historyPromptList");
  if (!state.activeProjectId) {
    listEl.innerHTML = `<p class="empty-state">Select a project to view its prompt history.</p>`;
    return;
  }

  const data = await api(`/api/projects/${state.activeProjectId}/prompts`);
  if (!data.prompts.length) {
    listEl.innerHTML = `<p class="empty-state">No saved prompts yet for this project.</p>`;
    return;
  }

  listEl.innerHTML = data.prompts
    .map(
      (p) => `
      <div class="history-item" onclick="inspectPromptVersions('${p.prompt_id}')">
        <div>
          <strong>${escapeHtml(p.title)}</strong>
          <div class="subtitle">${escapeHtml(p.task_type)} • v${p.current_version}</div>
        </div>
        <span class="badge badge-ok">${p.quality_score ?? "--"}/100</span>
      </div>
    `
    )
    .join("");
}

window.inspectPromptVersions = async (promptId) => {
  state.selectedHistoryPromptId = promptId;
  const data = await api(`/api/prompts/${promptId}/versions`);
  document.getElementById("historySelectedTitle").textContent = `${data.prompt.title} (${data.versions.length} versions)`;

  const tableHtml = `
    <table class="versions-table">
      <thead>
        <tr>
          <th>Version</th>
          <th>Method</th>
          <th>Score</th>
          <th>Created</th>
          <th>Export</th>
        </tr>
      </thead>
      <tbody>
        ${data.versions
          .map(
            (v) => `
          <tr>
            <td><strong>v${v.version_number}</strong></td>
            <td>${escapeHtml(v.generation_method)}</td>
            <td><span class="badge badge-ok">${v.quality_score}/100</span></td>
            <td>${escapeHtml(v.created_at.slice(0, 19).replace("T", " "))}</td>
            <td>
              <a class="btn btn-secondary btn-sm" href="/api/prompts/${promptId}/export?format=md&version=${v.version_number}">.MD</a>
              <a class="btn btn-secondary btn-sm" href="/api/prompts/${promptId}/export?format=json&version=${v.version_number}">.JSON</a>
            </td>
          </tr>
        `
          )
          .join("")}
      </tbody>
    </table>
  `;
  document.getElementById("historyVersionsTable").innerHTML = tableHtml;

  const diffControls = document.getElementById("historyDiffControls");
  const diffViewer = document.getElementById("historyDiffViewer");
  if (data.versions.length >= 2) {
    diffControls.classList.remove("hidden");
    const opts = data.versions.map((v) => `<option value="${v.version_number}">v${v.version_number}</option>`).join("");
    document.getElementById("diffV1").innerHTML = opts;
    document.getElementById("diffV2").innerHTML = opts;
    document.getElementById("diffV1").value = data.versions[0].version_number;
    document.getElementById("diffV2").value = data.versions[data.versions.length - 1].version_number;
    await runVersionDiff();
  } else {
    diffControls.classList.add("hidden");
    diffViewer.classList.remove("hidden");
    diffViewer.textContent = data.versions[0]?.prompt_content || "";
  }
};

async function runVersionDiff() {
  if (!state.selectedHistoryPromptId) return;
  const v1 = document.getElementById("diffV1").value;
  const v2 = document.getElementById("diffV2").value;
  const data = await api(`/api/prompts/${state.selectedHistoryPromptId}/diff?v1=${v1}&v2=${v2}`);
  const viewer = document.getElementById("historyDiffViewer");
  viewer.classList.remove("hidden");

  if (!data.unified_diff) {
    viewer.textContent = `No textual differences between v${v1} and v${v2}.`;
    return;
  }

  viewer.innerHTML = data.unified_diff
    .split("\n")
    .map((line) => {
      const safe = escapeHtml(line);
      if (line.startsWith("+") && !line.startsWith("+++")) return `<span class="diff-add">${safe}</span>`;
      if (line.startsWith("-") && !line.startsWith("---")) return `<span class="diff-del">${safe}</span>`;
      if (line.startsWith("@@")) return `<span class="diff-hunk">${safe}</span>`;
      return `<span>${safe}\n</span>`;
    })
    .join("");
}

// --- Playground & Comparison ---

function formatTokenBadge(exec) {
  if (!exec) return "Tokens: N/A";
  if (exec.total_tokens !== null && exec.total_tokens !== undefined) {
    return `Tokens: ${exec.total_tokens} (${exec.prompt_tokens ?? "?"} in / ${exec.completion_tokens ?? "?"} out)`;
  }
  return "Tokens: N/A (not returned)";
}

async function executePlayground() {
  const promptText = document.getElementById("pgPromptInput").value.trim();
  const confirmSend = document.getElementById("pgConfirmSend").checked;
  const temp = parseFloat(document.getElementById("pgTemp").value || "0.2");
  const errBanner = document.getElementById("pgErrorBanner");
  errBanner.classList.add("hidden");

  if (!promptText) {
    showToast("Enter a prompt to execute.", "error");
    return;
  }
  if (!confirmSend) {
    errBanner.textContent = "Please check the confirmation box before sending project context to Gemini.";
    errBanner.classList.remove("hidden");
    return;
  }

  const btn = document.getElementById("btnExecutePlayground");
  btn.disabled = true;
  btn.textContent = "Executing...";
  document.getElementById("pgResponseOutput").textContent = "Waiting for Gemini response...";

  try {
    const res = await api("/api/playground/execute", {
      method: "POST",
      body: JSON.stringify({ prompt_content: promptText, temperature: temp, confirm_send: true }),
    });
    document.getElementById("pgMetaBar").innerHTML = `
      <span class="badge badge-neutral">Model: ${escapeHtml(res.model_name || "--")}</span>
      <span class="badge badge-neutral">Latency: ${res.execution_time_ms} ms</span>
      <span class="badge badge-neutral">${escapeHtml(formatTokenBadge(res))}</span>
    `;
    if (!res.success) {
      errBanner.textContent = res.error || "Execution failed.";
      errBanner.classList.remove("hidden");
      document.getElementById("pgResponseOutput").textContent = "No response received.";
      return;
    }
    document.getElementById("pgResponseOutput").textContent = res.response_text || "";
    document.getElementById("btnCopyPgResponse").disabled = false;
    showToast("Prompt executed!", "success");
  } catch (err) {
    errBanner.textContent = err.message;
    errBanner.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "Execute Prompt";
  }
}

async function runComparison(executeBoth = false) {
  if (!state.activeProjectId) {
    showToast("Select a project first.", "error");
    return;
  }
  const orig = document.getElementById("cmpOriginalPrompt").value.trim();
  const opt = document.getElementById("cmpOptimizedPrompt").value.trim();
  const confirmSend = document.getElementById("cmpConfirmSend").checked;
  const errBanner = document.getElementById("cmpErrorBanner");
  errBanner.classList.add("hidden");

  if (!orig || !opt) {
    showToast("Both Original and Optimized prompts are required.", "error");
    return;
  }
  if (executeBoth && !confirmSend) {
    errBanner.textContent = "Please check the confirmation box before executing both prompts on Gemini.";
    errBanner.classList.remove("hidden");
    return;
  }

  const btn = executeBoth ? document.getElementById("btnCompareExecuteBoth") : document.getElementById("btnCompareScoresOnly");
  const oldLabel = btn.textContent;
  btn.disabled = true;
  btn.textContent = executeBoth ? "Executing Both..." : "Comparing...";

  try {
    const data = await api("/api/prompts/compare", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        task_type: document.getElementById("wbTaskType").value,
        task_description: document.getElementById("wbDescription").value.trim() || orig,
        original_prompt: orig,
        optimized_prompt: opt,
        supplementary_input: document.getElementById("wbSupplementary").value,
        execute_both: executeBoth,
        temperature: 0.2,
        confirm_send: confirmSend,
      }),
    });

    document.getElementById("cmpResultsArea").classList.remove("hidden");
    document.getElementById("cmpOrigScoreBadge").textContent = `Before: ${data.original_evaluation.overall_score}/100`;
    document.getElementById("cmpOptScoreBadge").textContent = `After: ${data.optimized_evaluation.overall_score}/100`;

    const dims = [
      ["Clarity (25%)", data.original_evaluation.clarity.score, data.optimized_evaluation.clarity.score],
      ["Context Completeness (25%)", data.original_evaluation.context_completeness.score, data.optimized_evaluation.context_completeness.score],
      ["Task Specificity (20%)", data.original_evaluation.task_specificity.score, data.optimized_evaluation.task_specificity.score],
      ["Constraint Definition (15%)", data.original_evaluation.constraint_definition.score, data.optimized_evaluation.constraint_definition.score],
      ["Output Specification (15%)", data.original_evaluation.output_specification.score, data.optimized_evaluation.output_specification.score],
    ];
    document.getElementById("cmpBarsContainer").innerHTML = dims
      .map(
        ([label, b, a]) => `
        <div class="cmp-bar-row">
          <span>${escapeHtml(label)}</span>
          <div class="cmp-dual-bars">
            <div class="progress-bar"><div class="progress-fill bar-before" style="width:${b}%"></div></div>
            <div class="progress-bar"><div class="progress-fill bar-after" style="width:${a}%"></div></div>
          </div>
          <span>${b} → <strong>${a}</strong></span>
        </div>
      `
      )
      .join("");

    const sumBox = document.getElementById("cmpSummaryBox");
    if (data.summary_improvements?.length) {
      sumBox.classList.remove("hidden");
      sumBox.innerHTML = `<strong>Structural Improvements:</strong> ${escapeHtml(data.summary_improvements.join(" | "))}`;
    } else {
      sumBox.classList.add("hidden");
    }

    const execGrid = document.getElementById("cmpExecutionsGrid");
    if (executeBoth && data.original_execution && data.optimized_execution) {
      execGrid.classList.remove("hidden");
      document.getElementById("cmpOrigExecMeta").textContent =
        `${data.original_execution.execution_time_ms} ms | ${formatTokenBadge(data.original_execution)}`;
      document.getElementById("cmpOptExecMeta").textContent =
        `${data.optimized_execution.execution_time_ms} ms | ${formatTokenBadge(data.optimized_execution)}`;
      document.getElementById("cmpOrigResponse").textContent =
        data.original_execution.success ? data.original_execution.response_text : (data.original_execution.error || "Failed");
      document.getElementById("cmpOptResponse").textContent =
        data.optimized_execution.success ? data.optimized_execution.response_text : (data.optimized_execution.error || "Failed");
    } else {
      execGrid.classList.add("hidden");
    }
    showToast("Comparison ready!", "success");
  } catch (err) {
    errBanner.textContent = err.message;
    errBanner.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = oldLabel;
  }
}

// --- Event Listeners ---

document.addEventListener("DOMContentLoaded", async () => {
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  document.getElementById("activeProjectSelect").addEventListener("change", async (e) => {
    if (e.target.value) await selectProject(e.target.value);
  });

  document.getElementById("btnNewProject").addEventListener("click", () => {
    document.getElementById("modalNewProject").classList.remove("hidden");
  });
  document.getElementById("btnCancelNewProj").addEventListener("click", () => {
    document.getElementById("modalNewProject").classList.add("hidden");
  });
  document.getElementById("btnConfirmNewProj").addEventListener("click", async () => {
    const name = document.getElementById("newProjName").value.trim();
    const desc = document.getElementById("newProjDesc").value.trim();
    if (!name) {
      showToast("Project name is required", "error");
      return;
    }
    try {
      await api("/api/projects", {
        method: "POST",
        body: JSON.stringify({ name, description: desc }),
      });
      document.getElementById("modalNewProject").classList.add("hidden");
      document.getElementById("newProjName").value = "";
      document.getElementById("newProjDesc").value = "";
      showToast(`Created project "${name}"`, "success");
      await loadProjects();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("btnSeedDemo").addEventListener("click", async () => {
    try {
      const data = await api("/api/demo/seed", { method: "POST" });
      showToast(`Loaded demo project "${data.project.name}" (${data.seeded_categories} context categories)!`, "success");
      await loadProjects();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("btnRefreshAnalytics").addEventListener("click", loadAnalytics);
  document.getElementById("wbTaskType").addEventListener("change", () => {
    state.excludedCategories.clear();
    refreshRelevanceMatrix();
  });
  document.getElementById("btnToggleCtxAll").addEventListener("click", () => {
    state.excludedCategories.clear();
    refreshRelevanceMatrix();
  });
  document.getElementById("btnToggleCtxNone").addEventListener("click", () => {
    state.expectedCategories.forEach((c) => state.excludedCategories.add(c));
    refreshRelevanceMatrix();
  });
  document.getElementById("btnGeneratePrompt").addEventListener("click", generatePrompt);
  document.getElementById("btnRefineGemini").addEventListener("click", refineWithGemini);
  document.getElementById("btnReEvaluate").addEventListener("click", reEvaluatePrompt);
  document.getElementById("btnSaveVersion").addEventListener("click", savePromptVersion);

  document.getElementById("btnCopyPrompt").addEventListener("click", async () => {
    const text = document.getElementById("wbPromptOutput").value;
    try {
      await navigator.clipboard.writeText(text);
      showToast("Copied prompt to clipboard!", "success");
    } catch (_) {
      showToast("Clipboard copy failed in this browser context", "error");
    }
  });

  document.querySelectorAll(".export-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.currentPromptId) return;
      window.location.href = `/api/prompts/${state.currentPromptId}/export?format=${btn.dataset.fmt}`;
    });
  });

  document.getElementById("btnRagIndex").addEventListener("click", indexRagPath);
  document.getElementById("btnRagQuery").addEventListener("click", queryRagIndex);
  document.getElementById("btnClearRag").addEventListener("click", async () => {
    if (!state.activeProjectId) return;
    await api(`/api/rag/${state.activeProjectId}`, { method: "DELETE" });
    document.getElementById("ragQueryResults").innerHTML = `<p class="empty-state">RAG index cleared.</p>`;
    showToast("Cleared RAG index for active project", "info");
  });

  document.getElementById("btnRefreshHistory").addEventListener("click", loadHistory);
  document.getElementById("btnRunDiff").addEventListener("click", runVersionDiff);

  document.getElementById("btnDetectTask").addEventListener("click", detectTaskStage);
  document.getElementById("btnRecommendTechniques").addEventListener("click", recommendTechniques);
  document.getElementById("techFewShotCheck").addEventListener("change", (e) => {
    document.getElementById("wbFewShotBox").classList.toggle("hidden", !e.target.checked);
    if (e.target.checked && document.querySelectorAll(".fewshot-item").length === 0) {
      addFewShotRow();
    }
  });
  document.getElementById("btnAddFewShot").addEventListener("click", () => addFewShotRow());

  document.getElementById("btnOpenPlayground").addEventListener("click", () => {
    document.getElementById("pgPromptInput").value = document.getElementById("wbPromptOutput").value;
    switchTab("playground");
  });
  document.getElementById("btnOpenCompare").addEventListener("click", () => {
    document.getElementById("cmpOriginalPrompt").value = document.getElementById("wbDescription").value.trim();
    document.getElementById("cmpOptimizedPrompt").value = document.getElementById("wbPromptOutput").value;
    switchTab("compare");
  });

  document.getElementById("btnExecutePlayground").addEventListener("click", executePlayground);
  document.getElementById("btnCopyPgResponse").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(document.getElementById("pgResponseOutput").textContent);
      showToast("Copied response!", "success");
    } catch (_) {}
  });
  document.getElementById("btnCompareScoresOnly").addEventListener("click", () => runComparison(false));
  document.getElementById("btnCompareExecuteBoth").addEventListener("click", () => runComparison(true));

  document.getElementById("btnOptimizeCandidates").addEventListener("click", optimizeCandidates);
  document.getElementById("btnAddCriterion").addEventListener("click", () => addCriterionRow());
  document.getElementById("btnRunPromptTests").addEventListener("click", runPromptUnitTests);
  document.getElementById("btnRunClosedLoop").addEventListener("click", runClosedLoop);
  document.getElementById("btnRunBenchmark").addEventListener("click", runBenchmark);

  // Seed default criteria in Playground
  addCriterionRow("JWT usage", "required_terms", "jwt, token", true);
  addCriterionRow("No plaintext passwords", "prohibited_terms", "plaintext password", true);
  addCriterionRow("Valid Python syntax", "python_syntax", "", false);

  await loadHealth();
  await loadProjects();
});

// --- Validation, Multi-Candidate, Unit Testing, Closed-Loop & Benchmark ---

let lastCandidateMap = {};

async function validateCurrentPrompt(promptText) {
  if (!state.activeProjectId || !promptText) return;
  try {
    const res = await api("/api/prompts/validate", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        task_type: document.getElementById("wbTaskType").value,
        task_description: document.getElementById("wbDescription").value.trim() || "Task",
        prompt_content: promptText,
        supplementary_input: document.getElementById("wbSupplementary").value,
      }),
    });
    const v = res.validation;
    const card = document.getElementById("wbValidationCard");
    const badge = document.getElementById("wbValidationBadge");
    const body = document.getElementById("wbValidationBody");
    card.classList.remove("hidden");

    if (!v.is_eligible) {
      badge.className = "badge badge-warn";
      badge.textContent = `Rejected (${v.failed_count} mandatory failed)`;
    } else if (v.needs_user_review) {
      badge.className = "badge badge-neutral";
      badge.textContent = `Review (${v.unknown_count} unknown) | ${v.preservation_score}%`;
    } else {
      badge.className = "badge badge-ok";
      badge.textContent = `Eligible | ${v.preservation_score}%`;
    }

    body.innerHTML = `
      <table class="versions-table">
        <thead><tr><th>Requirement</th><th>Category</th><th>Status</th><th>Evidence</th></tr></thead>
        <tbody>
          ${v.checks
            .map(
              (c) => `
            <tr>
              <td>${escapeHtml(c.requirement)}</td>
              <td>${escapeHtml(c.category)}</td>
              <td><span class="badge ${c.status === "pass" ? "badge-ok" : c.status === "fail" ? "badge-warn" : "badge-neutral"}">${escapeHtml(c.status.toUpperCase())}</span></td>
              <td>${escapeHtml(c.evidence)}</td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;
  } catch (_) {}
}

async function optimizeCandidates() {
  if (!state.activeProjectId) {
    showToast("Select a project first.", "error");
    return;
  }
  const desc = document.getElementById("wbDescription").value.trim();
  if (!desc) {
    showToast("Enter a task description first.", "error");
    return;
  }
  const btn = document.getElementById("btnOptimizeCandidates");
  btn.disabled = true;
  btn.textContent = "Optimizing...";

  try {
    const includedCategories = state.expectedCategories.filter((c) => !state.excludedCategories.has(c));
    const data = await api("/api/prompts/optimize-candidates", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        task_type: document.getElementById("wbTaskType").value,
        task_description: desc,
        supplementary_input: document.getElementById("wbSupplementary").value,
        use_rag: document.getElementById("wbUseRag").checked,
        rag_limit: parseInt(document.getElementById("wbRagLimit").value || "3", 10),
        token_budget: parseInt(document.getElementById("wbTokenBudget").value || "900", 10),
        included_categories: includedCategories,
        few_shot_examples: getFewShotExamples(),
      }),
    });

    const opt = data.optimization;
    const ctxOpt = data.context_optimization;
    lastCandidateMap = {};
    opt.candidates.forEach((c) => {
      lastCandidateMap[c.candidate_id] = c;
    });

    const selected = lastCandidateMap[opt.selected_candidate_id];
    if (selected) {
      document.getElementById("wbPromptOutput").value = selected.prompt_content;
      document.getElementById("wbMethodBadge").textContent = `Selected: ${selected.label}`;
      renderEvaluation(selected.evaluation);
      await validateCurrentPrompt(selected.prompt_content);
      setWorkbenchButtonsEnabled(true, false);
    }

    const candCard = document.getElementById("wbCandidatesCard");
    candCard.classList.remove("hidden");
    document.getElementById("wbCandidateExplanation").textContent =
      `${opt.selection_explanation} ${opt.disclaimer}`;

    document.getElementById("wbCandidatesList").innerHTML = opt.candidates
      .map((c) => {
        const isSel = c.candidate_id === opt.selected_candidate_id;
        return `
          <div class="candidate-card ${isSel ? "selected-cand" : ""}">
            <div class="rag-hit-meta">
              <span>${escapeHtml(c.label)} ${isSel ? "[SELECTED]" : ""} ${!c.is_eligible ? "[REJECTED]" : ""}</span>
              <span>F=${c.scores.fitness_f} | ~${c.estimated_tokens} tokens</span>
            </div>
            <div class="subtitle">
              Q=${c.scores.quality_q} | R=${c.scores.requirement_r} | C=${c.scores.context_c} | E=${c.scores.efficiency_e}
              — ${escapeHtml(c.selection_reason)}
            </div>
            <div class="ctx-card-actions">
              <button type="button" class="btn btn-secondary btn-sm" onclick="loadCandidateDraft('${c.candidate_id}')">Load Into Editor</button>
            </div>
          </div>
        `;
      })
      .join("");

    // Render Context Budget Inspector
    const ragCard = document.getElementById("wbRagHitsCard");
    ragCard.classList.remove("hidden");
    document.getElementById("wbTokenReductionBadge").textContent =
      `${ctxOpt.optimized_tokens}/${ctxOpt.full_context_tokens} tokens (${ctxOpt.token_reduction_pct}% reduced)`;
    document.getElementById("wbRagNotices").textContent =
      `${ctxOpt.score_disclaimer} ${ctxOpt.untrusted_data_notice}`;

    const incHtml = (ctxOpt.included_items || [])
      .map((i) => `<div class="rag-hit-card"><div class="rag-hit-meta"><span>[INCLUDED] ${escapeHtml(i.source)}</span><span>${i.tokens} tok | rank=${i.ranking_score}</span></div><div class="subtitle">${escapeHtml(i.preview)}...</div></div>`)
      .join("");
    const excHtml = (ctxOpt.excluded_items || [])
      .map((i) => `<div class="rag-hit-card"><div class="rag-hit-meta"><span>[EXCLUDED: ${escapeHtml(i.reason)}] ${escapeHtml(i.source)}</span><span>${i.tokens} tok</span></div></div>`)
      .join("");
    document.getElementById("wbRagHitsList").innerHTML = incHtml + excHtml || `<p class="empty-state">No context items.</p>`;

    showToast("Evaluated 3 prompt candidates!", "success");
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Optimize 3 Candidates";
  }
}

window.loadCandidateDraft = async (cid) => {
  const c = lastCandidateMap[cid];
  if (!c) return;
  document.getElementById("wbPromptOutput").value = c.prompt_content;
  document.getElementById("wbMethodBadge").textContent = c.label;
  renderEvaluation(c.evaluation);
  await validateCurrentPrompt(c.prompt_content);
};

function addCriterionRow(name = "", vType = "required_terms", target = "", mandatory = true) {
  const list = document.getElementById("pgCriteriaList");
  const row = document.createElement("div");
  row.className = "criteria-row";
  row.innerHTML = `
    <input type="text" class="text-input cr-name" placeholder="Criterion name" value="${escapeHtml(name)}" />
    <select class="select-input cr-type">
      <option value="required_terms" ${vType === "required_terms" ? "selected" : ""}>required_terms</option>
      <option value="prohibited_terms" ${vType === "prohibited_terms" ? "selected" : ""}>prohibited_terms</option>
      <option value="regex" ${vType === "regex" ? "selected" : ""}>regex</option>
      <option value="required_sections" ${vType === "required_sections" ? "selected" : ""}>required_sections</option>
      <option value="json_valid" ${vType === "json_valid" ? "selected" : ""}>json_valid</option>
      <option value="json_schema" ${vType === "json_schema" ? "selected" : ""}>json_schema</option>
      <option value="python_syntax" ${vType === "python_syntax" ? "selected" : ""}>python_syntax</option>
      <option value="llm_semantic" ${vType === "llm_semantic" ? "selected" : ""}>llm_semantic</option>
    </select>
    <input type="text" class="text-input cr-target" placeholder="Comma-separated terms, regex, or JSON keys" value="${escapeHtml(target)}" />
    <label class="checkbox-label"><input type="checkbox" class="cr-mandatory" ${mandatory ? "checked" : ""} /><span>Mand.</span></label>
    <button type="button" class="btn btn-secondary btn-sm" onclick="this.parentElement.remove()">X</button>
  `;
  list.appendChild(row);
}

function getCriteriaFromUI() {
  return Array.from(document.querySelectorAll(".criteria-row"))
    .map((r) => ({
      name: r.querySelector(".cr-name").value.trim() || "Criterion",
      validator_type: r.querySelector(".cr-type").value,
      target: r.querySelector(".cr-target").value.trim(),
      mandatory: r.querySelector(".cr-mandatory").checked,
    }))
    .filter((c) => c.name);
}

async function runPromptUnitTests() {
  const respText = document.getElementById("pgResponseOutput").textContent;
  const criteria = getCriteriaFromUI();
  if (!criteria.length) {
    showToast("Add at least one acceptance criterion.", "error");
    return;
  }
  const hasSemantic = criteria.some((c) => c.validator_type === "llm_semantic");
  const data = await api("/api/playground/test", {
    method: "POST",
    body: JSON.stringify({ response_text: respText, criteria, use_llm_semantic: hasSemantic }),
  });
  const tr = data.test_result;
  const box = document.getElementById("pgTestResultsBox");
  box.classList.remove("hidden");
  box.innerHTML = `
    <div class="result-banner">
      Satisfaction: <strong>${tr.satisfaction_rate}%</strong> (${tr.passed} pass / ${tr.failed} fail / ${tr.unverifiable} unverifiable)
      — ${escapeHtml(tr.structural_vs_semantic_note)}
    </div>
    <table class="versions-table">
      <thead><tr><th>Criterion</th><th>Kind</th><th>Status</th><th>Evidence</th></tr></thead>
      <tbody>
        ${tr.results
          .map(
            (r) => `
          <tr>
            <td>${escapeHtml(r.name)}</td>
            <td>${escapeHtml(r.check_kind)}</td>
            <td><span class="badge ${r.status === "pass" ? "badge-ok" : r.status === "fail" ? "badge-warn" : "badge-neutral"}">${escapeHtml(r.status.toUpperCase())}</span></td>
            <td>${escapeHtml(r.evidence)}</td>
          </tr>
        `
          )
          .join("")}
      </tbody>
    </table>
  `;
}

async function runClosedLoop() {
  if (!state.activeProjectId) {
    showToast("Select a project first.", "error");
    return;
  }
  const initialPrompt = document.getElementById("pgPromptInput").value.trim();
  const confirmSend = document.getElementById("pgConfirmSend").checked;
  const errBanner = document.getElementById("pgErrorBanner");
  errBanner.classList.add("hidden");

  if (!initialPrompt) {
    showToast("Enter a prompt in Playground first.", "error");
    return;
  }
  if (!confirmSend) {
    errBanner.textContent = "Please check the authorization box before running closed-loop optimization.";
    errBanner.classList.remove("hidden");
    return;
  }

  const btn = document.getElementById("btnRunClosedLoop");
  btn.disabled = true;
  btn.textContent = "Running Loop...";
  try {
    const data = await api("/api/prompts/closed-loop", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        title: document.getElementById("wbTitle").value.trim() || "Closed-Loop Optimization",
        task_type: document.getElementById("wbTaskType").value,
        task_description: document.getElementById("wbDescription").value.trim() || initialPrompt.slice(0, 120),
        initial_prompt: initialPrompt,
        criteria: getCriteriaFromUI(),
        max_iterations: 2,
        confirm_send: true,
        save_versions: true,
      }),
    });
    const cl = data.closed_loop;
    document.getElementById("pgClosedLoopCard").classList.remove("hidden");
    document.getElementById("pgClosedLoopStopBadge").textContent = `Best: Iter ${cl.best_iteration} | ${cl.total_api_calls} API calls`;
    document.getElementById("pgClosedLoopNote").textContent = `${cl.stop_reason} — ${cl.process_note}`;
    document.getElementById("pgClosedLoopTimeline").innerHTML = cl.iterations
      .map(
        (it) => `
        <div class="rag-hit-card">
          <div class="rag-hit-meta">
            <span>Iteration ${it.iteration} ${it.version_number ? `(Saved v${it.version_number})` : ""}</span>
            <span>Q=${it.quality_evaluation.overall_score} | Tests=${it.test_result.satisfaction_rate}% (${it.test_result.passed}/${it.test_result.total})</span>
          </div>
          <div class="subtitle">${it.refinement_feedback.length ? "Failures fed back: " + escapeHtml(it.refinement_feedback.join("; ")) : "No failed criteria."}</div>
        </div>
      `
      )
      .join("");
    document.getElementById("pgPromptInput").value = cl.best_prompt_content;
    showToast("Closed-loop optimization finished!", "success");
  } catch (err) {
    errBanner.textContent = err.message;
    errBanner.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "Closed-Loop Improve (Max 2 Iter)";
  }
}

async function runBenchmark() {
  if (!state.activeProjectId) {
    showToast("Select or load a demo project first.", "error");
    return;
  }
  const split = document.getElementById("bmSplitSelect").value;
  const executeLive = document.getElementById("bmExecuteLive").checked;
  const confirmSend = document.getElementById("bmConfirmSend").checked;
  const errBanner = document.getElementById("bmErrorBanner");
  errBanner.classList.add("hidden");

  if (executeLive && !confirmSend) {
    errBanner.textContent = "Please check 'Confirm external API calls' for live Gemini benchmarking.";
    errBanner.classList.remove("hidden");
    return;
  }

  const btn = document.getElementById("btnRunBenchmark");
  btn.disabled = true;
  btn.textContent = "Running...";
  try {
    const data = await api("/api/benchmark/run", {
      method: "POST",
      body: JSON.stringify({
        project_id: state.activeProjectId,
        split,
        execute_live: executeLive,
        confirm_send: confirmSend,
      }),
    });
    const bm = data.benchmark;
    document.getElementById("bmResultsArea").classList.remove("hidden");
    document.getElementById("bmSummaryTable").innerHTML = `
      <table class="versions-table">
        <thead>
          <tr>
            <th>Strategy</th><th>Tasks</th><th>Req. Pres.</th><th>Format Comp.</th>
            <th>Struct. Q</th><th>Accept. Rate</th><th>Avg In Tok</th><th>API Calls</th><th>Latency</th>
          </tr>
        </thead>
        <tbody>
          ${bm.summary
            .map(
              (s) => `
            <tr>
              <td><strong>${escapeHtml(s.strategy)}</strong></td>
              <td>${s.tasks_evaluated}</td>
              <td>${s.avg_requirement_preservation}%</td>
              <td>${s.avg_output_format_compliance}%</td>
              <td>${s.avg_structural_quality}</td>
              <td>${s.avg_acceptance_satisfaction !== null ? s.avg_acceptance_satisfaction + "%" : "N/A (offline)"}</td>
              <td>${s.avg_input_tokens}</td>
              <td>${s.total_api_calls}</td>
              <td>${s.avg_latency_ms} ms</td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;
    document.getElementById("bmChartList").innerHTML = bm.summary
      .map(
        (s) => `
        <div class="chart-row">
          <span>${escapeHtml(s.strategy)}</span>
          <div class="progress-bar"><div class="progress-fill" style="width:${s.avg_requirement_preservation}%"></div></div>
          <strong>${s.avg_requirement_preservation}% / Q=${s.avg_structural_quality}</strong>
        </div>
      `
      )
      .join("");
    showToast(`Benchmark complete (${bm.total_tasks} tasks)`, "success");
  } catch (err) {
    errBanner.textContent = err.message;
    errBanner.classList.remove("hidden");
  } finally {
    btn.disabled = false;
    btn.textContent = "Run Benchmark";
  }
}
