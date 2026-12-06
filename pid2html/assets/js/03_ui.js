  let popupMemoTimer = 0;

  function renderTagList() {
    if (!els.tagList) return;
    const groups = getTagGroups();
    const query = state.globalSearch.trim().toUpperCase();
    let list = groups;
    if (state.scope === "page") list = list.filter((group) => group.pages.includes(state.page));
    if (query) {
      list = list.filter((group) => {
        if (String(group.tag).toUpperCase().includes(query)) return true;
        if (String(group.typeLabel || "").toUpperCase().includes(query)) return true;
        return group.occurrences.some((tag) => String(tag.description || "").toUpperCase().includes(query));
      });
    }
    els.tagCount.textContent = list.length === groups.length ? String(groups.length) : `${list.length} / ${groups.length}`;
    if (!list.length) {
      els.tagList.innerHTML = '<div class="empty-note">一致するタグがありません。<br>検索語を変えるか、範囲を「全体」にしてください。</div>';
      return;
    }
    const fragment = document.createDocumentFragment();
    const limit = Math.min(list.length, 1200);
    for (let i = 0; i < limit; i++) {
      const group = list[i];
      const row = document.createElement("button");
      row.type = "button";
      row.className = "tag-row";
      row.setAttribute("data-tag-key", group.key);
      row.setAttribute("data-tag-id", group.rep.id);
      row.title = `${group.tag} · ${group.typeLabel}`;
      if (group.pages.includes(state.page)) row.classList.add("is-current");
      const badges = [];
      group.pages.slice(0, 4).forEach((page) => {
        badges.push(`<span class="page-badge${page === state.page ? " current" : ""}">${page}</span>`);
      });
      if (group.pages.length > 4) badges.push(`<span class="page-badge more">+${group.pages.length - 4}</span>`);
      row.innerHTML = `<span class="tag-swatch" style="background:${esc(safeColor(group.color))}"></span>`
        + `<span class="tag-name">${esc(group.tag)}</span>`
        + `<span class="tag-type">${esc(group.typeLabel || "")}</span>`
        + `<span class="page-badges">${badges.join("")}</span>`;
      row.addEventListener("click", () => {
        const rep = group.rep;
        if (rep) jumpToTag(rep);
      });
      fragment.appendChild(row);
    }
    if (list.length > limit) {
      const more = document.createElement("div");
      more.className = "empty-note";
      more.textContent = `ほか ${list.length - limit} 件。検索語で絞り込んでください。`;
      fragment.appendChild(more);
    }
    els.tagList.replaceChildren(fragment);
    refreshTagListSelection();
  }

  function updatePageSearch() {
    const query = state.pageSearch.trim().toUpperCase();
    if (els.pageSearchClear) els.pageSearchClear.hidden = !query;
    if (!query) {
      if (els.pageSearchResults) {
        els.pageSearchResults.hidden = true;
        els.pageSearchResults.replaceChildren();
      }
      return;
    }
    const matches = getTagsForPage(state.page).filter((tag) => {
      return String(tag.tag).toUpperCase().includes(query)
        || String(tag.typeLabel || "").toUpperCase().includes(query)
        || String(tag.description || "").toUpperCase().includes(query);
    }).slice(0, 14);
    if (!els.pageSearchResults) return;
    if (!matches.length) {
      els.pageSearchResults.innerHTML = '<div class="search-empty">このページに一致するタグはありません</div>';
      els.pageSearchResults.hidden = false;
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const tag of matches) {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "search-result";
      row.setAttribute("data-tag-id", tag.id);
      row.innerHTML = `<span class="tag-swatch" style="background:${esc(safeColor(tag.color))}"></span>`
        + `<span class="sr-tag">${esc(tag.tag)}</span><span class="sr-type">${esc(tag.typeLabel)}</span>`;
      row.addEventListener("click", () => {
        els.pageSearchResults.hidden = true;
        jumpToTag(tag, { openPopup: true });
      });
      fragment.appendChild(row);
    }
    els.pageSearchResults.replaceChildren(fragment);
    els.pageSearchResults.hidden = false;
  }

  function renderLayers() {
    if (!els.layerPanel) return;
    const pipeCounts = new Map();
    const tagCounts = new Map();
    for (const page of PAGES) {
      for (const pipe of page.pipes || []) {
        pipeCounts.set(pipe.layerId, (pipeCounts.get(pipe.layerId) || 0) + 1);
      }
    }
    for (const tag of getAllTags()) {
      const key = tag.groupId || "unclassified";
      if (!tagCounts.has(key)) tagCounts.set(key, { count: 0, label: groupMeta(key).label, color: groupMeta(key).color });
      tagCounts.get(key).count += 1;
    }

    const html = [];
    html.push('<div class="layer-section"><div class="layer-heading">配管・信号</div>');
    let pipeRows = 0;
    for (const line of LEGEND_LINES) {
      const count = pipeCounts.get(line.id) || 0;
      if (!count) continue;
      pipeRows += 1;
      const checked = state.hiddenPipeLayers.has(line.id) ? "" : " checked";
      const swatch = line.dash === "dashed"
        ? `<span class="layer-swatch" style="background:repeating-linear-gradient(90deg, ${esc(safeColor(line.color))} 0 3px, transparent 3px 6px)"></span>`
        : `<span class="layer-swatch" style="background:${esc(safeColor(line.color))}"></span>`;
      html.push(`<label class="layer-row"><input type="checkbox" data-kind="pipe" data-id="${esc(line.id)}"${checked}>${swatch}<span class="layer-label">${esc(line.label)}</span><span class="layer-count">${count}</span></label>`);
    }
    if (!pipeRows) html.push('<div class="empty-note">配管レイヤーはありません</div>');
    html.push("</div>");

    const groups = Array.from(tagCounts.entries()).sort((a, b) => String(a[1].label).localeCompare(String(b[1].label), "ja"));
    html.push('<div class="layer-section"><div class="layer-heading">機器・タグ</div>');
    if (!groups.length) html.push('<div class="empty-note">タグはありません</div>');
    for (const [groupId, info] of groups) {
      const checked = state.hiddenGroups.has(groupId) ? "" : " checked";
      html.push(`<label class="layer-row"><input type="checkbox" data-kind="group" data-id="${esc(groupId)}"${checked}><span class="layer-swatch dot" style="background:${esc(safeColor(info.color))}"></span><span class="layer-label">${esc(info.label)}</span><span class="layer-count">${info.count}</span></label>`);
    }
    html.push("</div>");
    els.layerPanel.innerHTML = html.join("");
  }

  function renderLegend() {
    if (!els.legendPanel) return;
    const equipmentGroups = new Map();
    for (const entry of LEGEND_EQUIPMENT) {
      if (!equipmentGroups.has(entry.group)) equipmentGroups.set(entry.group, []);
      equipmentGroups.get(entry.group).push(entry);
    }
    const groupNames = Array.from(equipmentGroups.keys()).sort((a, b) => String(a).localeCompare(String(b), "ja"));
    const html = [];
    for (const groupName of groupNames) {
      html.push(`<div class="layer-heading" style="padding-top:7px">${esc(groupName)}</div>`);
      const entries = equipmentGroups.get(groupName).slice().sort((a, b) => a.prefix.localeCompare(b.prefix));
      for (const entry of entries) {
        html.push(`<div class="legend-row" title="${esc(entry.description || entry.type)}"><span class="tag-swatch" style="background:${esc(safeColor(entry.color))}"></span><span class="legend-prefix">${esc(entry.prefix)}</span><span class="legend-label">${esc(entry.label)}</span></div>`);
      }
    }
    html.push('<div class="layer-heading" style="padding-top:9px;border-top:1px solid var(--line-2);margin-top:5px">配管・信号</div>');
    for (const line of LEGEND_LINES) {
      const swatch = line.dash === "dashed"
        ? `<span class="layer-swatch" style="background:repeating-linear-gradient(90deg, ${esc(safeColor(line.color))} 0 3px, transparent 3px 6px)"></span>`
        : `<span class="layer-swatch" style="background:${esc(safeColor(line.color))}"></span>`;
      html.push(`<div class="legend-row" title="${esc(line.description || line.label)}">${swatch}<span class="legend-prefix">${esc(line.label)}</span></div>`);
    }
    els.legendPanel.innerHTML = html.join("");
    if (els.legendCount) els.legendCount.textContent = `${LEGEND_EQUIPMENT.length} 種 / ${LEGEND_LINES.length} ライン`;
  }

  function renderNoteList() {
    if (!els.noteList) return;
    const notes = getAllNotes();
    if (els.noteCount) els.noteCount.textContent = String(notes.length);
    if (!notes.length) {
      els.noteList.innerHTML = '<div class="empty-note">付箋はまだありません。<br>「付箋」を押して図面上の位置をクリックしてください。</div>';
      return;
    }
    const fragment = document.createDocumentFragment();
    for (const note of notes) {
      const row = document.createElement("button");
      row.type = "button";
      row.className = "note-row";
      row.title = note.text;
      const snippet = note.text.replace(/\s+/g, " ").slice(0, 48);
      row.innerHTML = `<span class="note-row-dot" style="background:${esc(safeColor(note.color))}"></span>`
        + `<span class="note-row-text"><span class="note-row-body">${esc(snippet)}</span>`
        + `<span class="note-row-page">P.${note.page}${note.text.length > 48 ? " · …" : ""}</span></span>`;
      row.addEventListener("click", () => jumpToNote(note));
      fragment.appendChild(row);
    }
    els.noteList.replaceChildren(fragment);
  }

  function closePopup() {
    if (!els.detailPopup) return;
    els.detailPopup.hidden = true;
    els.detailPopup.replaceChildren();
    els.detailPopup.removeAttribute("data-tag-id");
    els.detailPopup.removeAttribute("data-pipe-id");
  }

  function openTagPopup(tag) {
    if (!tag) return;
    selectTagById(tag.id, { force: true, keepPopup: true });
    const current = getTagById(tag.id);
    if (!current) return;
    const occurrences = getOccurrences(current.tag);
    const byPage = new Map();
    for (const occ of occurrences) {
      if (!byPage.has(occ.page)) byPage.set(occ.page, []);
      byPage.get(occ.page).push(occ);
    }
    const layer = current.layerId ? LINE_BY_ID.get(current.layerId) : null;
    const specBits = [];
    if (current.spec) {
      if (current.spec.size) specBits.push(`${current.spec.size}"`);
      if (current.spec.service) specBits.push(current.spec.service);
      if (current.spec.number) specBits.push(current.spec.number);
    }
    const pageLinks = Array.from(byPage.entries()).sort((a, b) => a[0] - b[0]).map(([page, list]) => {
      return `<button type="button" class="page-link${page === state.page ? " current" : ""}" data-occ="${esc(list[0].id)}">P.${page}${list.length > 1 ? ` ×${list.length}` : ""}</button>`;
    }).join("");
    const kindText = current.kind === "pipe" ? "配管タグ" : "機器タグ";
    const sourceText = current.source === "manual" ? "手動修正" : "自動抽出";
    const html = `
      <div class="popup-head">
        <div class="popup-title-wrap">
          <div class="popup-kicker"><span class="tag-swatch" style="background:${esc(safeColor(current.color))}"></span>${esc(current.typeLabel)} · ${esc(kindText)} · P.${current.page}</div>
          <div class="popup-title">${esc(current.tag)}</div>
        </div>
        <button class="popup-close" type="button" data-action="close" aria-label="閉じる">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
        </button>
      </div>
      <div class="popup-body">
        <div class="kv-grid">
          <div class="kv-key">種別</div><div class="kv-val">${esc(current.typeLabel)} <span style="color:var(--muted)">(${esc(current.typeGroup)})</span></div>
          <div class="kv-key">タグ名</div><div class="kv-val mono">${esc(current.tag)}</div>
          <div class="kv-key">プレフィックス</div><div class="kv-val mono">${esc(current.prefix || "—")}</div>
          <div class="kv-key">配管種別</div><div class="kv-val">${esc(current.layerLabel || (layer ? layer.label : "—"))}</div>
          <div class="kv-key">仕様</div><div class="kv-val mono">${esc(specBits.length ? specBits.join(" / ") : "—")}</div>
          <div class="kv-key">抽出</div><div class="kv-val">${esc(sourceText)}</div>
        </div>
        <div class="popup-section">
          <div class="popup-label">説明・レジェンド</div>
          <div class="popup-text">${esc(current.description || "—")}</div>
        </div>
        <div class="popup-section">
          <div class="popup-label">メモ <span style="font-weight:400">（自動保存）</span></div>
          <textarea class="memo-input" data-memo="tag" placeholder="この機器・配管に関するメモを入力…">${esc(current.memo || "")}</textarea>
          <div class="memo-status" data-memo-status></div>
        </div>
        <div class="popup-section">
          <div class="popup-label">このタグの出現ページ</div>
          <div class="page-links">${pageLinks || '<span class="popup-text">—</span>'}</div>
        </div>
        <div class="popup-actions">
          <button class="btn primary" type="button" data-action="edit">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
            編集
          </button>
          <button class="btn" type="button" data-action="focus">拡大表示</button>
          ${current.pipeId ? '<button class="btn" type="button" data-action="pipe">配管を強調</button>' : ""}
          <button class="btn danger" type="button" data-action="delete">削除</button>
        </div>
      </div>`;
    els.detailPopup.innerHTML = html;
    els.detailPopup.setAttribute("data-tag-id", current.id);
    els.detailPopup.hidden = false;
    els.detailPopup.scrollTop = 0;

    const memo = els.detailPopup.querySelector('[data-memo="tag"]');
    const status = els.detailPopup.querySelector("[data-memo-status]");
    if (memo) {
      memo.addEventListener("input", () => {
        clearTimeout(popupMemoTimer);
        if (status) status.textContent = "入力中…";
        popupMemoTimer = setTimeout(() => {
          setTagMemo(current.id, memo.value);
          if (status) status.textContent = "保存しました";
        }, 260);
      });
    }
    els.detailPopup.querySelectorAll("[data-action]").forEach((button) => {
      button.addEventListener("click", () => {
        const action = button.getAttribute("data-action");
        if (action === "close") closePopup();
        else if (action === "edit") { closePopup(); openEditTagModal(getTagById(current.id) || current); }
        else if (action === "delete") deleteTag(current.id);
        else if (action === "focus") centerOnBBox(getTagBBox(getTagById(current.id) || current), 2.4);
        else if (action === "pipe" && current.pipeId) drawPipeHighlight(current.pipeId);
      });
    });
    els.detailPopup.querySelectorAll("[data-occ]").forEach((button) => {
      button.addEventListener("click", () => {
        const id = button.getAttribute("data-occ");
        const target = getTagById(id);
        if (target) jumpToTag(target, { openPopup: true });
      });
    });
  }

  function openPipePopup(pipe) {
    if (!pipe) return;
    selectPipeById(pipe.id, { force: true, keepPopup: true });
    const line = LINE_BY_ID.get(pipe.layerId);
    const related = getTagsForPage(state.page).filter((tag) => tag.pipeId === pipe.id);
    const relatedLinks = related.map((tag) => `<button type="button" class="page-link" data-related="${esc(tag.id)}">${esc(tag.tag)}</button>`).join("");
    const dashText = pipe.dash ? `破線 (${pipe.dash})` : "実線";
    const html = `
      <div class="popup-head">
        <div class="popup-title-wrap">
          <div class="popup-kicker"><span class="tag-swatch" style="background:${esc(safeColor(pipe.layerColor))}"></span>配管 · P.${state.page}</div>
          <div class="popup-title" style="font-family:inherit;font-size:16px">${esc(pipe.layerLabel)}</div>
        </div>
        <button class="popup-close" type="button" data-action="close" aria-label="閉じる">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
        </button>
      </div>
      <div class="popup-body">
        <div class="kv-grid">
          <div class="kv-key">配管種別</div><div class="kv-val">${esc(pipe.layerLabel)}</div>
          <div class="kv-key">レイヤーID</div><div class="kv-val mono">${esc(pipe.layerId)}</div>
          <div class="kv-key">線種</div><div class="kv-val">${esc(dashText)}</div>
          <div class="kv-key">線幅</div><div class="kv-val mono">${esc(String(pipe.width))} pt</div>
          <div class="kv-key">ページ</div><div class="kv-val">P.${state.page}</div>
        </div>
        <div class="popup-section">
          <div class="popup-label">説明・レジェンド</div>
          <div class="popup-text">${esc(line ? (line.description || line.label) : "配管ライン")}</div>
        </div>
        <div class="popup-section">
          <div class="popup-label">メモ <span style="font-weight:400">（自動保存）</span></div>
          <textarea class="memo-input" data-memo="pipe" placeholder="この配管に関するメモを入力…">${esc(state.pipeMemos[pipe.id] || "")}</textarea>
          <div class="memo-status" data-memo-status></div>
        </div>
        ${related.length ? `<div class="popup-section"><div class="popup-label">関連するライン番号</div><div class="page-links">${relatedLinks}</div></div>` : ""}
        <div class="popup-actions">
          <button class="btn primary" type="button" data-action="focus">拡大表示</button>
          <button class="btn" type="button" data-action="close">閉じる</button>
        </div>
      </div>`;
    els.detailPopup.innerHTML = html;
    els.detailPopup.setAttribute("data-pipe-id", pipe.id);
    els.detailPopup.hidden = false;
    els.detailPopup.scrollTop = 0;
    const memo = els.detailPopup.querySelector('[data-memo="pipe"]');
    const status = els.detailPopup.querySelector("[data-memo-status]");
    if (memo) {
      memo.addEventListener("input", () => {
        clearTimeout(popupMemoTimer);
        if (status) status.textContent = "入力中…";
        popupMemoTimer = setTimeout(() => {
          setPipeMemo(pipe.id, memo.value);
          if (status) status.textContent = "保存しました";
        }, 260);
      });
    }
    els.detailPopup.querySelectorAll("[data-action]").forEach((button) => {
      button.addEventListener("click", () => {
        const action = button.getAttribute("data-action");
        if (action === "close") closePopup();
        else if (action === "focus") centerOnBBox(pipe.bbox, 2.2);
      });
    });
    els.detailPopup.querySelectorAll("[data-related]").forEach((button) => {
      button.addEventListener("click", () => {
        const target = getTagById(button.getAttribute("data-related"));
        if (target) jumpToTag(target, { openPopup: true });
      });
    });
  }

  function setTagMemo(tagId, text) {
    const added = findAddedTag(tagId);
    if (added) added.memo = text;
    else state.updates[tagId] = { ...(state.updates[tagId] || {}), memo: text };
    markDirty();
  }

  function setPipeMemo(pipeId, text) {
    state.pipeMemos[pipeId] = text;
    markDirty();
  }

  function showNoteTooltip(marker, note) {
    if (!els.noteTooltip || !marker || !note) return;
    els.noteTooltip.textContent = note.text || "（空の付箋）";
    els.noteTooltip.hidden = false;
    const rect = marker.getBoundingClientRect();
    const tip = els.noteTooltip.getBoundingClientRect();
    let left = rect.left + rect.width / 2 - tip.width / 2;
    let top = rect.top - tip.height - 10;
    left = clamp(left, 8, window.innerWidth - tip.width - 8);
    if (top < 8) top = rect.bottom + 10;
    els.noteTooltip.style.left = left + "px";
    els.noteTooltip.style.top = top + "px";
  }

  function hideNoteTooltip() {
    if (els.noteTooltip) els.noteTooltip.hidden = true;
  }
