const el = (id) => document.getElementById(id);

const fmtPct = (v) => (v === null || v === undefined ? "—" : `${v}%`);
const fmtNum = (v) => (v === null || v === undefined ? "—" : v);
const fmtMoney = (v) =>
  (v ?? 0).toLocaleString("ru-RU", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function showError(message) {
  const banner = el("error-banner");
  banner.textContent = message;
  banner.classList.remove("hidden");
}

function hideError() {
  el("error-banner").classList.add("hidden");
}

function showSkipped(outcome) {
  const banner = el("skipped-banner");
  if (!outcome || outcome.skipped.length === 0) {
    banner.classList.add("hidden");
    return;
  }
  el("skipped-summary").textContent =
    `Загружено строк: ${outcome.total_rows}, валидных: ${outcome.valid_rows}, ` +
    `пропущено: ${outcome.skipped.length}`;
  const list = el("skipped-list");
  list.innerHTML = "";
  outcome.skipped.slice(0, 50).forEach((row) => {
    const li = document.createElement("li");
    li.textContent = `строка ${row.row_number}: ${row.reason}`;
    list.appendChild(li);
  });
  if (outcome.skipped.length > 50) {
    const li = document.createElement("li");
    li.textContent = `... и ещё ${outcome.skipped.length - 50}`;
    list.appendChild(li);
  }
  banner.classList.remove("hidden");
}

function setState(hasData) {
  el("empty-state").classList.toggle("hidden", hasData);
  el("data-state").classList.toggle("hidden", !hasData);
  el("funnel-section").classList.toggle("hidden", !hasData);
  el("sources-section").classList.toggle("hidden", !hasData);
  el("timings-section").classList.toggle("hidden", !hasData);
}

function populateManagers(managers, selected) {
  const select = el("filter-manager");
  select.innerHTML = '<option value="">Все</option>';
  managers.forEach((m) => {
    const opt = document.createElement("option");
    opt.value = m;
    opt.textContent = m;
    if (m === selected) opt.selected = true;
    select.appendChild(opt);
  });
}

function renderFunnel(funnel, anomaliesExcluded) {
  const body = el("funnel-body");
  body.innerHTML = "";
  funnel.forEach((stage) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${stage.label}</td>
      <td>${fmtNum(stage.count)}</td>
      <td>${fmtPct(stage.pct_from_previous)}</td>
      <td>${fmtPct(stage.pct_from_start)}</td>
    `;
    body.appendChild(tr);
  });
  const note = el("anomalies-note");
  note.textContent =
    anomaliesExcluded > 0
      ? `Исключено из воронки строк с нарушением порядка этапов: ${anomaliesExcluded}`
      : "";
}

function renderSources(rows) {
  const body = el("sources-body");
  body.innerHTML = "";
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${row.source}</td>
      <td>${row.clients}</td>
      <td>${row.converted}</td>
      <td>${fmtPct(row.conversion_pct)}</td>
      <td>${fmtMoney(row.turnover)}</td>
    `;
    body.appendChild(tr);
  });
}

function renderTimings(rows) {
  const body = el("timings-body");
  body.innerHTML = "";
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${row.from_stage} → ${row.to_stage}</td>
      <td>${fmtNum(row.avg_days)}</td>
      <td>${fmtNum(row.median_days)}</td>
      <td>${row.sample_size}</td>
    `;
    body.appendChild(tr);
  });
}

function currentFilters() {
  const params = new URLSearchParams();
  const from = el("filter-from").value;
  const to = el("filter-to").value;
  const manager = el("filter-manager").value;
  if (from) params.set("date_from", from);
  if (to) params.set("date_to", to);
  if (manager) params.set("manager", manager);
  return params;
}

async function loadReport(keepFilterInputs) {
  const params = keepFilterInputs ? currentFilters() : new URLSearchParams();
  const res = await fetch(`/api/report?${params.toString()}`);
  if (!res.ok) {
    showError("Не удалось получить отчёт с сервера");
    return;
  }
  const data = await res.json();

  setState(data.has_data);
  if (!data.has_data) {
    return;
  }

  const selectedManager = keepFilterInputs ? el("filter-manager").value : "";
  populateManagers(data.managers, selectedManager);

  if (!keepFilterInputs) {
    el("filter-from").min = data.date_from || "";
    el("filter-from").max = data.date_to || "";
    el("filter-to").min = data.date_from || "";
    el("filter-to").max = data.date_to || "";
    el("filter-from").value = "";
    el("filter-to").value = "";
  }

  renderFunnel(data.funnel, data.anomalies_excluded);
  renderSources(data.by_source);
  renderTimings(data.timings);
}

async function handleUpload() {
  const input = el("file-input");
  const file = input.files[0];
  hideError();
  el("skipped-banner").classList.add("hidden");
  if (!file) {
    showError("Сначала выберите CSV-файл");
    return;
  }

  const btn = el("upload-btn");
  btn.disabled = true;
  el("upload-status").textContent = "Загрузка...";

  try {
    const formData = new FormData();
    formData.append("file", file);
    const res = await fetch("/api/upload", { method: "POST", body: formData });
    const data = await res.json();

    if (!res.ok) {
      showError(data.detail || "Не удалось загрузить файл");
      el("upload-status").textContent = "";
      return;
    }

    el("upload-status").textContent = `Готово: ${data.valid_rows} из ${data.total_rows} строк принято`;
    showSkipped(data);
    await loadReport(false);
  } catch (err) {
    showError("Ошибка сети при загрузке файла");
  } finally {
    btn.disabled = false;
  }
}

function init() {
  el("upload-btn").addEventListener("click", handleUpload);
  el("filter-from").addEventListener("change", () => loadReport(true));
  el("filter-to").addEventListener("change", () => loadReport(true));
  el("filter-manager").addEventListener("change", () => loadReport(true));
  el("reset-filters").addEventListener("click", () => {
    el("filter-from").value = "";
    el("filter-to").value = "";
    el("filter-manager").value = "";
    loadReport(true);
  });
  loadReport(false);
}

document.addEventListener("DOMContentLoaded", init);
