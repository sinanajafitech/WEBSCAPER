const tableBody = document.getElementById("table-body");
const searchInput = document.getElementById("search");
const filterSource = document.getElementById("filter-source");
const filterCity = document.getElementById("filter-city");
const filterCategory = document.getElementById("filter-category");
const btnExport = document.getElementById("btn-export");
const btnRefresh = document.getElementById("btn-refresh");
const refreshSourceSelect = document.getElementById("refresh-source");
const refreshStatusBox = document.getElementById("refresh-status");

const EDITABLE_COLUMNS = [
  ["name", "name"], ["category", "category"], ["city", "city"],
  ["address", "address"], ["postcode", "postcode"], ["phone", "phone"],
  ["email", "email"], ["website", "website"],
];

function currentFilters() {
  return {
    search: searchInput.value,
    source: filterSource.value,
    city: filterCity.value,
    category: filterCategory.value,
  };
}

function buildQuery(params) {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) qs.set(k, v);
  return qs.toString();
}

async function loadBusinesses() {
  const res = await fetch(`/api/businesses?${buildQuery(currentFilters())}`);
  const data = await res.json();
  renderRows(data.businesses);
  updateStats(data.counts);
}

function updateStats(counts) {
  document.getElementById("stat-total").textContent = counts.total;
  document.getElementById("stat-email").textContent = counts.with_email;
  document.getElementById("stat-phone").textContent = counts.with_phone;
}

function renderRows(rows) {
  tableBody.innerHTML = "";
  for (const row of rows) {
    const tr = document.createElement("tr");
    tr.dataset.id = row.id;

    for (const [field] of EDITABLE_COLUMNS) {
      const td = document.createElement("td");
      td.contentEditable = "true";
      td.dataset.field = field;
      td.textContent = row[field] || "";
      td.addEventListener("blur", onCellEdit);
      td.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); td.blur(); }
      });
      td.addEventListener("focus", () => {
        // Deferred: the browser's own click-to-caret placement runs after
        // the focus event and would otherwise collapse this selection.
        setTimeout(() => {
          const range = document.createRange();
          range.selectNodeContents(td);
          const sel = window.getSelection();
          sel.removeAllRanges();
          sel.addRange(range);
        }, 0);
      });
      tr.appendChild(td);
    }

    const sourceTd = document.createElement("td");
    sourceTd.textContent = row.source;
    tr.appendChild(sourceTd);

    const actionsTd = document.createElement("td");
    const delBtn = document.createElement("button");
    delBtn.className = "btn-delete";
    delBtn.textContent = "Delete";
    delBtn.addEventListener("click", () => onDelete(row.id, tr));
    actionsTd.appendChild(delBtn);
    tr.appendChild(actionsTd);

    tableBody.appendChild(tr);
  }
}

async function onCellEdit(e) {
  const td = e.target;
  const tr = td.closest("tr");
  const id = tr.dataset.id;
  const field = td.dataset.field;
  const value = td.textContent.trim();

  const res = await fetch(`/api/businesses/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ field, value }),
  });
  if (res.ok) {
    tr.classList.add("saved-flash");
    setTimeout(() => tr.classList.remove("saved-flash"), 500);
  } else {
    alert("Failed to save change");
  }
}

async function onDelete(id, tr) {
  if (!confirm("Delete this business?")) return;
  const res = await fetch(`/api/businesses/${id}`, { method: "DELETE" });
  if (res.ok) {
    tr.remove();
    loadBusinesses();
  }
}

btnExport.addEventListener("click", () => {
  window.location.href = `/export/csv?${buildQuery(currentFilters())}`;
});

let refreshPollTimer = null;

async function pollRefreshStatus() {
  const res = await fetch("/api/refresh/status");
  const data = await res.json();
  refreshStatusBox.hidden = false;
  refreshStatusBox.textContent = data.log_tail || "Starting...";
  updateStats(data.counts);

  if (data.running) {
    btnRefresh.disabled = true;
    btnRefresh.textContent = "Refreshing...";
  } else {
    btnRefresh.disabled = false;
    btnRefresh.textContent = "Refresh from source";
    if (refreshPollTimer) {
      clearInterval(refreshPollTimer);
      refreshPollTimer = null;
      loadBusinesses();
    }
  }
}

btnRefresh.addEventListener("click", async () => {
  const res = await fetch("/api/refresh", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ source: refreshSourceSelect.value }),
  });
  if (!res.ok) {
    const data = await res.json();
    alert(data.error || "Could not start refresh");
    return;
  }
  refreshStatusBox.hidden = false;
  if (!refreshPollTimer) refreshPollTimer = setInterval(pollRefreshStatus, 2000);
  pollRefreshStatus();
});

for (const el of [searchInput, filterSource, filterCity, filterCategory]) {
  el.addEventListener("input", debounce(loadBusinesses, 250));
  el.addEventListener("change", loadBusinesses);
}

function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

loadBusinesses();
// In case a refresh was already running from a previous page load.
pollRefreshStatus();
