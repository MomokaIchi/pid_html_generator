  function closeModal() {
    if (els.modalRoot) els.modalRoot.replaceChildren();
  }

  function showModal(html, onReady) {
    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.innerHTML = html;
    els.modalRoot.replaceChildren(backdrop);
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) closeModal();
    });
    backdrop.querySelectorAll("[data-close]").forEach((button) => {
      button.addEventListener("click", closeModal);
    });
    if (onReady) onReady(backdrop);
    const focusTarget = backdrop.querySelector("[autofocus]");
    if (focusTarget) setTimeout(() => { try { focusTarget.focus(); } catch (error) { /* ignore */ } }, 30);
    return backdrop;
  }

  function typeOptionsHtml(selected) {
    const groups = new Map();
    for (const entry of LEGEND_EQUIPMENT) {
      if (!groups.has(entry.group)) groups.set(entry.group, []);
      groups.get(entry.group).push(entry);
    }
    const groupNames = Array.from(groups.keys()).sort((a, b) => String(a).localeCompare(String(b), "ja"));
    let html = `<option value="pipe"${selected === "pipe" ? " selected" : ""}>配管ライン</option>`;
    for (const groupName of groupNames) {
      const entries = groups.get(groupName).slice().sort((a, b) => a.prefix.localeCompare(b.prefix));
      html += `<optgroup label="${esc(groupName)}">`;
      for (const entry of entries) {
        html += `<option value="${esc(entry.typeId)}"${selected === entry.typeId ? " selected" : ""}>${esc(entry.label)} — ${esc(entry.type)}</option>`;
      }
      html += "</optgroup>";
    }
    html += `<option value="unclassified"${selected === "unclassified" ? " selected" : ""}>未分類</option>`;
    return html;
  }

  function openEditTagModal(tag, options = {}) {
    if (!tag) return;
    const isDraft = Boolean(options.isDraft);
    const meta = typeMeta(tag.typeId);
    const title = isDraft ? "タグを追加" : "タグを編集";
    const subtitle = isDraft ? `P.${state.page} の指定位置` : `P.${tag.page} · ${tag.typeLabel}`;
    const html = `
      <div class="modal" role="dialog" aria-modal="true" aria-label="${esc(title)}">
        <div class="modal-head">
          <div>
            <div class="modal-title">${esc(title)}</div>
            <div class="modal-sub">${esc(subtitle)}</div>
          </div>
          <button class="popup-close" type="button" data-close aria-label="閉じる">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="field">
            <label for="editTagName">タグ名</label>
            <input id="editTagName" type="text" value="${esc(tag.tag)}" autofocus spellcheck="false">
            <div class="field-hint">OCR 結果やシンボル認識結果を手動で修正できます。</div>
          </div>
          <div class="field">
            <label for="editTagType">種別</label>
            <select id="editTagType">${typeOptionsHtml(tag.typeId)}</select>
          </div>
          <div class="field">
            <label for="editTagDesc">説明・レジェンド情報</label>
            <textarea id="editTagDesc" rows="3">${esc(tag.description || "")}</textarea>
          </div>
          <div class="field">
            <label for="editTagMemo">メモ</label>
            <textarea id="editTagMemo" rows="3" placeholder="詳細ポップアップに表示するメモ">${esc(tag.memo || "")}</textarea>
          </div>
          <div class="field-hint" id="editTagError" style="color:var(--danger)"></div>
        </div>
        <div class="modal-foot">
          ${isDraft ? "" : '<button class="btn danger" type="button" id="editTagDelete">削除</button><span class="spacer"></span>'}
          <button class="btn" type="button" data-close>キャンセル</button>
          <button class="btn primary" type="button" id="editTagSave">保存</button>
        </div>
      </div>`;
    showModal(html, (root) => {
      const nameInput = root.querySelector("#editTagName");
      const typeSelect = root.querySelector("#editTagType");
      const descInput = root.querySelector("#editTagDesc");
      const memoInput = root.querySelector("#editTagMemo");
      const error = root.querySelector("#editTagError");
      let previousMeta = meta;
      typeSelect.addEventListener("change", () => {
        const nextMeta = typeMeta(typeSelect.value);
        if (!descInput.value.trim() || descInput.value === previousMeta.description) {
          descInput.value = nextMeta.description || "";
        }
        previousMeta = nextMeta;
      });
      const save = () => {
        const name = nameInput.value.trim();
        if (!name) {
          if (error) error.textContent = "タグ名を入力してください。";
          nameInput.focus();
          return;
        }
        const nextMeta = typeMeta(typeSelect.value);
        const patch = {
          tag: name,
          kind: nextMeta.typeId === "pipe" ? "pipe" : "equipment",
          typeId: nextMeta.typeId,
          typeLabel: nextMeta.typeLabel,
          typeGroup: nextMeta.typeGroup,
          groupId: nextMeta.groupId,
          color: nextMeta.color,
          description: descInput.value,
          memo: memoInput.value,
        };
        let targetId = tag.id;
        if (isDraft) {
          const created = normalizeAddedTag({
            ...tag, ...patch, source: "manual",
            prefix: inferPrefix(name),
          });
          if (created) {
            state.added.push(created);
            targetId = created.id;
          }
        } else {
          const added = findAddedTag(tag.id);
          if (added) Object.assign(added, patch, { prefix: added.prefix || inferPrefix(name) });
          else state.updates[tag.id] = { ...(state.updates[tag.id] || {}), ...patch, prefix: state.updates[tag.id]?.prefix || BASE_TAGS.get(tag.id)?.prefix || inferPrefix(name) };
        }
        state.hiddenGroups.delete(nextMeta.groupId);
        closeModal();
        syncPageTags();
        applyLayerVisibility();
        renderTagList();
        renderLayers();
        updatePageSearch();
        markDirty();
        updateUI();
        const saved = getTagById(targetId);
        if (saved) {
          selectTagById(saved.id, { force: true, keepPopup: true });
          centerOnBBox(getTagBBox(saved));
          openTagPopup(saved);
        }
        showToast(isDraft ? "タグを追加しました" : "タグを保存しました", "ok");
      };
      root.querySelector("#editTagSave").addEventListener("click", save);
      if (!isDraft) {
        root.querySelector("#editTagDelete").addEventListener("click", () => deleteTag(tag.id));
      }
      root.addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
          event.preventDefault();
          save();
        }
      });
    });
  }

  function inferPrefix(name) {
    const match = String(name || "").toUpperCase().match(/^([A-Z]{1,5})/);
    return match ? match[1] : "";
  }

  function openAddTagModal(point) {
    const x = Number(point?.x || currentPage?.width / 2 || 0);
    const y = Number(point?.y || currentPage?.height / 2 || 0);
    const draft = normalizeAddedTag({
      id: uid("tg"),
      page: state.page,
      tag: "NEW-001",
      kind: "equipment",
      typeId: "unclassified",
      description: "手動で追加したタグ",
      memo: "",
      x, y,
      bbox: [x, y - 10, x + 52, y + 2],
      size: 9,
      angle: 0,
      source: "manual",
    });
    openEditTagModal(draft, { isDraft: true });
  }

  function deleteTag(tagId) {
    const tag = getTagById(tagId);
    if (!tag) return;
    if (!window.confirm(`「${tag.tag}」を削除しますか？\nこの操作は修正データに保存されます。`)) return;
    const addedIndex = state.added.findIndex((item) => item.id === tagId);
    if (addedIndex >= 0) state.added.splice(addedIndex, 1);
    else {
      state.deleted.add(tagId);
      delete state.updates[tagId];
    }
    closePopup();
    clearSelection();
    syncPageTags();
    applyLayerVisibility();
    renderTagList();
    renderLayers();
    updatePageSearch();
    markDirty();
    updateUI();
    showToast("タグを削除しました");
  }

  const NOTE_COLORS = ["#f59e0b", "#ef4444", "#3b82f6", "#10b981", "#8b5cf6", "#64748b"];

  function openNoteModal(note, point) {
    const editing = Boolean(note);
    const x = editing ? note.x : Number(point?.x || 0);
    const y = editing ? note.y : Number(point?.y || 0);
    let selectedColor = editing ? note.color : NOTE_COLORS[0];
    const colorHtml = NOTE_COLORS.map((color) => {
      const active = color === selectedColor ? " active" : "";
      return `<button type="button" class="color-dot${active}" data-note-color="${esc(color)}" style="background:${esc(color)}" aria-label="色 ${esc(color)}"></button>`;
    }).join("");
    const html = `
      <div class="modal" role="dialog" aria-modal="true" aria-label="${editing ? "付箋を編集" : "付箋を追加"}">
        <div class="modal-head">
          <div>
            <div class="modal-title">${editing ? "付箋を編集" : "付箋を追加"}</div>
            <div class="modal-sub">P.${editing ? note.page : state.page} · 図面上のメモ</div>
          </div>
          <button class="popup-close" type="button" data-close aria-label="閉じる">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="field">
            <label for="noteText">メモ内容</label>
            <textarea id="noteText" rows="5" autofocus placeholder="例: 次回点検時にバルブを確認">${esc(editing ? note.text : "")}</textarea>
            <div class="field-hint" id="noteError" style="color:var(--danger)"></div>
          </div>
          <div class="field">
            <label>色</label>
            <div class="color-row">${colorHtml}</div>
          </div>
        </div>
        <div class="modal-foot">
          ${editing ? '<button class="btn danger" type="button" id="noteDelete">削除</button><span class="spacer"></span>' : ""}
          <button class="btn" type="button" data-close>キャンセル</button>
          <button class="btn primary" type="button" id="noteSave">保存</button>
        </div>
      </div>`;
    showModal(html, (root) => {
      const textInput = root.querySelector("#noteText");
      const error = root.querySelector("#noteError");
      root.querySelectorAll("[data-note-color]").forEach((button) => {
        button.addEventListener("click", () => {
          selectedColor = button.getAttribute("data-note-color");
          root.querySelectorAll("[data-note-color]").forEach((item) => item.classList.toggle("active", item === button));
        });
      });
      const save = () => {
        const text = textInput.value.trim();
        if (!text) {
          if (error) error.textContent = "メモ内容を入力してください。";
          textInput.focus();
          return;
        }
        const now = new Date().toISOString();
        if (editing) {
          note.text = text;
          note.color = selectedColor;
          note.updatedAt = now;
        } else {
          state.notes.push({
            id: uid("nt"), page: state.page, x, y, text, color: selectedColor,
            createdAt: now, updatedAt: now,
          });
        }
        closeModal();
        renderNotes();
        renderNoteList();
        markDirty();
        showToast(editing ? "付箋を更新しました" : "付箋を追加しました", "ok");
        const targetNote = editing ? note : state.notes[state.notes.length - 1];
        if (targetNote) centerOnBBox([targetNote.x - 8, targetNote.y - 42, targetNote.x + 8, targetNote.y + 8]);
      };
      root.querySelector("#noteSave").addEventListener("click", save);
      if (editing) {
        root.querySelector("#noteDelete").addEventListener("click", () => {
          if (!window.confirm("この付箋を削除しますか？")) return;
          state.notes = state.notes.filter((item) => item.id !== note.id);
          closeModal();
          renderNotes();
          renderNoteList();
          markDirty();
          showToast("付箋を削除しました");
        });
      }
      root.addEventListener("keydown", (event) => {
        if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
          event.preventDefault();
          save();
        }
      });
    });
  }

  function openHelpModal() {
    const rows = [
      ["ドラッグ / 中ボタンドラッグ", "図面をパン"],
      ["ホイール", "カーソル位置を中心にズーム"],
      ["タグをクリック", "強調表示（再クリックで解除）"],
      ["タグをダブルクリック", "詳細ポップアップ"],
      ["E", "編集モード"],
      ["N", "付箋モード"],
      ["/", "タグ検索へフォーカス"],
      ["0", "全体表示"],
      ["+ / -", "ズームイン / アウト"],
      ["← / →", "前 / 次のページ"],
      ["Esc", "ポップアップ・モードを閉じる"],
    ];
    const html = `
      <div class="modal" role="dialog" aria-modal="true" aria-label="使い方">
        <div class="modal-head">
          <div>
            <div class="modal-title">使い方・ショートカット</div>
            <div class="modal-sub">P&ID インタラクティブビューア</div>
          </div>
          <button class="popup-close" type="button" data-close aria-label="閉じる">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6 6 18"/></svg>
          </button>
        </div>
        <div class="modal-body">
          <div class="kv-grid" style="grid-template-columns:170px minmax(0,1fr)">
            ${rows.map(([key, value]) => `<div class="kv-key">${esc(key)}</div><div class="kv-val">${esc(value)}</div>`).join("")}
          </div>
          <div class="popup-section">
            <div class="popup-label">オフライン・プライバシー</div>
            <div class="popup-text">この HTML は完全に自己完結しています。PDF・画像・タグ・コメントを外部サーバーへ送信する処理はなく、外部 AI API も使用しません。修正とコメントはブラウザ内に保存され、「データ」メニューから JSON として書き出せます。</div>
          </div>
        </div>
        <div class="modal-foot"><button class="btn primary" type="button" data-close>閉じる</button></div>
      </div>`;
    showModal(html);
  }

  function exportEditsFile() {
    const payload = serializeEdits();
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `pid-edits-${DATA.docId || "document"}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    showToast("修正・コメントを書き出しました", "ok");
  }

  async function importEditsFile(file) {
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      if (!parsed || typeof parsed !== "object") throw new Error("invalid");
      if (parsed.docId && DATA.docId && parsed.docId !== DATA.docId) {
        if (!window.confirm("別の図面用の修正データの可能性があります。読み込みを続けますか？")) return;
      }
      if (!window.confirm("現在のローカル修正を、読み込んだデータで置き換えますか？")) return;
      applyEditsToState(parsed, { keepSearch: true });
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(serializeEdits())); } catch (error) { /* ignore */ }
      goToPage(state.page, { fit: false, keepModes: true });
      renderAll();
      showToast("修正データを読み込みました", "ok");
    } catch (error) {
      showToast("修正データの読み込みに失敗しました。JSON を確認してください。", "error", 4200);
    }
  }

  function resetLocalEdits() {
    if (!window.confirm("ローカルに保存された修正とコメントを破棄して、組み込みの状態に戻しますか？")) return;
    try { localStorage.removeItem(STORAGE_KEY); } catch (error) { /* ignore */ }
    applyEditsToState(DATA.initialEdits || {}, { keepSearch: true });
    state.dirty = false;
    goToPage(state.page, { fit: false, keepModes: true });
    renderAll();
    showToast("ローカル修正をリセットしました");
  }

  function renderAll() {
    renderTagList();
    renderLayers();
    renderLegend();
    renderNoteList();
    updatePageSearch();
    updateUI();
    els.tagSearch.value = state.globalSearch;
    updateScopeButtons();
  }

  function updateScopeButtons() {
    $$(".chip-toggle").forEach((button) => {
      button.classList.toggle("active", button.getAttribute("data-scope") === state.scope);
    });
  }

  function toggleEditMode() {
    state.editMode = !state.editMode;
    if (state.editMode) {
      state.addMode = false;
      state.noteMode = false;
      showToast("編集モード: タグをクリックすると名前・種別を修正できます");
    }
    updateUI();
  }

  function toggleAddMode() {
    state.addMode = !state.addMode;
    if (state.addMode) {
      state.noteMode = false;
      showToast("タグ追加: 図面上の位置をクリックしてください");
    }
    updateUI();
  }

  function toggleNoteMode() {
    state.noteMode = !state.noteMode;
    if (state.noteMode) {
      state.addMode = false;
      showToast("付箋: 図面上の位置をクリックしてください");
    }
    updateUI();
  }

  function isTypingTarget(target) {
    if (!target || !(target instanceof Element)) return false;
    return Boolean(target.closest("input, textarea, select, [contenteditable='true']"));
  }

  function handleGlobalKeydown(event) {
    if (event.key === "Escape") {
      if (els.modalRoot && els.modalRoot.childElementCount) {
        closeModal();
        event.preventDefault();
        return;
      }
      if (els.detailPopup && !els.detailPopup.hidden) {
        closePopup();
        event.preventDefault();
        return;
      }
      if (state.addMode || state.noteMode) {
        state.addMode = false;
        state.noteMode = false;
        updateUI();
        event.preventDefault();
        return;
      }
      if (state.selected) {
        clearSelection();
        event.preventDefault();
      }
      return;
    }
    if (isTypingTarget(event.target)) return;
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const key = event.key;
    if (key === "e" || key === "E") { event.preventDefault(); toggleEditMode(); }
    else if (key === "n" || key === "N") { event.preventDefault(); toggleNoteMode(); }
    else if (key === "/") { event.preventDefault(); els.tagSearch.focus(); els.tagSearch.select(); }
    else if (key === "0") { event.preventDefault(); fitPage(); }
    else if (key === "+" || key === "=") { event.preventDefault(); zoomBy(1.2); }
    else if (key === "-" || key === "_") { event.preventDefault(); zoomBy(1 / 1.2); }
    else if (key === "ArrowLeft" || key === "PageUp") { event.preventDefault(); if (state.page > 1) goToPage(state.page - 1); }
    else if (key === "ArrowRight" || key === "PageDown") { event.preventDefault(); if (state.page < PAGES.length) goToPage(state.page + 1); }
  }

  function bindEvents() {
    els.prevPage.addEventListener("click", () => { if (state.page > 1) goToPage(state.page - 1); });
    els.nextPage.addEventListener("click", () => { if (state.page < PAGES.length) goToPage(state.page + 1); });
    els.pageInput.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        goToPage(Number(els.pageInput.value) || 1);
        els.pageInput.blur();
      }
    });
    els.pageInput.addEventListener("change", () => goToPage(Number(els.pageInput.value) || 1));
    els.pageInput.addEventListener("focus", () => els.pageInput.select());

    els.zoomIn.addEventListener("click", () => zoomBy(1.22));
    els.zoomOut.addEventListener("click", () => zoomBy(1 / 1.22));
    els.fitBtn.addEventListener("click", fitPage);
    els.zoomLabel.addEventListener("click", fitPage);
    els.fabZoomIn.addEventListener("click", () => zoomBy(1.22));
    els.fabZoomOut.addEventListener("click", () => zoomBy(1 / 1.22));
    els.fabFit.addEventListener("click", fitPage);

    els.pageSearch.addEventListener("input", () => {
      state.pageSearch = els.pageSearch.value;
      updatePageSearch();
    });
    els.pageSearch.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        const first = els.pageSearchResults.querySelector("[data-tag-id]");
        if (first) first.click();
      } else if (event.key === "Escape") {
        els.pageSearchResults.hidden = true;
      }
    });
    els.pageSearchClear.addEventListener("click", () => {
      els.pageSearch.value = "";
      state.pageSearch = "";
      updatePageSearch();
      els.pageSearch.focus();
    });

    els.editToggle.addEventListener("click", toggleEditMode);
    els.addTagBtn.addEventListener("click", toggleAddMode);
    els.noteBtn.addEventListener("click", toggleNoteMode);

    els.tagSearch.addEventListener("input", () => {
      state.globalSearch = els.tagSearch.value;
      renderTagList();
    });
    $$(".chip-toggle").forEach((button) => {
      button.addEventListener("click", () => {
        state.scope = button.getAttribute("data-scope") === "page" ? "page" : "all";
        updateScopeButtons();
        renderTagList();
        persist();
      });
    });
    els.showAllLayers.addEventListener("click", () => {
      state.hiddenPipeLayers.clear();
      state.hiddenGroups.clear();
      applyLayerVisibility();
      renderLayers();
      updateUI();
      persist();
    });
    els.layerPanel.addEventListener("change", (event) => {
      const input = event.target.closest("input[data-kind]");
      if (!input) return;
      const kind = input.getAttribute("data-kind");
      const id = input.getAttribute("data-id");
      if (kind === "pipe") {
        if (input.checked) state.hiddenPipeLayers.delete(id);
        else state.hiddenPipeLayers.add(id);
      } else if (kind === "group") {
        if (input.checked) state.hiddenGroups.delete(id);
        else state.hiddenGroups.add(id);
      }
      applyLayerVisibility();
      updateUI();
      persist();
    });

    els.sidebarToggle.addEventListener("click", () => document.body.classList.toggle("sidebar-open"));

    els.viewport.addEventListener("click", handleViewerClick);
    els.viewport.addEventListener("dblclick", handleViewerDblClick);
    els.viewport.addEventListener("pointerdown", (event) => { hideNoteTooltip(); handlePointerDown(event); });
    els.viewport.addEventListener("pointermove", handlePointerMove);
    els.viewport.addEventListener("pointerup", handlePointerUp);
    els.viewport.addEventListener("pointercancel", handlePointerUp);
    els.viewport.addEventListener("wheel", handleWheel, { passive: false });
    els.viewport.addEventListener("keydown", handleViewerKeydown);
    els.viewport.addEventListener("pointerover", (event) => {
      const marker = event.target.closest(".note-marker");
      if (!marker) return;
      const note = state.notes.find((item) => item.id === marker.getAttribute("data-note-id"));
      if (note) showNoteTooltip(marker, note);
    });
    els.viewport.addEventListener("pointerout", (event) => {
      const marker = event.target.closest(".note-marker");
      if (marker && !marker.contains(event.relatedTarget)) hideNoteTooltip();
    });

    els.detailPopup.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closePopup();
    });

    els.exportEdits.addEventListener("click", () => { els.dataMenu.open = false; exportEditsFile(); });
    els.importEdits.addEventListener("click", () => { els.dataMenu.open = false; els.importFile.click(); });
    els.resetEdits.addEventListener("click", () => { els.dataMenu.open = false; resetLocalEdits(); });
    els.helpBtn.addEventListener("click", () => { els.dataMenu.open = false; openHelpModal(); });
    els.importFile.addEventListener("change", async () => {
      const file = els.importFile.files && els.importFile.files[0];
      els.importFile.value = "";
      await importEditsFile(file);
    });

    document.addEventListener("keydown", handleGlobalKeydown);
    document.addEventListener("click", (event) => {
      if (els.dataMenu.open && !els.dataMenu.contains(event.target)) els.dataMenu.open = false;
      if (!els.pageSearchWrap.contains(event.target)) els.pageSearchResults.hidden = true;
      if (window.innerWidth <= 940 && document.body.classList.contains("sidebar-open")) {
        if (!document.querySelector(".sidebar").contains(event.target) && !els.sidebarToggle.contains(event.target)) {
          document.body.classList.remove("sidebar-open");
        }
      }
    });
    window.addEventListener("resize", debounce(() => {
      if (state.autoFit) fitPage();
      else applyTransform();
    }, 120));
    window.addEventListener("beforeunload", () => {
      if (!storageAvailable) return;
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(serializeEdits())); } catch (error) { /* ignore */ }
    });
  }

  function init() {
    setDocInfo();
    if (!PAGES.length) {
      els.viewport.innerHTML = '<div class="empty-note" style="margin:40px auto;max-width:420px">ページがありません。PDF の変換結果を確認してください。</div>';
      return;
    }
    bindEvents();
    renderLegend();
    renderLayers();
    renderNoteList();
    updateScopeButtons();
    goToPage(1, { fit: true });
    renderAll();
    if (!storageAvailable) {
      showToast("ブラウザのローカル保存を利用できません。修正データを書き出してください。", "error", 5200);
    }
  }

  init();
})();
