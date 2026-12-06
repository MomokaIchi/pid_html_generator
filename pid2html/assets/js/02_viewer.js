  let currentSvg = null;
  let currentPage = null;
  let tagDom = new Map();
  let pipeHitDom = new Map();
  let noteEls = new Map();
  let panPointer = null;

  function clientToPage(clientX, clientY) {
    if (!currentSvg) return { x: 0, y: 0 };
    const point = currentSvg.createSVGPoint();
    point.x = clientX;
    point.y = clientY;
    const ctm = currentSvg.getScreenCTM();
    if (!ctm) return { x: 0, y: 0 };
    const result = point.matrixTransform(ctm.inverse());
    return { x: result.x, y: result.y };
  }

  function applyTransform() {
    els.stage.style.transform = `translate(${state.panX}px, ${state.panY}px) scale(${state.zoom})`;
    els.zoomLabel.textContent = Math.round(state.zoom * 100) + "%";
    els.badgeZoom.textContent = Math.round(state.zoom * 100) + "%";
    updateNoteScales();
  }

  function fitPage() {
    if (!currentPage) return;
    const vw = Math.max(1, els.viewport.clientWidth);
    const vh = Math.max(1, els.viewport.clientHeight);
    const margin = clamp(Math.min(vw, vh) * 0.055, 18, 56);
    const zoom = Math.min((vw - margin * 2) / currentPage.width, (vh - margin * 2) / currentPage.height);
    state.zoom = clamp(zoom, 0.06, 4);
    state.panX = (vw - currentPage.width * state.zoom) / 2;
    state.panY = (vh - currentPage.height * state.zoom) / 2;
    state.autoFit = true;
    applyTransform();
    updateUI();
  }

  function zoomAt(clientX, clientY, factor) {
    if (!currentPage) return;
    const rect = els.viewport.getBoundingClientRect();
    const px = clientX - rect.left;
    const py = clientY - rect.top;
    const oldZoom = state.zoom;
    const nextZoom = clamp(oldZoom * factor, 0.06, 8);
    if (Math.abs(nextZoom - oldZoom) < 0.0001) return;
    const wx = (px - state.panX) / oldZoom;
    const wy = (py - state.panY) / oldZoom;
    state.zoom = nextZoom;
    state.panX = px - wx * nextZoom;
    state.panY = py - wy * nextZoom;
    state.autoFit = false;
    applyTransform();
    updateUI();
  }

  function zoomBy(factor) {
    const rect = els.viewport.getBoundingClientRect();
    zoomAt(rect.left + els.viewport.clientWidth / 2, rect.top + els.viewport.clientHeight / 2, factor);
  }

  function centerOnBBox(bbox, requestedZoom) {
    if (!currentPage || !bbox) return;
    const vw = Math.max(1, els.viewport.clientWidth);
    const vh = Math.max(1, els.viewport.clientHeight);
    const bw = Math.max(6, Number(bbox[2]) - Number(bbox[0]));
    const bh = Math.max(6, Number(bbox[3]) - Number(bbox[1]));
    const fitZoom = Math.min((vw * 0.62) / bw, (vh * 0.62) / bh, 3.2);
    const zoom = clamp(requestedZoom || fitZoom, 0.25, 4.5);
    state.zoom = zoom;
    state.panX = vw / 2 - ((Number(bbox[0]) + Number(bbox[2])) / 2) * zoom;
    state.panY = vh / 2 - ((Number(bbox[1]) + Number(bbox[3])) / 2) * zoom;
    state.autoFit = false;
    applyTransform();
    updateUI();
  }

  function measureRenderedBBox(element) {
    try {
      const rect = element.getBoundingClientRect();
      if (rect.width <= 0.2 && rect.height <= 0.2) return null;
      const p1 = clientToPage(rect.left, rect.top);
      const p2 = clientToPage(rect.right, rect.bottom);
      return {
        x: Math.min(p1.x, p2.x),
        y: Math.min(p1.y, p2.y),
        width: Math.abs(p2.x - p1.x),
        height: Math.abs(p2.y - p1.y),
      };
    } catch (error) {
      return null;
    }
  }

  function createTagGroup(tag) {
    const group = svgEl("g", { class: "tag", "data-tag-id": tag.id, "data-page": tag.page });
    const rect = svgEl("rect", { class: "tag-hit", rx: 2 });
    const text = svgEl("text", { class: "tag-label", "xml:space": "preserve" });
    group.append(rect, text);
    const layer = currentSvg && currentSvg.querySelector(".layer-tags");
    if (layer) layer.appendChild(group);
    tagDom.set(tag.id, group);
    return group;
  }

  function syncTagGroup(group, tag) {
    const text = group.querySelector(".tag-label");
    const rect = group.querySelector(".tag-hit");
    if (!text || !rect) return;
    const hidden = state.hiddenGroups.has(tag.groupId);
    group.classList.remove("is-hidden");
    group.setAttribute("class", `tag tag-type-${tag.typeId} tag-group-${tag.groupId}`);
    group.setAttribute("data-tag-id", tag.id);
    group.setAttribute("data-page", String(tag.page));
    group.setAttribute("data-tag-kind", tag.kind || "equipment");
    group.setAttribute("data-type-id", tag.typeId || "unclassified");
    group.setAttribute("data-group-id", tag.groupId || "unclassified");
    group.setAttribute("data-angle", String(tag.angle || 0));
    group.setAttribute("role", "button");
    group.setAttribute("tabindex", "0");
    group.setAttribute("aria-label", `${tag.tag} — ${tag.typeLabel || ""}`);
    text.setAttribute("x", String(tag.x));
    text.setAttribute("y", String(tag.y));
    text.setAttribute("font-size", String(tag.size || 9));
    text.setAttribute("font-family", tag.font || 'Arial, "Helvetica Neue", Helvetica, sans-serif');
    text.setAttribute("font-weight", String(tag.weight || 400));
    text.setAttribute("fill", safeColor(tag.textColor || "#111111", "#111111"));
    if (tag.italic) text.setAttribute("font-style", "italic");
    else text.removeAttribute("font-style");
    if (Math.abs(Number(tag.angle) || 0) > 0.01) {
      text.setAttribute("transform", `rotate(${Number(tag.angle)} ${Number(tag.x)} ${Number(tag.y)})`);
    } else {
      text.removeAttribute("transform");
    }
    text.setAttribute("text-rendering", "geometricPrecision");
    text.textContent = tag.tag;

    let bbox = measureRenderedBBox(text);
    if (!bbox) {
      const fallback = tag.bbox || [tag.x, tag.y - 10, tag.x + 48, tag.y + 2];
      bbox = {
        x: Number(fallback[0]), y: Number(fallback[1]),
        width: Math.max(4, Number(fallback[2]) - Number(fallback[0])),
        height: Math.max(4, Number(fallback[3]) - Number(fallback[1])),
      };
    }
    const pad = 2.2;
    rect.setAttribute("x", String(bbox.x - pad));
    rect.setAttribute("y", String(bbox.y - pad));
    rect.setAttribute("width", String(Math.max(3, bbox.width + pad * 2)));
    rect.setAttribute("height", String(Math.max(3, bbox.height + pad * 2)));

    const bboxArray = [bbox.x, bbox.y, bbox.x + bbox.width, bbox.y + bbox.height];
    tag.bbox = bboxArray;
    if (findAddedTag(tag.id)) tag.bbox = bboxArray;
    if (hidden) group.classList.add("is-hidden");
  }

  function syncPageTags() {
    const effective = getTagsForPage(state.page);
    const effectiveIds = new Set(effective.map((tag) => tag.id));
    for (const [id, group] of Array.from(tagDom.entries())) {
      if (!effectiveIds.has(id)) {
        group.remove();
        tagDom.delete(id);
      }
    }
    for (const tag of effective) {
      let group = tagDom.get(tag.id);
      if (!group) group = createTagGroup(tag);
      syncTagGroup(group, tag);
    }
    applyLayerVisibility();
  }

  function applyLayerVisibility() {
    if (!currentSvg) return;
    currentSvg.querySelectorAll("[data-layer-id]").forEach((element) => {
      const layerId = element.getAttribute("data-layer-id");
      element.classList.toggle("is-hidden", state.hiddenPipeLayers.has(layerId));
    });
    currentSvg.querySelectorAll(".tag").forEach((group) => {
      const groupId = group.getAttribute("data-group-id") || "unclassified";
      group.classList.toggle("is-hidden", state.hiddenGroups.has(groupId));
    });
    currentSvg.classList.toggle("has-hidden-pipes", state.hiddenPipeLayers.size > 0);
  }

  function renderNotes() {
    noteEls = new Map();
    if (!currentSvg) return;
    const layer = currentSvg.querySelector(".layer-notes");
    if (!layer) return;
    layer.replaceChildren();
    const notes = state.notes.filter((note) => note.page === state.page);
    for (const note of notes) {
      const group = svgEl("g", {
        class: "note-marker",
        "data-note-id": note.id,
        "data-x": note.x,
        "data-y": note.y,
        transform: `translate(${note.x} ${note.y}) scale(${1 / state.zoom})`,
        tabindex: "0",
        role: "button",
        "aria-label": "付箋",
      });
      const pin = "M0 1 C-2.6 -3.6 -10 -10.2 -10 -17 A10 10 0 1 1 10 -17 C10 -10.2 2.6 -3.6 0 1 Z";
      const shadow = svgEl("path", { class: "note-pin-shadow", d: pin, transform: "translate(1.1 1.8)" });
      const body = svgEl("path", { class: "note-pin", d: pin, fill: safeColor(note.color, "#f59e0b") });
      const inner = svgEl("circle", { cx: 0, cy: -17, r: 6.6, fill: "rgba(255,255,255,.16)" });
      const glyph = svgEl("text", {
        class: "note-pin-glyph", x: 0, y: -13.7, "text-anchor": "middle",
      });
      glyph.textContent = "✎";
      group.append(shadow, body, inner, glyph);
      layer.appendChild(group);
      noteEls.set(note.id, group);
    }
  }

  function updateNoteScales() {
    if (!currentSvg) return;
    currentSvg.querySelectorAll(".note-marker").forEach((group) => {
      const x = Number(group.getAttribute("data-x") || 0);
      const y = Number(group.getAttribute("data-y") || 0);
      group.setAttribute("transform", `translate(${x} ${y}) scale(${1 / state.zoom})`);
    });
  }

  function getTagBBox(tag) {
    if (!tag) return null;
    if (tag.page === state.page) {
      const group = tagDom.get(tag.id);
      const rect = group && group.querySelector(".tag-hit");
      if (rect) {
        const x = Number(rect.getAttribute("x") || 0);
        const y = Number(rect.getAttribute("y") || 0);
        const w = Number(rect.getAttribute("width") || 0);
        const h = Number(rect.getAttribute("height") || 0);
        if (w > 0 && h > 0) return [x, y, x + w, y + h];
      }
    }
    return tag.bbox || [tag.x || 0, (tag.y || 0) - 10, (tag.x || 0) + 40, (tag.y || 0) + 2];
  }

  function getPipeD(pipeId) {
    if (!currentSvg) return null;
    const hit = currentSvg.querySelector(`.pipe-hit[data-pipe-id="${CSS.escape(pipeId)}"]`);
    return hit ? hit.getAttribute("d") : null;
  }

  function clearHighlights() {
    if (!currentSvg) return;
    const pipeLayer = currentSvg.querySelector(".layer-pipe-highlight");
    const tagLayer = currentSvg.querySelector(".layer-tag-highlight");
    if (pipeLayer) pipeLayer.replaceChildren();
    if (tagLayer) tagLayer.replaceChildren();
  }

  function drawPipeHighlight(pipeId) {
    if (!currentSvg) return;
    const layer = currentSvg.querySelector(".layer-pipe-highlight");
    if (!layer) return;
    const d = getPipeD(pipeId);
    if (!d) return;
    layer.append(
      svgEl("path", { class: "pipe-selection-glow", d }),
      svgEl("path", { class: "pipe-selection", d })
    );
  }

  function drawTagHighlight(tag) {
    if (!currentSvg) return;
    const layer = currentSvg.querySelector(".layer-tag-highlight");
    if (!layer) return;
    const bbox = getTagBBox(tag);
    if (!bbox) return;
    const pad = 3.2;
    const attrs = {
      x: bbox[0] - pad, y: bbox[1] - pad,
      width: Math.max(4, bbox[2] - bbox[0] + pad * 2),
      height: Math.max(4, bbox[3] - bbox[1] + pad * 2),
      rx: 4,
    };
    layer.append(svgEl("rect", { ...attrs, class: "selection-fill" }), svgEl("rect", { ...attrs, class: "selection-ring" }));
    if (tag.pipeId) drawPipeHighlight(tag.pipeId);
  }

  function refreshTagListSelection() {
    if (!els.tagList) return;
    const selectedTag = state.selected && state.selected.kind === "tag" ? getTagById(state.selected.id) : null;
    const key = selectedTag ? String(selectedTag.tag).toUpperCase() : "";
    els.tagList.querySelectorAll(".tag-row").forEach((row) => {
      row.classList.toggle("is-selected", Boolean(key) && row.getAttribute("data-tag-key") === key);
    });
  }

  function clearSelection(options = {}) {
    clearHighlights();
    state.selected = null;
    if (!options.silent) refreshTagListSelection();
  }

  function selectTagById(id, options = {}) {
    const tag = getTagById(id);
    if (!tag) return;
    if (!options.force && state.selected && state.selected.kind === "tag" && state.selected.id === id) {
      clearSelection();
      updateUI();
      return;
    }
    if (tag.page !== state.page) {
      jumpToTag(tag, { openPopup: Boolean(options.openPopup) });
      return;
    }
    clearHighlights();
    state.selected = { kind: "tag", id: tag.id, page: tag.page, key: String(tag.tag).toUpperCase() };
    drawTagHighlight(tag);
    refreshTagListSelection();
    if (!options.keepPopup) closePopup();
    updateUI();
  }

  function selectPipeById(pipeId, options = {}) {
    const pipe = getPipeById(pipeId);
    if (!pipe) return;
    if (!options.force && state.selected && state.selected.kind === "pipe" && state.selected.id === pipeId) {
      clearSelection();
      updateUI();
      return;
    }
    clearHighlights();
    state.selected = { kind: "pipe", id: pipeId, page: state.page };
    drawPipeHighlight(pipeId);
    refreshTagListSelection();
    if (!options.keepPopup) closePopup();
    updateUI();
  }

  function jumpToTag(tagOrId, options = {}) {
    const tag = typeof tagOrId === "string" ? getTagById(tagOrId) : tagOrId;
    if (!tag) return;
    if (tag.page !== state.page) {
      goToPage(tag.page, { fit: false, keepModes: true });
    }
    const current = getTagById(tag.id);
    if (!current) return;
    selectTagById(current.id, { force: true, keepPopup: true });
    centerOnBBox(getTagBBox(current), options.zoom);
    if (options.openPopup) openTagPopup(current);
    else closePopup();
    updateUI();
  }

  function jumpToNote(note) {
    if (!note) return;
    if (note.page !== state.page) goToPage(note.page, { fit: false, keepModes: true });
    centerOnBBox([note.x - 8, note.y - 42, note.x + 8, note.y + 8]);
    openNoteModal(note);
  }

  function mountPage() {
    const template = document.getElementById(`page-template-${state.page}`);
    if (!template) return;
    const fragment = template.content.cloneNode(true);
    els.stage.replaceChildren(fragment);
    currentSvg = els.stage.querySelector("svg");
    currentPage = PAGE_BY_INDEX.get(state.page) || PAGES[0];
    tagDom = new Map();
    pipeHitDom = new Map();
    noteEls = new Map();
    if (!currentSvg) return;
    currentSvg.querySelectorAll(".tag").forEach((group) => {
      tagDom.set(group.getAttribute("data-tag-id"), group);
    });
    currentSvg.querySelectorAll(".pipe-hit").forEach((hit) => {
      pipeHitDom.set(hit.getAttribute("data-pipe-id"), hit);
    });
    syncPageTags();
    renderNotes();
    applyTransform();
  }

  function updateUI() {
    if (!currentPage) return;
    els.pageInput.value = String(state.page);
    els.pageTotal.textContent = String(PAGES.length);
    els.badgePage.textContent = String(state.page);
    els.badgeTotal.textContent = String(PAGES.length);
    els.badgeZoom.textContent = Math.round(state.zoom * 100) + "%";
    els.prevPage.disabled = state.page <= 1;
    els.nextPage.disabled = state.page >= PAGES.length;
    els.editToggle.classList.toggle("active", state.editMode);
    els.addTagBtn.classList.toggle("active", state.addMode);
    els.noteBtn.classList.toggle("active", state.noteMode);
    els.viewport.classList.toggle("edit-mode", state.editMode);
    els.viewport.classList.toggle("add-mode", state.addMode);
    els.viewport.classList.toggle("note-mode", state.noteMode);
    const tags = getTagsForPage(state.page);
    const pipes = PIPE_BY_PAGE.get(state.page) || [];
    els.badgeInfo.textContent = `タグ ${tags.length} 件 · 配管 ${pipes.length} 本`;
    refreshTagListSelection();
  }

  function goToPage(pageNumber, options = {}) {
    const target = clamp(Number(pageNumber) || 1, 1, PAGES.length);
    if (!PAGES.length) return;
    state.page = target;
    if (!options.keepModes) {
      state.addMode = false;
      state.noteMode = false;
    }
    closePopup();
    clearSelection({ silent: false });
    mountPage();
    applyLayerVisibility();
    if (options.fit !== false) fitPage();
    else applyTransform();
    renderTagList();
    renderNoteList();
    updatePageSearch();
    updateUI();
  }

  function handleViewerClick(event) {
    if (performance.now() < state.suppressClickUntil) return;
    if (!currentSvg) return;

    const refChip = event.target.closest(".ref-chip");
    if (refChip) {
      const target = Number(refChip.getAttribute("data-target"));
      if (target) goToPage(target);
      return;
    }

    const noteEl = event.target.closest(".note-marker");
    if (noteEl) {
      const note = state.notes.find((item) => item.id === noteEl.getAttribute("data-note-id"));
      if (note) openNoteModal(note);
      return;
    }

    if (state.addMode) {
      const point = clientToPage(event.clientX, event.clientY);
      state.addMode = false;
      updateUI();
      openAddTagModal(point);
      return;
    }

    if (state.noteMode) {
      const point = clientToPage(event.clientX, event.clientY);
      state.noteMode = false;
      updateUI();
      openNoteModal(null, point);
      return;
    }

    const tagEl = event.target.closest(".tag");
    if (tagEl) {
      const tag = getTagById(tagEl.getAttribute("data-tag-id"));
      if (tag) {
        if (state.editMode) {
          selectTagById(tag.id, { force: true, keepPopup: true });
          openEditTagModal(tag);
        } else {
          selectTagById(tag.id);
        }
      }
      return;
    }

    const pipeEl = event.target.closest(".pipe-hit");
    if (pipeEl) {
      selectPipeById(pipeEl.getAttribute("data-pipe-id"));
      return;
    }

    clearSelection();
    closePopup();
  }

  function handleViewerDblClick(event) {
    if (state.addMode || state.noteMode) return;
    const tagEl = event.target.closest(".tag");
    if (tagEl) {
      const tag = getTagById(tagEl.getAttribute("data-tag-id"));
      if (tag) {
        selectTagById(tag.id, { force: true, keepPopup: true });
        openTagPopup(tag);
      }
      return;
    }
    const pipeEl = event.target.closest(".pipe-hit");
    if (pipeEl) {
      const pipe = getPipeById(pipeEl.getAttribute("data-pipe-id"));
      if (pipe) {
        selectPipeById(pipe.id, { force: true, keepPopup: true });
        openPipePopup(pipe);
      }
    }
  }

  function handlePointerDown(event) {
    if (event.button !== 0 && event.button !== 1) return;
    if (!currentSvg) return;
    // Let interactive overlays receive a normal click.  Starting a pan on a
    // tag/pipe/ref would capture the pointer and retarget the click event.
    if (event.button === 0 && event.target.closest && event.target.closest(".tag, .pipe-hit, .ref-chip, .note-marker")) {
      return;
    }
    panPointer = {
      id: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      panX: state.panX,
      panY: state.panY,
      moved: false,
    };
    try { els.viewport.setPointerCapture(event.pointerId); } catch (error) { /* ignore */ }
    if (event.button === 1) event.preventDefault();
  }

  function handlePointerMove(event) {
    if (!panPointer || event.pointerId !== panPointer.id) return;
    const dx = event.clientX - panPointer.startX;
    const dy = event.clientY - panPointer.startY;
    if (!panPointer.moved && Math.hypot(dx, dy) < 3.5) return;
    panPointer.moved = true;
    els.viewport.classList.add("is-panning");
    state.autoFit = false;
    state.panX = panPointer.panX + dx;
    state.panY = panPointer.panY + dy;
    applyTransform();
  }

  function handlePointerUp(event) {
    if (!panPointer || event.pointerId !== panPointer.id) return;
    const moved = panPointer.moved;
    panPointer = null;
    els.viewport.classList.remove("is-panning");
    try { els.viewport.releasePointerCapture(event.pointerId); } catch (error) { /* ignore */ }
    if (moved) state.suppressClickUntil = performance.now() + 130;
  }

  function handleWheel(event) {
    if (!currentSvg) return;
    event.preventDefault();
    const unit = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? 380 : 1;
    const factor = clamp(Math.exp(-event.deltaY * unit * 0.0015), 0.45, 2.2);
    zoomAt(event.clientX, event.clientY, factor);
  }

  function handleViewerKeydown(event) {
    const chip = event.target.closest && event.target.closest(".ref-chip");
    if (chip && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      const target = Number(chip.getAttribute("data-target"));
      if (target) goToPage(target);
      return;
    }
    const tagEl = event.target.closest && event.target.closest(".tag");
    if (tagEl && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      const tag = getTagById(tagEl.getAttribute("data-tag-id"));
      if (!tag) return;
      if (state.editMode) {
        selectTagById(tag.id, { force: true, keepPopup: true });
        openEditTagModal(tag);
      } else {
        selectTagById(tag.id);
      }
      return;
    }
    const noteEl = event.target.closest && event.target.closest(".note-marker");
    if (noteEl && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      const note = state.notes.find((item) => item.id === noteEl.getAttribute("data-note-id"));
      if (note) openNoteModal(note);
    }
  }
