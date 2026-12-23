mermaid.initialize({ startOnLoad: false, theme: "dark" });

let lastAnalyzedRepo = null;

async function refreshHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const badge = document.getElementById("statusBadge");
    badge.textContent = `Groq: ${data.groq_configured ? "Connected" : "Demo Mode"} | DB: ${data.storage_backend}`;
  } catch {
    document.getElementById("statusBadge").textContent = "Backend unreachable";
  }
}

async function renderRepoAnalysis(data) {
  lastAnalyzedRepo = data.repo;
  document.getElementById("repoMeta").textContent =
    `${data.repo} (${data.default_branch}) • ${data.total_files} files • ${data.endpoints.length} endpoints`;

  const langBox = document.getElementById("langBadges");
  langBox.innerHTML = Object.entries(data.languages)
    .map(([lang, count]) => `<span class="text-xs px-2.5 py-1 rounded-lg bg-slate-800 border border-slate-700">${lang}: ${count}</span>`)
    .join("");

  const mermaidBox = document.getElementById("mermaidBox");
  mermaidBox.innerHTML = `<pre class="mermaid">${data.mermaid_diagram}</pre>`;
  try {
    await mermaid.run({ nodes: mermaidBox.querySelectorAll(".mermaid") });
  } catch {
    mermaidBox.textContent = data.mermaid_diagram;
  }

  const epBox = document.getElementById("endpointsBox");
  if (!data.endpoints.length) {
    epBox.innerHTML = `<p class="text-slate-400">No REST route decorators detected in scanned files.</p>`;
    return;
  }
  epBox.innerHTML = data.endpoints
    .map(
      (ep) => `
      <div class="p-2.5 rounded-lg bg-slate-900 border border-slate-800 flex items-start justify-between gap-2">
        <div>
          <span class="inline-block px-2 py-0.5 rounded border text-[11px] font-mono method-${ep.method}">${ep.method}</span>
          <span class="ml-2 font-mono text-slate-200">${ep.path}</span>
          <div class="text-[11px] text-slate-400 mt-1">${ep.file_path}:${ep.line} (${ep.handler})</div>
        </div>
        <span class="text-[11px] text-indigo-300 shrink-0">${ep.framework}</span>
      </div>`
    )
    .join("");
}

document.getElementById("sampleRepoBtn").addEventListener("click", async () => {
  const res = await fetch("/api/repo/sample");
  const data = await res.json();
  await renderRepoAnalysis(data);
});

document.getElementById("analyzeRepoBtn").addEventListener("click", async () => {
  const repoUrl = document.getElementById("repoInput").value.trim();
  if (!repoUrl) return;
  const btn = document.getElementById("analyzeRepoBtn");
  btn.textContent = "Analyzing...";
  btn.disabled = true;
  try {
    const res = await fetch("/api/repo/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repo_url: repoUrl }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analysis failed");
    await renderRepoAnalysis(data);
  } catch (err) {
    document.getElementById("repoMeta").textContent = err.message;
  } finally {
    btn.textContent = "Analyze Repo";
    btn.disabled = false;
  }
});

document.getElementById("generateRoadmapBtn").addEventListener("click", async () => {
  const btn = document.getElementById("generateRoadmapBtn");
  btn.textContent = "Generating...";
  btn.disabled = true;
  try {
    const skills = document
      .getElementById("skillsInput")
      .value.split(",")
      .map((s) => s.trim())
      .filter(Boolean);

    const res = await fetch("/api/roadmap/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_role: document.getElementById("roleInput").value.trim(),
        experience_level: document.getElementById("expInput").value,
        weekly_hours: Number(document.getElementById("hoursInput").value || 12),
        current_skills: skills,
        repo_context: lastAnalyzedRepo,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Failed");

    document.getElementById("roadmapMode").textContent = `${data.mode} • ${data.storage_backend}`;
    document.getElementById("roadmapOutput").innerHTML = `
      <p class="text-slate-200 mb-4">${data.summary}</p>
      <div class="mb-5">
        <h3 class="text-xs uppercase tracking-wider text-slate-400 mb-2">Identified Skill Gaps</h3>
        <div class="flex flex-wrap gap-2">
          ${data.skill_gaps.map((g) => `<span class="text-xs px-2.5 py-1 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300">${g}</span>`).join("")}
        </div>
      </div>
      <div class="grid grid-cols-1 md:grid-cols-2 gap-3 mb-5">
        ${data.phases
          .map(
            (p) => `
          <div class="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-2">
            <div class="flex justify-between items-center">
              <span class="font-semibold text-emerald-300 text-sm">${p.phase}</span>
              <span class="text-xs text-slate-400">${p.duration}</span>
            </div>
            <div class="text-xs text-slate-300">Focus: ${p.focus}</div>
            <ul class="list-disc list-inside text-xs text-slate-400 space-y-0.5">
              ${(p.topics || []).map((t) => `<li>${t}</li>`).join("")}
            </ul>
            <div class="text-xs text-indigo-300 pt-1">Milestone: ${p.milestone_project}</div>
          </div>`
          )
          .join("")}
      </div>
      <div class="space-y-2">
        <h3 class="text-xs uppercase tracking-wider text-slate-400">Interview Preparation Questions</h3>
        ${data.interview_questions
          .map(
            (q) => `
          <div class="p-3 rounded-xl bg-slate-950 border border-slate-800">
            <div class="flex justify-between text-xs text-slate-400 mb-1">
              <span>${q.category}</span><span>${q.difficulty}</span>
            </div>
            <div class="text-sm font-medium text-slate-100">${q.question}</div>
            <div class="text-xs text-slate-400 mt-1">Key points: ${q.key_points}</div>
          </div>`
          )
          .join("")}
      </div>`;
  } catch (err) {
    document.getElementById("roadmapOutput").textContent = err.message;
  } finally {
    btn.textContent = "Generate LangGraph Roadmap";
    btn.disabled = false;
  }
});

refreshHealth();
