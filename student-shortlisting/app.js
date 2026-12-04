(() => {
  "use strict";

  const initialRows = [
    ["STU-1042", 91, 88, 94, 86], ["STU-1078", 84, 96, 81, 90], ["STU-1125", 93, 79, 88, 84],
    ["STU-1161", 77, 89, 96, 81], ["STU-1193", 88, 83, 75, 95], ["STU-1218", 81, 86, 87, 79],
    ["STU-1264", 72, 92, 83, 76], ["STU-1307", 90, 73, 79, 82], ["STU-1349", 85, 80, 91, 72],
    ["STU-1390", 78, 84, 76, 88], ["STU-1432", 69, 91, 88, 74], ["STU-1498", 87, 76, 82, 80],
    ["STU-1531", 75, 79, 92, 83], ["STU-1586", 83, 87, 70, 78], ["STU-1620", 71, 74, 85, 91],
    ["STU-1674", 89, 82, 73, 77], ["STU-1729", 80, 70, 90, 85], ["STU-1783", 76, 88, 79, 80],
    ["STU-1837", 94, 77, 84, 69], ["STU-1895", 68, 85, 80, 87], ["STU-1941", 86, 89, 77, 73],
    ["STU-2013", 73, 81, 86, 78], ["STU-2077", 82, 75, 89, 84], ["STU-2140", 79, 93, 72, 81]
  ];
  const protectedWords = /(^|_)(age|gender|sex|race|ethnicity|caste|religion|disability|nationality|marital|pregnancy|sexual_orientation|socioeconomic|first_generation|income|address|postal_code|postalcode|zip_code|first_name|last_name|photo|name|birth|citizenship|passport|health|medical|phone|email|parent_education)(_|$)/i;
  const idWords = /(^|_)(id|student_id|applicant_id|candidate_id|student_number|application_number|student_no|reference|record)(_|$)/i;
  const labels = { academics: "Academic record", aptitude: "Aptitude assessment", portfolio: "Project portfolio", interview: "Structured interview" };
  const els = Object.fromEntries(["rubric-list", "weight-total", "cutoff", "cutoff-output", "shortlist-size", "stat-total", "stat-shortlisted", "stat-criteria", "stat-status", "result-count", "summary-text", "candidate-rows", "empty-state", "footer-count", "detail-panel", "detail-title", "detail-content", "toast", "csv-file", "ai-insight"].map(id => [id, document.getElementById(id)]));

  function makeDemo() {
    return initialRows.map(row => ({ id: row[0], values: { academics: row[1], aptitude: row[2], portfolio: row[3], interview: row[4] } }));
  }
  let applicants = makeDemo();
  let criteria = ["academics", "aptitude", "portfolio", "interview"];
  let weights = { academics: 30, aptitude: 25, portfolio: 25, interview: 20 };
  let selectedId = null;
  let lastShortlist = [];
  let aiResult = null;
  let toastTimer;

  function pretty(key) {
    if (labels[key]) return labels[key];
    return key.replace(/[_-]+/g, " ").replace(/\b\w/g, c => c.toUpperCase());
  }
  function showToast(message) {
    els.toast.textContent = message;
    els.toast.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => els.toast.classList.remove("show"), 3200);
  }
  function setRangeFill(input) {
    const min = Number(input.min || 0), max = Number(input.max || 100);
    const pct = ((Number(input.value) - min) / (max - min)) * 100;
    input.style.setProperty("--fill", `${pct}%`);
  }
  function distributeWeight(key, value) {
    const next = Math.max(0, Math.min(100, Math.round(value)));
    const others = criteria.filter(item => item !== key);
    const oldValues = others.map(item => weights[item] || 0);
    const oldTotal = oldValues.reduce((sum, item) => sum + item, 0);
    weights[key] = next;
    const remaining = 100 - next;
    let assigned = 0;
    others.forEach((item, index) => {
      const share = index === others.length - 1 ? remaining - assigned
        : Math.round(remaining * ((oldTotal ? oldValues[index] : 1) / (oldTotal || others.length)));
      weights[item] = share;
      assigned += share;
    });
  }
  function renderWeights() {
    els["rubric-list"].innerHTML = "";
    criteria.forEach(key => {
      const wrap = document.createElement("div");
      wrap.className = "rubric-item";
      const top = document.createElement("div");
      top.className = "rubric-item-top";
      const label = document.createElement("label");
      label.htmlFor = `weight-${key}`;
      label.textContent = pretty(key);
      const value = document.createElement("output");
      value.className = "weight-value";
      value.textContent = `${weights[key] || 0}%`;
      top.append(label, value);
      const slider = document.createElement("input");
      slider.className = "range";
      slider.type = "range";
      slider.min = "0";
      slider.max = "100";
      slider.value = String(weights[key] || 0);
      slider.id = `weight-${key}`;
      slider.setAttribute("aria-label", `${pretty(key)} weight`);
      slider.disabled = criteria.length === 1;
      setRangeFill(slider);
      slider.addEventListener("input", () => {
        distributeWeight(key, Number(slider.value));
        aiResult = null;
        renderWeights();
        render();
      });
      wrap.append(top, slider);
      els["rubric-list"].append(wrap);
    });
    els["weight-total"].textContent = `${Object.values(weights).reduce((a, b) => a + b, 0)}%`;
    els["stat-criteria"].textContent = String(criteria.length);
  }

  function scoreApplicant(applicant) {
    const missing = criteria.filter(key => !Number.isFinite(applicant.values[key]));
    if (missing.length) return { score: null, missing, contributions: [] };
    const contributions = criteria.map(key => ({ key, value: applicant.values[key], weight: weights[key], contribution: applicant.values[key] * weights[key] / 100 }));
    return { score: contributions.reduce((sum, item) => sum + item.contribution, 0), missing: [], contributions };
  }
  function topEvidence(scored) {
    return [...scored.contributions].sort((a, b) => b.value - a.value)[0];
  }
  function render() {
    renderWeights();
    const scored = applicants.map(applicant => ({ ...applicant, ...scoreApplicant(applicant) }));
    const cutoff = Number(els.cutoff.value);
    const size = Math.max(1, Math.min(100, Number(els["shortlist-size"].value) || 1));
    const eligible = scored.filter(item => item.score !== null).sort((a, b) => b.score - a.score);
    const localShortlist = eligible.filter(item => item.score >= cutoff).slice(0, size);
    let shortlist = localShortlist;
    if (aiResult) {
      const byId = new Map(eligible.map(item => [item.id, item]));
      shortlist = aiResult.shortlist.map(entry => {
        const applicant = byId.get(entry.id);
        return applicant ? { ...applicant, aiReason: entry.reason } : null;
      }).filter(Boolean);
    }
    lastShortlist = shortlist;
    const incomplete = scored.filter(item => item.missing.length).length;

    els["stat-total"].textContent = String(applicants.length);
    els["stat-shortlisted"].textContent = String(shortlist.length);
    els["stat-status"].textContent = incomplete ? `${incomplete} REVIEW` : "READY";
    els["stat-status"].style.color = incomplete ? "var(--amber)" : "var(--mint)";
    els["result-count"].textContent = `${shortlist.length} ${aiResult ? "AI ranked" : "ranked"}`;
    els["footer-count"].textContent = `Showing ${shortlist.length} of ${applicants.length} students`;
    els["summary-text"].textContent = aiResult
      ? `AI ranked ${shortlist.length} eligible candidates using your rubric. The weighted score remains visible; review evidence before deciding.`
      : incomplete
      ? `${shortlist.length} students meet the rubric. ${incomplete} incomplete record${incomplete === 1 ? "" : "s"} ${incomplete === 1 ? "is" : "are"} held for review; missing evidence is not scored as zero.`
      : `${shortlist.length} students are ranked against the current rubric. Open a row to inspect the exact contribution of each criterion.`;
    els["ai-insight"].hidden = !aiResult;
    if (aiResult) {
      els["ai-insight"].innerHTML = `<strong>✦ AI cohort pattern · ${escapeHtml(aiResult.model || "OpenRouter")}</strong>${escapeHtml(aiResult.pattern_summary || "Ranked against the selected rubric.")}`;
    }
    const aiState = document.getElementById("ai-state");
    const optedIn = document.getElementById("ai-consent").checked;
    aiState.textContent = aiResult ? "AI RESULT" : (optedIn ? "AI OPT-IN" : "AI OFF");
    aiState.classList.toggle("on", Boolean(aiResult || optedIn));
    els["candidate-rows"].innerHTML = "";
    els["empty-state"].hidden = shortlist.length > 0;
    shortlist.forEach((item, index) => {
      const evidence = topEvidence(item);
      const explanation = item.aiReason || `${pretty(evidence.key)} · ${evidence.value}`;
      const row = document.createElement("tr");
      row.className = "candidate-row";
      row.tabIndex = 0;
      row.setAttribute("role", "button");
      row.setAttribute("aria-label", `Rank ${index + 1}, ${item.id}, score ${item.score.toFixed(1)}. Open score details.`);
      row.innerHTML = `<td><span class="rank-number ${index < 3 ? "top-rank" : ""}">#${String(index + 1).padStart(2, "0")}</span></td>
        <td><span class="student-id">${escapeHtml(item.id)}</span></td>
        <td><div class="score-cell"><span class="score-number">${item.score.toFixed(1)}</span><span class="score-track"><span class="score-fill" style="display:block;width:${Math.max(0, Math.min(100, item.score))}%"></span></span></div></td>
        <td><span class="evidence"><i class="evidence-mark"></i>${escapeHtml(explanation)}</span></td>
        <td><span class="review-tag">REVIEW</span></td><td><span class="row-open" aria-hidden="true">›</span></td>`;
      row.addEventListener("click", () => showDetails(item));
      row.addEventListener("keydown", event => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); showDetails(item); } });
      els["candidate-rows"].append(row);
    });
    if (selectedId && shortlist.some(item => item.id === selectedId)) {
      showDetails(shortlist.find(item => item.id === selectedId), false);
    } else {
      els["detail-panel"].hidden = true;
    }
    setRangeFill(els.cutoff);
    els["cutoff-output"].textContent = String(cutoff);
  }
  function escapeHtml(value) {
    return String(value).replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]));
  }
  function showDetails(item, scroll = true) {
    selectedId = item.id;
    els["detail-title"].textContent = `${item.id} · ${item.score.toFixed(1)} / 100`;
    const ordered = [...item.contributions].sort((a, b) => b.contribution - a.contribution);
    els["detail-content"].innerHTML = `<div class="detail-grid">${ordered.map(part => `<div class="detail-metric"><div class="detail-metric-top"><span>${escapeHtml(pretty(part.key))} <small>(${part.weight}%)</small></span><b>${part.value}</b></div><div class="detail-bar"><span style="width:${Math.max(0, Math.min(100, part.value))}%"></span></div><div class="detail-contribution">Weighted contribution: ${part.contribution.toFixed(1)} points</div></div>`).join("")}</div><p class="detail-note">This transparent score applies the same configured weights to every complete record. It is a prioritization aid for reviewers, not an admission decision or a measure of a student's worth.</p>`;
    els["detail-panel"].hidden = false;
    if (scroll) els["detail-panel"].scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function parseCsv(text) {
    const rows = [];
    let row = [], cell = "", quoted = false;
    for (let i = 0; i < text.length; i++) {
      const char = text[i];
      if (char === '"' && quoted && text[i + 1] === '"') { cell += '"'; i++; }
      else if (char === '"') quoted = !quoted;
      else if (char === "," && !quoted) { row.push(cell.trim()); cell = ""; }
      else if ((char === "\n" || char === "\r") && !quoted) {
        if (char === "\r" && text[i + 1] === "\n") i++;
        row.push(cell.trim());
        if (row.some(value => value !== "")) rows.push(row);
        row = []; cell = "";
      } else cell += char;
    }
    row.push(cell.trim());
    if (row.some(value => value !== "")) rows.push(row);
    if (rows.length < 2) throw new Error("CSV needs a header row and at least one student record.");
    const headers = rows[0].map(value => value.toLowerCase().trim().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, ""));
    const idIndex = headers.findIndex(value => idWords.test(value));
    const safeCriteria = headers.map((key, index) => ({ key, index })).filter(({ key }) => key && !protectedWords.test(key) && !idWords.test(key));
    const numericCriteria = safeCriteria.filter(({ index }) => {
      const values = rows.slice(1).map(record => record[index]).filter(value => value !== "");
      return values.length > 0 && values.every(value => Number.isFinite(Number(value)) && Number(value) >= 0 && Number(value) <= 100);
    });
    if (!numericCriteria.length) throw new Error("No eligible numeric rubric columns found. Add score columns from 0 to 100.");
    const imported = rows.slice(1).map((record, index) => {
      const values = {};
      numericCriteria.forEach(({ key, index: col }) => values[key] = record[col] === "" || record[col] === undefined ? null : Number(record[col]));
      return { id: (idIndex >= 0 ? record[idIndex] : "") || `STU-${String(index + 1).padStart(4, "0")}`, values };
    });
    const identifiers = imported.map(item => item.id);
    if (new Set(identifiers).size !== identifiers.length) throw new Error("Student identifiers must be unique. Use anonymized IDs for imports.");
    return { applicants: imported, criteria: numericCriteria.map(item => item.key), excluded: headers.filter(key => protectedWords.test(key)) };
  }
  async function importFile(file) {
    try {
      const parsed = parseCsv(await file.text());
      applicants = parsed.applicants;
      criteria = parsed.criteria;
      weights = Object.fromEntries(criteria.map(key => [key, Math.floor(100 / criteria.length)]));
      if (criteria.length) weights[criteria[0]] += 100 - Object.values(weights).reduce((a, b) => a + b, 0);
      selectedId = null;
      aiResult = null;
      document.getElementById("ai-consent").checked = false;
      render();
      showToast(`Loaded ${applicants.length} rows. ${parsed.excluded.length ? `${parsed.excluded.length} protected field(s) were ignored.` : "Protected fields are excluded from scoring."}`);
    } catch (error) { showToast(error.message || "Could not read this CSV."); }
    els["csv-file"].value = "";
  }
  function exportShortlist() {
    if (!lastShortlist.length) { showToast("There are no shortlisted students to export."); return; }
    const header = ["rank", "student_id", "weighted_score", ...(aiResult ? ["ai_reason"] : []), ...criteria.map(pretty)];
    const lines = [header, ...lastShortlist.map((item, index) => [index + 1, item.id, item.score.toFixed(2), ...(aiResult ? [item.aiReason || ""] : []), ...criteria.map(key => item.values[key])])];
    const csv = lines.map(row => row.map(value => `"${String(value).replace(/"/g, '""')}"`).join(",")).join("\r\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    link.download = "meritlens-shortlist.csv";
    link.click();
    URL.revokeObjectURL(link.href);
    showToast("Shortlist exported.");
  }

  async function runAiShortlist() {
    if (!document.getElementById("ai-consent").checked) {
      showToast("Opt in first. Only anonymized aliases and numeric scores go to OpenRouter.");
      return;
    }
    const eligible = applicants.map(applicant => ({ ...applicant, ...scoreApplicant(applicant) }))
      .filter(item => item.score !== null && item.score >= Number(els.cutoff.value));
    if (!eligible.length) { showToast("No complete records meet this score threshold."); return; }
    const button = document.getElementById("ai-shortlist");
    button.disabled = true;
    button.textContent = "Analyzing…";
    try {
      const response = await fetch("/api/shortlist", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          criteria: criteria.map(key => ({ key, label: pretty(key), weight: weights[key] || 0 })),
          minimum_score: Number(els.cutoff.value),
          shortlist_size: Math.max(1, Math.min(50, Number(els["shortlist-size"].value) || 1)),
          candidates: eligible.map(item => ({ id: item.id, values: Object.fromEntries(criteria.map(key => [key, item.values[key]])) }))
        })
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "AI shortlist request failed.");
      aiResult = result;
      render();
      showToast(`AI ranked ${result.shortlist.length} candidates. The rubric score remains visible.`);
    } catch (error) {
      aiResult = null;
      render();
      showToast(error.message.includes("Failed to fetch") ? "Start the local Python server, then try again." : error.message);
    } finally {
      button.disabled = false;
      button.innerHTML = "✦ AI shortlist";
    }
  }

  els.cutoff.addEventListener("input", () => { aiResult = null; render(); });
  els["shortlist-size"].addEventListener("input", () => { aiResult = null; render(); });
  document.getElementById("shortlist-minus").addEventListener("click", () => { els["shortlist-size"].value = Math.max(1, Number(els["shortlist-size"].value) - 1); aiResult = null; render(); });
  document.getElementById("shortlist-plus").addEventListener("click", () => { els["shortlist-size"].value = Math.min(100, Number(els["shortlist-size"].value) + 1); aiResult = null; render(); });
  els["csv-file"].addEventListener("change", event => { const file = event.target.files && event.target.files[0]; if (file) importFile(file); });
  document.getElementById("reset-demo").addEventListener("click", () => {
    applicants = makeDemo(); criteria = ["academics", "aptitude", "portfolio", "interview"];
    weights = { academics: 30, aptitude: 25, portfolio: 25, interview: 20 };
    els.cutoff.value = "60"; els["shortlist-size"].value = "8"; selectedId = null; aiResult = null; render(); showToast("Demo data restored.");
  });
  document.getElementById("export-csv").addEventListener("click", exportShortlist);
  document.getElementById("ai-shortlist").addEventListener("click", runAiShortlist);
  document.getElementById("ai-consent").addEventListener("change", () => {
    if (!document.getElementById("ai-consent").checked) aiResult = null;
    render();
  });
  document.getElementById("start-review").addEventListener("click", () => document.getElementById("workspace").scrollIntoView({ behavior: "smooth" }));
  document.getElementById("close-detail").addEventListener("click", () => { selectedId = null; els["detail-panel"].hidden = true; });
  render();
})();
