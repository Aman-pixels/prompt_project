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
  document.querySelectorAll(".export-btn").forEach((b) => {
    b.disabled = !isSaved;
  });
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
      }),
    });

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

    // RAG Hits display
    const ragCard = document.getElementById("wbRagHitsCard");
    const ragList = document.getElementById("wbRagHitsList");
    if (data.rag_hits && data.rag_hits.length) {
      ragCard.classList.remove("hidden");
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
      improvements: data.improvements_made,
    };

    document.getElementById("wbMethodBadge").textContent = `Gemini Refined (${data.latency_ms}ms)`;
    document.getElementById("wbMethodBadge").className = "badge badge-ok";
    renderEvaluation(data.evaluation);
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

  await loadHealth();
  await loadProjects();
});
