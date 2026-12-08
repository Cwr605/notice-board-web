/* 通知公告工作台 —— 前端逻辑（原生 JS，无框架） */

const state = {
  items: [],
  categories: [],
  limits: { maxTitle: 80, maxContent: 2000 },
  mode: "all",        // all | pinned
  category: "",
  q: "",
  sort: "pinned",
  editingId: null,
};

const $ = (sel) => document.querySelector(sel);
const el = {
  list: $("#noticeList"),
  empty: $("#emptyState"),
  emptyText: $("#emptyText"),
  listHint: $("#listHint"),
  pageTitle: $("#pageTitle"),
  pageSub: $("#pageSub"),
  search: $("#searchInput"),
  sort: $("#sortSelect"),
  cards: {
    total: $("#cardTotal"),
    pinned: $("#cardPinned"),
    week: $("#cardWeek"),
    shown: $("#cardShown"),
  },
  side: {
    all: $("#countAll"),
    pinned: $("#countPinned"),
    week: $("#statWeek"),
    total: $("#statTotal"),
    cats: $("#categoryNav"),
  },
  modalMask: $("#modalMask"),
  modalTitle: $("#modalTitle"),
  form: $("#noticeForm"),
  fTitle: $("#fTitle"),
  fContent: $("#fContent"),
  fCategory: $("#fCategory"),
  fPinned: $("#fPinned"),
  formError: $("#formError"),
  toast: $("#toast"),
};

/* ---------------- 请求封装 ---------------- */

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data?.error?.message || `请求失败（${res.status}）`;
    throw new Error(msg);
  }
  return data;
}

/* ---------------- 渲染 ---------------- */

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

function fmtTime(s) {
  // "2026-12-08 20:31:00" -> "12-08 20:31"
  return s ? s.slice(5, 16) : "";
}

function renderList() {
  const items = state.items;
  el.cards.shown.textContent = items.length;
  el.listHint.textContent = `共 ${items.length} 条`;

  if (items.length === 0) {
    el.list.innerHTML = "";
    el.empty.hidden = false;
    el.emptyText.textContent = state.q || state.category
      ? "没有符合条件的公告，换个关键词试试。"
      : "还没有公告，点右上角「发布公告」写第一条。";
    return;
  }
  el.empty.hidden = true;

  el.list.innerHTML = items.map((n) => `
    <article class="notice ${n.pinned ? "pinned" : ""}" data-id="${n.id}">
      <div class="notice-top">
        ${n.pinned ? '<span class="tag pin">置顶</span>' : ""}
        <span class="tag cat-${escapeHtml(n.category)}">${escapeHtml(n.category)}</span>
        <h3 data-act="toggle">${escapeHtml(n.title)}</h3>
        <span class="notice-meta">${fmtTime(n.createdAt)}</span>
      </div>
      <p class="notice-content">${escapeHtml(n.content)}</p>
      <div class="notice-foot">
        <button class="link-btn" data-act="expand">展开全文</button>
        <button class="link-btn" data-act="pin">${n.pinned ? "取消置顶" : "置顶"}</button>
        <button class="link-btn" data-act="edit">编辑</button>
        <button class="link-btn danger" data-act="delete">删除</button>
      </div>
    </article>
  `).join("");
}

function renderSidebar() {
  el.side.all.textContent = state.stats.total;
  el.side.pinned.textContent = state.stats.pinned;
  el.side.week.textContent = state.stats.last7days;
  el.side.total.textContent = state.stats.total;

  el.cards.total.textContent = state.stats.total;
  el.cards.pinned.textContent = state.stats.pinned;
  el.cards.week.textContent = state.stats.last7days;

  el.side.cats.querySelectorAll("[data-category]").forEach((btn) => {
    const cat = btn.dataset.category;
    const count = cat ? (state.stats.byCategory?.[cat] || 0) : state.stats.total;
    btn.textContent = cat ? `${cat}（${count}）` : `全部（${count}）`;
    btn.classList.toggle("active", state.category === cat && state.mode === "all");
  });
}

function renderHeader() {
  if (state.mode === "pinned") {
    el.pageTitle.textContent = "置顶公告";
    el.pageSub.textContent = "被标记为置顶的通知，排在最前面";
  } else if (state.category) {
    el.pageTitle.textContent = `${state.category}类公告`;
    el.pageSub.textContent = `只看「${state.category}」分类的通知`;
  } else {
    el.pageTitle.textContent = "全部公告";
    el.pageSub.textContent = "发布、查看、维护班级与社团的通知";
  }
}

/* ---------------- 数据加载 ---------------- */

async function loadMeta() {
  const meta = await api("/api/meta");
  state.categories = meta.categories;
  state.limits = { maxTitle: meta.maxTitle, maxContent: meta.maxContent };

  el.fCategory.innerHTML = meta.categories
    .map((c) => `<option value="${c}">${c}</option>`)
    .join("");

  el.side.cats.innerHTML = [`<button class="nav-item active" data-category="">全部</button>`]
    .concat(meta.categories.map((c) => `<button class="nav-item" data-category="${c}">${c}</button>`))
    .join("");
}

async function loadStats() {
  state.stats = await api("/api/stats");
  renderSidebar();
}

