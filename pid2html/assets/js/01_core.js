(() => {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[ch]));
  }

  function uid(prefix) {
    return prefix + "-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 7);
  }

  function debounce(fn, ms) {
    let timer = 0;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), ms);
    };
  }

  function svgEl(name, attrs = {}) {
    const el = document.createElementNS(SVG_NS, name);
    for (const [key, value] of Object.entries(attrs)) {
      if (value != null) el.setAttribute(key, String(value));
    }
    return el;
  }

  function safeColor(value, fallback = "#64748b") {
    const text = String(value || "");
    if (/^#[0-9a-fA-F]{3,8}$/.test(text)) return text;
    if (/^[a-zA-Z]{3,20}$/.test(text)) return text;
    return fallback;
  }

  const DATA = JSON.parse($("#pid-data").textContent);
  const LEGEND = DATA.legend || { equipment: [], lines: [] };
  const PAGES = DATA.pages || [];
  const PAGE_BY_INDEX = new Map(PAGES.map((page) => [page.index, page]));
  const BASE_TAGS = new Map();
  const PIPE_BY_ID = new Map();
  const PIPE_BY_PAGE = new Map();

  PAGES.forEach((page) => {
    (page.tags || []).forEach((tag) => BASE_TAGS.set(tag.id, tag));
    (page.pipes || []).forEach((pipe) => PIPE_BY_ID.set(pipe.id, pipe));
    PIPE_BY_PAGE.set(page.index, page.pipes || []);
  });

  const LEGEND_EQUIPMENT = LEGEND.equipment || [];
  const LEGEND_LINES = LEGEND.lines || [];
  const EQUIPMENT_BY_ID = new Map(LEGEND_EQUIPMENT.map((entry) => [entry.typeId, entry]));
  const LINE_BY_ID = new Map(LEGEND_LINES.map((line) => [line.id, line]));
  const GROUP_META_CACHE = new Map();

  const STORAGE_KEY = "pid2html:edits:" + (DATA.docId || "default");
  let storageAvailable = true;

  const els = {
    viewport: $("#viewport"),
    stage: $("#stage"),
    pageInput: $("#pageInput"),
    pageTotal: $("#pageTotal"),
    prevPage: $("#prevPage"),
    nextPage: $("#nextPage"),
    zoomOut: $("#zoomOut"),
    zoomIn: $("#zoomIn"),
    zoomLabel: $("#zoomLabel"),
    fitBtn: $("#fitBtn"),
    fabZoomIn: $("#fabZoomIn"),
    fabZoomOut: $("#fabZoomOut"),
    fabFit: $("#fabFit"),
    pageSearch: $("#pageSearch"),
    pageSearchClear: $("#pageSearchClear"),
    pageSearchResults: $("#pageSearchResults"),
    pageSearchWrap: $("#pageSearchWrap"),
    editToggle: $("#editToggle"),
    addTagBtn: $("#addTagBtn"),
    noteBtn: $("#noteBtn"),
    tagSearch: $("#tagSearch"),
    tagList: $("#tagList"),
    tagCount: $("#tagCount"),
    layerPanel: $("#layerPanel"),
    showAllLayers: $("#showAllLayers"),
    legendPanel: $("#legendPanel"),
    legendCount: $("#legendCount"),
    noteList: $("#noteList"),
    noteCount: $("#noteCount"),
    detailPopup: $("#detailPopup"),
    modalRoot: $("#modalRoot"),
    noteTooltip: $("#noteTooltip"),
    toast: $("#toast"),
    importFile: $("#importFile"),
    docTitle: $("#docTitle"),
    docSub: $("#docSub"),
    badgePage: $("#badgePage"),
    badgeTotal: $("#badgeTotal"),
    badgeZoom: $("#badgeZoom"),
    badgeInfo: $("#badgeInfo"),
    dataMenu: $("#dataMenu"),
    exportEdits: $("#exportEdits"),
    importEdits: $("#importEdits"),
    resetEdits: $("#resetEdits"),
    helpBtn: $("#helpBtn"),
    sidebarToggle: $("#sidebarToggle"),
    legendDetails: $("#legendDetails"),
  };

  const state = {
    page: 1,
    zoom: 1,
    panX: 0,
    panY: 0,
    autoFit: true,
    selected: null,
    editMode: false,
    addMode: false,
    noteMode: false,
    globalSearch: "",
    pageSearch: "",
    scope: "all",
    updates: {},
    deleted: new Set(),
    added: [],
    notes: [],
    pipeMemos: {},
    hiddenPipeLayers: new Set(),
    hiddenGroups: new Set(),
    dirty: false,
    saveTimer: 0,
    suppressClickUntil: 0,
    storageWarned: false,
  };

  function typeMeta(typeId) {
    if (typeId === "pipe") {
      return { typeId: "pipe", typeLabel: "配管", typeGroup: "配管", groupId: "pipe", color: "#0d9488", description: "配管ライン" };
    }
    if (!typeId || typeId === "unclassified") {
      return { typeId: "unclassified", typeLabel: "未分類", typeGroup: "未分類", groupId: "unclassified", color: "#64748b", description: "レジェンドに一致するプレフィックスがありません" };
    }
    const entry = EQUIPMENT_BY_ID.get(typeId);
    if (entry) {
      return {
        typeId: entry.typeId, typeLabel: entry.label, typeGroup: entry.group,
        groupId: entry.groupId, color: entry.color, description: entry.description || entry.type,
      };
    }
    return { typeId, typeLabel: typeId, typeGroup: "未分類", groupId: "unclassified", color: "#64748b", description: "" };
  }

  function groupMeta(groupId) {
    if (GROUP_META_CACHE.has(groupId)) return GROUP_META_CACHE.get(groupId);
    let meta = null;
    if (groupId === "pipe") meta = { groupId: "pipe", label: "配管", color: "#0d9488" };
    else if (groupId === "unclassified") meta = { groupId: "unclassified", label: "未分類", color: "#64748b" };
    else {
      const entry = LEGEND_EQUIPMENT.find((item) => item.groupId === groupId);
      if (entry) meta = { groupId, label: entry.group, color: entry.color };
    }
    if (!meta) meta = { groupId, label: groupId, color: "#64748b" };
    GROUP_META_CACHE.set(groupId, meta);
    return meta;
  }

  function normalizeAddedTag(raw) {
    if (!raw || typeof raw !== "object") return null;
    const page = Number(raw.page || 1);
    if (!PAGE_BY_INDEX.has(page)) return null;
    const x = Number(raw.x != null ? raw.x : (Array.isArray(raw.bbox) ? raw.bbox[0] : 0));
    const y = Number(raw.y != null ? raw.y : (Array.isArray(raw.bbox) ? raw.bbox[3] : 0));
    const meta = typeMeta(raw.typeId || "unclassified");
    const bbox = Array.isArray(raw.bbox) && raw.bbox.length === 4
      ? raw.bbox.map(Number)
      : [x, y - 10, x + 48, y + 2];
    return {
      id: String(raw.id || uid("tg")),
      page,
      tag: String(raw.tag || "NEW-001"),
      kind: raw.kind === "pipe" ? "pipe" : "equipment",
      prefix: String(raw.prefix || ""),
      typeId: meta.typeId,
      typeLabel: String(raw.typeLabel || meta.typeLabel),
      typeGroup: String(raw.typeGroup || meta.typeGroup),
      groupId: String(raw.groupId || meta.groupId),
      color: safeColor(raw.color || meta.color),
      description: String(raw.description != null ? raw.description : meta.description),
      memo: String(raw.memo || ""),
      bbox,
      x: Number.isFinite(x) ? x : bbox[0],
      y: Number.isFinite(y) ? y : bbox[3],
      size: Number(raw.size || 9),
      font: String(raw.font || 'Arial, "Helvetica Neue", Helvetica, sans-serif'),
      weight: Number(raw.weight || 400),
      italic: Boolean(raw.italic),
      textColor: safeColor(raw.textColor || "#111111", "#111111"),
      angle: Number(raw.angle || 0),
      source: "manual",
      spec: raw.spec || null,
      pipeId: raw.pipeId || null,
      layerId: raw.layerId || null,
      layerLabel: raw.layerLabel || null,
    };
  }

  function normalizeNote(raw) {
    if (!raw || typeof raw !== "object") return null;
    const page = Number(raw.page || 1);
    if (!PAGE_BY_INDEX.has(page)) return null;
    const text = String(raw.text || "");
    if (!text.trim()) return null;
    return {
      id: String(raw.id || uid("nt")),
      page,
      x: Number(raw.x || 0),
      y: Number(raw.y || 0),
      text,
      color: safeColor(raw.color || "#f59e0b", "#f59e0b"),
      createdAt: raw.createdAt || new Date().toISOString(),
      updatedAt: raw.updatedAt || new Date().toISOString(),
    };
  }

  function normalizeEdits(raw) {
    const source = raw && typeof raw === "object" ? raw : {};
    const tags = source.tags && typeof source.tags === "object" ? source.tags : {};
    const update = tags.update && typeof tags.update === "object" && !Array.isArray(tags.update) ? tags.update : {};
    const del = Array.isArray(tags.delete) ? tags.delete.map(String) : [];
    const add = Array.isArray(tags.add) ? tags.add : [];
    const notes = Array.isArray(source.notes) ? source.notes : [];
    const pipes = source.pipes && typeof source.pipes === "object" ? source.pipes : {};
    const prefs = source.preferences && typeof source.preferences === "object" ? source.preferences : {};
    return {
      version: 1,
      tags: { update: { ...update }, delete: del, add },
      notes,
      pipes: { memo: pipes.memo && typeof pipes.memo === "object" ? { ...pipes.memo } : {} },
      preferences: prefs,
    };
  }

  function applyEditsToState(raw, options = {}) {
    const edits = normalizeEdits(raw);
    state.updates = { ...edits.tags.update };
    state.deleted = new Set(edits.tags.delete);
    state.added = edits.tags.add.map(normalizeAddedTag).filter(Boolean);
    state.notes = edits.notes.map(normalizeNote).filter(Boolean);
    state.pipeMemos = { ...edits.pipes.memo };
    state.hiddenPipeLayers = new Set((edits.preferences.hiddenPipeLayers || []).map(String));
    state.hiddenGroups = new Set((edits.preferences.hiddenTagGroups || []).map(String));
    if (edits.preferences.scope === "page") state.scope = "page";
    if (!options.keepSearch) {
      state.globalSearch = "";
      state.pageSearch = "";
    }
  }

  function serializeEdits() {
    return {
      version: 1,
      docId: DATA.docId,
      tags: {
        update: state.updates,
        delete: Array.from(state.deleted),
        add: state.added,
      },
      notes: state.notes,
      pipes: { memo: state.pipeMemos },
      preferences: {
        hiddenPipeLayers: Array.from(state.hiddenPipeLayers),
        hiddenTagGroups: Array.from(state.hiddenGroups),
        scope: state.scope,
      },
      savedAt: new Date().toISOString(),
    };
  }

  function findAddedTag(id) {
    return state.added.find((tag) => tag.id === id) || null;
  }

  function getTagById(id) {
    if (state.deleted.has(id)) return null;
    const base = BASE_TAGS.get(id);
    if (base) {
      const patch = state.updates[id];
      return patch ? { ...base, ...patch } : base;
    }
    return findAddedTag(id);
  }

  function getTagsForPage(pageIndex) {
    const out = [];
    for (const tag of PAGE_BY_INDEX.get(pageIndex)?.tags || []) {
      if (state.deleted.has(tag.id)) continue;
      const patch = state.updates[tag.id];
      out.push(patch ? { ...tag, ...patch } : tag);
    }
    for (const tag of state.added) {
      if (tag.page === pageIndex && !state.deleted.has(tag.id)) out.push(tag);
    }
    return out;
  }

  function getAllTags() {
    const out = [];
    for (const page of PAGES) out.push(...getTagsForPage(page.index));
    return out;
  }

  function getTagGroups() {
    const map = new Map();
    for (const tag of getAllTags()) {
      const key = String(tag.tag || "").toUpperCase();
      if (!key) continue;
      let group = map.get(key);
      if (!group) {
        group = {
          key, tag: tag.tag, typeLabel: tag.typeLabel, typeId: tag.typeId,
          color: tag.color, pages: new Set(), occurrences: [],
        };
        map.set(key, group);
      }
      group.occurrences.push(tag);
      group.pages.add(tag.page);
      if (tag.page === state.page) {
        group.tag = tag.tag;
        group.typeLabel = tag.typeLabel;
        group.typeId = tag.typeId;
        group.color = tag.color;
      }
    }
    const out = Array.from(map.values());
    out.forEach((group) => {
      group.pages = Array.from(group.pages).sort((a, b) => a - b);
      group.occurrences.sort((a, b) => a.page - b.page || (a.bbox?.[1] || 0) - (b.bbox?.[1] || 0));
      group.rep = group.occurrences.find((tag) => tag.page === state.page) || group.occurrences[0];
    });
    out.sort((a, b) => a.tag.localeCompare(b.tag, "en", { numeric: true, sensitivity: "base" }));
    return out;
  }

  function getOccurrences(tagText) {
    const key = String(tagText || "").toUpperCase();
    return getAllTags()
      .filter((tag) => String(tag.tag || "").toUpperCase() === key)
      .sort((a, b) => a.page - b.page || (a.bbox?.[1] || 0) - (b.bbox?.[1] || 0));
  }

  function getPipeById(id) {
    return PIPE_BY_ID.get(id) || null;
  }

  function getAllNotes() {
    return [...state.notes].sort((a, b) => a.page - b.page || a.y - b.y || a.x - b.x);
  }

  function persist(immediate = false) {
    if (!storageAvailable) return;
    clearTimeout(state.saveTimer);
    const save = () => {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(serializeEdits()));
        state.dirty = false;
      } catch (error) {
        storageAvailable = false;
        if (!state.storageWarned) {
          state.storageWarned = true;
          showToast("ブラウザのローカル保存を利用できません。修正データを書き出してください。", "error", 5200);
        }
      }
    };
    if (immediate) save();
    else state.saveTimer = setTimeout(save, 220);
    state.dirty = true;
  }

  function markDirty() {
    state.dirty = true;
    persist();
  }

  function loadStoredEdits() {
    let text = null;
    try {
      text = localStorage.getItem(STORAGE_KEY);
    } catch (error) {
      storageAvailable = false;
      return false;
    }
    if (!text) return false;
    try {
      const parsed = JSON.parse(text);
      if (!parsed || Number(parsed.version) !== 1) return false;
      applyEditsToState(parsed, { keepSearch: true });
      return true;
    } catch (error) {
      return false;
    }
  }

  let toastTimer = 0;
  function showToast(message, kind = "", ms = 2800) {
    clearTimeout(toastTimer);
    els.toast.textContent = message;
    els.toast.className = "toast show" + (kind ? " " + kind : "");
    toastTimer = setTimeout(() => {
      els.toast.className = "toast" + (kind ? " " + kind : "");
    }, ms);
  }

  function setDocInfo() {
    const meta = DATA.meta || {};
    const title = meta.title || "P&ID";
    document.title = title + " — P&ID Viewer";
    els.docTitle.textContent = title;
    const bits = [];
    if (meta.source) bits.push(meta.source);
    bits.push((meta.pageCount || PAGES.length) + " ページ");
    bits.push("完全オフライン");
    if (meta.ocrPages) bits.push("OCR " + meta.ocrPages + " ページ");
    els.docSub.textContent = bits.join("  ·  ");
    els.pageTotal.textContent = String(PAGES.length);
    els.badgeTotal.textContent = String(PAGES.length);
  }

  applyEditsToState(DATA.initialEdits || {});
  loadStoredEdits();