async function loadList() {
  const params = new URLSearchParams();
  if (state.q) params.set("q", state.q);
  if (state.category) params.set("category", state.category);
  params.set("sort", state.sort);

  const data = await api(`/api/notices?${params}`);
  state.items = data.items;
  if (state.mode === "pinned") {
    state.items = state.items.filter((n) => n.pinned);
  }
  renderList();
}

async function refresh() {
  await Promise.all([loadStats(), loadList()]);
}

/* ---------------- 弹窗 ---------------- */

function openModal(notice = null) {
  state.editingId = notice ? notice.id : null;
  el.modalTitle.textContent = notice ? "编辑公告" : "发布公告";
  el.formError.hidden = true;

  el.fTitle.value = notice ? notice.title : "";
  el.fContent.value = notice ? notice.content : "";
  el.fCategory.value = notice ? notice.category : (state.category || "教务");
  el.fPinned.checked = notice ? notice.pinned : false;

  updateCounters();
  el.modalMask.hidden = false;
  el.fTitle.focus();
}

function closeModal() {
  el.modalMask.hidden = true;
  state.editingId = null;
  el.form.reset();
}

function updateCounters() {
  $("#titleCount").textContent = el.fTitle.value.length;
  $("#contentCount").textContent = el.fContent.value.length;
}

/* ---------------- 提示 ---------------- */

let toastTimer = null;
function toast(msg) {
  el.toast.textContent = msg;
  el.toast.hidden = false;
  requestAnimationFrame(() => el.toast.classList.add("show"));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.toast.classList.remove("show");
    setTimeout(() => { el.toast.hidden = true; }, 220);
  }, 1800);
}

/* ---------------- 事件 ---------------- */

el.form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    title: el.fTitle.value.trim(),
    content: el.fContent.value.trim(),
    category: el.fCategory.value,
    pinned: el.fPinned.checked,
  };

  if (!payload.title) return showFormError("标题不能为空");
  if (!payload.content) return showFormError("正文不能为空");

  const btn = $("#btnSubmit");
  btn.disabled = true;
  btn.textContent = "保存中…";
  try {
    if (state.editingId) {
      await api(`/api/notices/${state.editingId}`, { method: "PUT", body: JSON.stringify(payload) });
      toast("已保存修改");
    } else {
      await api("/api/notices", { method: "POST", body: JSON.stringify(payload) });
      toast("公告已发布");
    }
    closeModal();
    await refresh();
  } catch (err) {
    showFormError(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "保存";
  }
});

function showFormError(msg) {
  el.formError.textContent = msg;
  el.formError.hidden = false;
}

el.list.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-act]");
  if (!btn) return;
  const card = btn.closest(".notice");
  const id = Number(card.dataset.id);
  const notice = state.items.find((n) => n.id === id);
  if (!notice) return;

  const act = btn.dataset.act;
  if (act === "toggle" || act === "expand") {
    card.classList.toggle("expanded");
    btn.textContent = card.classList.contains("expanded") ? "收起" : "展开全文";
    return;
  }
  if (act === "edit") {
    openModal(notice);
    return;
  }
  if (act === "pin") {
    try {
      await api(`/api/notices/${id}`, {
        method: "PUT",
        body: JSON.stringify({ pinned: !notice.pinned }),
      });
      toast(notice.pinned ? "已取消置顶" : "已置顶");
      await refresh();
    } catch (err) {
      toast(err.message);
    }
    return;
  }
  if (act === "delete") {
    if (!confirm(`确定删除「${notice.title}」？删除后不能恢复。`)) return;
    try {
      await api(`/api/notices/${id}`, { method: "DELETE" });
      card.classList.add("leaving");
      toast("已删除");
      setTimeout(refresh, 200);
    } catch (err) {
      toast(err.message);
    }
  }
});

$("#btnNew").addEventListener("click", () => openModal());
$("#btnClose").addEventListener("click", closeModal);
$("#btnCancel").addEventListener("click", closeModal);
el.modalMask.addEventListener("click", (e) => {
  if (e.target === el.modalMask) closeModal();
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !el.modalMask.hidden) closeModal();
});

el.fTitle.addEventListener("input", updateCounters);
el.fContent.addEventListener("input", updateCounters);

let searchTimer = null;
el.search.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(async () => {
    state.q = el.search.value.trim();
    await loadList();
  }, 250);
});

el.sort.addEventListener("change", async () => {
  state.sort = el.sort.value;
  await loadList();
});

document.querySelectorAll(".nav-item[data-filter]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    document.querySelectorAll(".nav-item[data-filter]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.mode = btn.dataset.filter;
    state.category = "";
    renderHeader();
    await loadList();
    renderSidebar();
  });
});

el.side.cats.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-category]");
  if (!btn) return;
  document.querySelectorAll(".nav-item[data-filter]").forEach((b) => b.classList.remove("active"));
  state.mode = "all";
  state.category = btn.dataset.category;
  renderHeader();
  await loadList();
  renderSidebar();
});

/* ---------------- 启动 ---------------- */

(async function boot() {
  try {
    await loadMeta();
    renderHeader();
    await refresh();
  } catch (err) {
    el.listHint.textContent = "加载失败：" + err.message;
  }
})();
