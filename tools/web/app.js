/* Smithbox Localization Tool - Frontend */
(function () {
  "use strict";

  const t = function (key) { return window.I18N.t(key); };

  const state = {
    config: null,
    categories: [],
    aliasFiles: [],
    stats: null,
    memory: null,
    baseline: null,
    selectedCategory: null,
    activeAction: null,
    task: null,
    importPath: "",
    qaPath: "",
  };

  const PAGE_KEYS = {
    overview: "overview",
    version: "version",
    export: "export",
    translate: "translate",
    package: "package",
    qa: "qa",
    settings: "settings",
  };

  // ------------------------------------------------------------ Utils
  function h(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (key) {
        if (key === "class") node.className = attrs[key];
        else if (key === "text") node.textContent = attrs[key];
        else if (key === "html") node.innerHTML = attrs[key];
        else if (key.indexOf("on") === 0) node.addEventListener(key.slice(2), attrs[key]);
        else if (attrs[key] !== null && attrs[key] !== undefined) node.setAttribute(key, attrs[key]);
      });
    }
    (children || []).forEach(function (child) {
      if (child === null || child === undefined) return;
      node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
    });
    return node;
  }

  function money(value) {
    return (value || 0).toLocaleString("zh-CN");
  }

  function pct(done, total) {
    if (!total) return "0.00%";
    return ((100 * done) / total).toFixed(2) + "%";
  }

  function $(id) {
    return document.getElementById(id);
  }

  function clear(node, fallback) {
    node.innerHTML = "";
    if (fallback) node.appendChild(h("p", { class: "muted", text: fallback }));
  }

  let toastTimer = null;
  function toast(message, isError) {
    const node = $("toast");
    node.textContent = message;
    node.className = "toast is-show" + (isError ? " is-error" : "");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      node.className = "toast";
    }, 3200);
  }

  function api() {
    return window.pywebview && window.pywebview.api;
  }

  function call(method) {
    const args = Array.prototype.slice.call(arguments, 1);
    if (!api()) return Promise.resolve({ ok: false, error: "API not ready" });
    return api()[method].apply(api(), args).then(function (result) {
      if (result && result.ok === false) {
        toast(result.error || "Operation failed", true);
      }
      return result;
    }).catch(function (error) {
      toast(String(error), true);
      return { ok: false, error: String(error) };
    });
  }

  // ------------------------------------------------------------ Navigation
  function goto(page) {
    document.querySelectorAll(".nav-item").forEach(function (item) {
      item.classList.toggle("is-active", item.dataset.page === page);
    });
    document.querySelectorAll(".page").forEach(function (section) {
      section.classList.toggle("is-active", section.id === "page-" + page);
    });
    const key = PAGE_KEYS[page];
    $("page-title").textContent = t("page." + key + ".title");
    $("page-sub").textContent = t("page." + key + ".sub");
    document.querySelector(".scroller").scrollTop = 0;
  }

  // ------------------------------------------------------------ Overview
  function renderStats() {
    const grid = $("stat-grid");
    grid.innerHTML = "";
    if (!state.stats) {
      grid.appendChild(h("div", { class: "stat-card" }, [
        h("div", { class: "stat-label", text: t("overview.loading") }),
        h("div", { class: "stat-value", text: "--" }),
      ]));
      return;
    }
    state.categories.forEach(function (category) {
      const item = state.stats.stats[category.id];
      if (!item) return;
      const card = h("div", { class: "stat-card", onclick: function () { loadCategory(category.id); } }, [
        h("div", { class: "stat-label" }, [h("span", { text: category.label }), h("span", { text: pct(item.done, item.total) })]),
        h("div", { class: "stat-value" }, [document.createTextNode(money(item.done)), h("span", { text: "/ " + money(item.total) })]),
        h("div", { class: "stat-meta" }, [
          h("span", {}, [document.createTextNode(t("table.missing") + " "), h("b", { text: money(item.missing) })]),
          h("span", {}, [document.createTextNode("Skip "), h("b", { text: money(item.skip) })]),
          h("span", {}, [document.createTextNode("Mod "), h("b", { text: money(item.extra) })]),
        ]),
        h("div", { class: "bar" }, [h("i", { style: "width:" + (item.total ? (100 * item.done) / item.total : 0) + "%" })]),
      ]);
      grid.appendChild(card);
    });
  }

  function loadCategory(categoryId) {
    state.selectedCategory = categoryId;
    const box = $("file-table");
    clear(box, t("overview.loading"));
    call("category_files", categoryId).then(function (result) {
      if (!result || !result.ok) return;
      const rows = result.stats.per_file.slice().sort(function (a, b) { return b.missing - a.missing; });
      const table = h("table", { class: "table" }, [
        h("thead", {}, [h("tr", {}, [t("table.file"), t("table.total"), t("table.done"), t("table.missing"), t("table.status")].map(function (name, index) {
          return h("th", { class: index ? "num" : "", text: name });
        }))]),
        h("tbody", {}, rows.slice(0, 200).map(function (row) {
          return h("tr", {}, [
            h("td", { class: "file", text: row.name }),
            h("td", { class: "num", text: money(row.total) }),
            h("td", { class: "num ok", text: money(row.done) }),
            h("td", { class: "num " + (row.missing ? "warn" : ""), text: money(row.missing) }),
            h("td", {}, [row.new_file ? h("span", { class: "tag tag-new", text: t("status.newFile") }) : h("span", { class: "tag", text: t("status.synced") })]),
          ]);
        })),
      ]);
      const label = state.categories.find(function (c) { return c.id === categoryId; });
      box.innerHTML = "";
      box.appendChild(h("p", { class: "muted", text: (label ? label.label : categoryId) + ": " + rows.length + " files (showing up to 200)" }));
      box.appendChild(h("div", { class: "table-wrap" }, [table]));
    });
  }

  // ------------------------------------------------------------ Version Check
  function renderCheck(result) {
    const box = $("check-result");
    box.innerHTML = "";
    const summary = result.summary || {};
    $("check-hint").textContent = (result.old_generated || "-") + " → " + (result.current || "-");
    box.appendChild(h("div", { class: "kv" }, [
      h("dt", { text: t("check.newEntries") }), h("dd", { text: money(summary.new) + " (" + money(summary.new_files) + " files)" }),
      h("dt", { text: t("check.changedEntries") }), h("dd", { text: money(summary.changed) }),
      h("dt", { text: t("check.removedEntries") }), h("dd", { text: money(summary.removed) + " (" + money(summary.removed_files) + " files)" }),
      h("dt", { text: t("check.detailDir") }), h("dd", {}, [h("span", { class: "path", text: result.path, onclick: function () { call("open_path", result.path); } })]),
    ]));

    const blocks = [];
    state.categories.forEach(function (category) {
      const entry = (result.categories || {})[category.id];
      if (!entry) return;
      const counts = entry.counts || {};
      const newFiles = entry.new_files || [];
      const files = Object.keys(entry.files || {});
      if (!newFiles.length && !files.length && !(entry.removed_files || []).length) return;
      const items = [];
      if (newFiles.length) {
        items.push(h("p", { class: "muted", text: t("check.newFiles") + ": " + newFiles.map(function (f) { return f.name + "(" + f.units + ")"; }).join(", ") }));
      }
      if (files.length) {
        const table = h("table", { class: "table" }, [
          h("thead", {}, [h("tr", {}, [t("table.file"), "New", "Changed", "Removed"].map(function (name, index) {
            return h("th", { class: index ? "num" : "", text: name });
          }))]),
          h("tbody", {}, files.map(function (name) {
            const detail = entry.files[name];
            return h("tr", {}, [
              h("td", { class: "file", text: name }),
              h("td", { class: "num", text: money(detail.new) }),
              h("td", { class: "num", text: money(detail.changed) }),
              h("td", { class: "num", text: money(detail.removed) }),
            ]);
          })),
        ]);
        items.push(h("div", { class: "table-wrap", style: "margin-top:10px" }, [table]));
      }
      blocks.push(h("div", { style: "margin-top:16px" }, [
        h("h3", { style: "font-size:13px;margin:0 0 6px", text: category.label + ": +" + money(counts.new) + " / ~" + money(counts.changed) + " / -" + money(counts.removed) }),
      ].concat(items)));
    });

    if (!blocks.length) {
      box.appendChild(h("p", { class: "muted", style: "margin-top:12px", text: t("check.noChanges") }));
    } else {
      box.appendChild(h("p", { class: "muted", style: "margin-top:12px", text: t("check.hasChanges") }));
      blocks.forEach(function (block) { box.appendChild(block); });
    }
  }

  // ------------------------------------------------------------ Export
  function renderExport(result) {
    const box = $("export-result");
    box.innerHTML = "";
    const counts = result.counts || {};
    box.appendChild(h("div", { class: "kv" }, [
      h("dt", { text: t("export.rows") }), h("dd", { text: money(counts.total) + " (" + t("table.done") + " " + money(counts.done) + ", " + t("table.missing") + " " + money(counts.missing) + ")" }),
      h("dt", { text: t("export.workbook") }), h("dd", {}, [h("span", { class: "path", text: result.xlsx, onclick: function () { call("open_path", result.xlsx); } })]),
    ]));
    (result.json || []).forEach(function (path) {
      box.appendChild(h("p", { class: "path", text: path, onclick: function () { call("open_path", path); } }));
    });
  }

  // ------------------------------------------------------------ Translate
  function renderTranslate(results) {
    const box = $("translate-result");
    box.innerHTML = "";
    const list = Array.isArray(results) ? results : [results];
    const table = h("table", { class: "table" }, [
      h("thead", {}, [h("tr", {}, [t("table.category"), t("table.planned"), t("table.translated"), t("table.reused"), t("table.skipped"), t("table.applied")].map(function (name, index) {
        return h("th", { class: index ? "num" : "", text: name });
      }))]),
      h("tbody", {}, list.map(function (item) {
        return h("tr", {}, [
          h("td", { class: "file", text: item.label || item.category }),
          h("td", { class: "num", text: money(item.planned) }),
          h("td", { class: "num ok", text: money(item.translated) }),
          h("td", { class: "num", text: money(item.reused) }),
          h("td", { class: "num " + (item.skipped_total ? "warn" : ""), text: money(item.skipped_total) }),
          h("td", { class: "num", text: item.applied ? money(item.applied.written) : "0" }),
        ]);
      })),
    ]);
    box.appendChild(h("div", { class: "table-wrap" }, [table]));
    list.forEach(function (item) {
      if (item.skipped && item.skipped.length) {
        box.appendChild(h("p", { class: "muted", style: "margin-top:10px", text: "Skipped sources (up to 50):" }));
        item.skipped.slice(0, 10).forEach(function (row) {
          box.appendChild(h("p", { class: "muted", text: "· " + row.source + " — " + row.reason }));
        });
      }
    });
  }

  // ------------------------------------------------------------ Package
  function renderPackage(result) {
    const box = $("package-result");
    box.innerHTML = "";
    $("package-hint").textContent = money(result.files) + " " + t("package.files").toLowerCase() + ", " + result.size_mb + " MB";
    const excluded = (result.excluded && result.excluded.total_removed) || 0;
    box.appendChild(h("div", { class: "kv" }, [
      h("dt", { text: "Package" }), h("dd", {}, [h("span", { class: "path", text: result.zip, onclick: function () { call("open_path", result.zip); } })]),
      h("dt", { text: t("package.sha256") }), h("dd", { style: "font-family:Consolas,monospace;font-size:11.5px", text: result.sha256 }),
      h("dt", { text: t("package.excluded") }), h("dd", { text: money(excluded) + " (" + money(result.excluded.files_touched) + " files)" }),
      h("dt", { text: t("package.checksum") }), h("dd", {}, [h("span", { class: "path", text: result.checksum_file, onclick: function () { call("open_path", result.checksum_file); } })]),
      h("dt", { text: t("package.registrations") }), h("dd", { text: money((result.registrations || []).length) }),
    ]));
    (result.registrations || []).forEach(function (item) {
      box.appendChild(h("p", { class: "muted", text: item.path + " → " + item.key }));
    });
    const project = result.project;
    box.appendChild(h("div", { class: "kv", style: "margin-top:12px" }, [
      h("dt", { text: t("package.project") }),
      h("dd", {}, project
        ? [h("span", { class: "path", text: project.zip, onclick: function () { call("open_path", project.zip); } }),
           h("span", { class: "muted", text: " · " + money(project.files) + " " + t("package.files").toLowerCase() + " · " + project.size_mb + " MB" })]
        : [h("span", { class: "muted", text: t("package.projectNone") })]),
      h("dt", { text: t("package.projectSha") }),
      h("dd", { style: "font-family:Consolas,monospace;font-size:11.5px", text: project ? project.sha256 : "-" }),
    ]));
  }

  // ------------------------------------------------------------ QA / Index
  function renderQa(result) {
    const box = $("qa-result");
    box.innerHTML = "";
    $("qa-hint").textContent = t("qa.samples") + " " + money(result.samples);
    box.appendChild(h("div", { class: "kv" }, [
      h("dt", { text: t("qa.samples") }), h("dd", { text: money(result.samples) + " / " + money(result.rounds) + " × " + money(result.per_group) }),
      h("dt", { text: t("qa.audit") }), h("dd", { text: money(result.scanned) + " (" + t("qa.flagged") + " " + money(result.flagged) + ")" }),
      h("dt", { text: t("qa.rules") }), h("dd", { text: Object.keys(result.rules || {}).length ? Object.keys(result.rules).map(function (key) { return key + " " + money(result.rules[key]); }).join("、") : "-" }),
      h("dt", { text: t("qa.workbook") }), h("dd", {}, [h("span", { class: "path", text: result.xlsx, onclick: function () { call("open_path", result.xlsx); } })]),
    ]));
    const pool = result.pool || [];
    if (pool.length) {
      box.appendChild(h("p", { class: "muted", style: "margin-top:12px", text: t("qa.pool") }));
      const table = h("table", { class: "table" }, [
        h("thead", {}, [h("tr", {}, [t("table.category"), t("table.total"), t("qa.samples")].map(function (name, index) {
          return h("th", { class: index ? "num" : "", text: name });
        }))]),
        h("tbody", {}, pool.map(function (item) {
          return h("tr", {}, [
            h("td", { class: "file", text: item.label }),
            h("td", { class: "num", text: money(item.total) }),
            h("td", { class: "num", text: money(item.sampled) }),
          ]);
        })),
      ]);
      box.appendChild(h("div", { class: "table-wrap", style: "margin-top:6px" }, [table]));
    }
  }

  function renderIndex(data) {
    const node = $("index-stats");
    if (!data) {
      node.textContent = t("qa.indexEmpty");
      return;
    }
    if (!data.exists) {
      node.textContent = t("qa.indexEmpty") + "；glossary.tsv " + money(data.glossary || 0) + " 条";
      return;
    }
    const counts = data.counts || {};
    const parts = Object.keys(counts).map(function (key) { return key + " " + money(counts[key]); });
    node.textContent = t("qa.total") + " " + money(data.total) + "（" + parts.join("、") + "）；"
      + (data.generated || "").replace("T", " ")
      + "；glossary.tsv " + money(data.glossary || 0) + " 条";
  }

  function renderIndexMissing(result) {
    const box = $("index-missing-box");
    box.innerHTML = "";
    const rows = (result && result.rows) || [];
    if (!rows.length) {
      box.appendChild(h("p", { class: "muted", text: t("qa.indexMissingEmpty") }));
      return;
    }
    box.appendChild(h("p", { class: "muted", text: t("qa.indexMissingHint") + "（" + money(result.total) + "）" }));
    const table = h("table", { class: "table" }, [
      h("thead", {}, [h("tr", {}, [t("qa.term"), t("qa.where")].map(function (name) {
        return h("th", { text: name });
      }))]),
      h("tbody", {}, rows.slice(0, 120).map(function (row) {
        return h("tr", {}, [
          h("td", { class: "file", text: row.en }),
          h("td", { text: row.file + " · " + row.key }),
        ]);
      })),
    ]);
    box.appendChild(h("div", { class: "table-wrap", style: "margin-top:6px" }, [table]));
  }

  // ------------------------------------------------------------ Task Console
  function applyTask(task) {
    if (!task) return;
    state.task = task;
    const pill = $("task-pill");
    const mapping = { running: "pill-run", done: "pill-done", error: "pill-error", cancelled: "pill-idle", idle: "pill-idle" };
    pill.textContent = t("task." + (task.status || "idle"));
    pill.className = "pill " + (mapping[task.status] || "pill-idle");

    if (task.title) $("console-title").textContent = task.title;
    const log = $("console-log");
    log.innerHTML = "";
    (task.logs || []).forEach(function (line) {
      log.appendChild(h("div", { text: line }));
    });
    log.scrollTop = log.scrollHeight;
    if (task.total) {
      $("console-count").textContent = task.current + " / " + task.total;
    } else {
      $("console-count").textContent = "";
    }

    if (task.status === "running") {
      setBusy(true);
      return;
    }
    setBusy(false);
    if (task.status === "done" && state.activeAction) {
      const action = state.activeAction;
      state.activeAction = null;
      if (action === "baseline") {
        toast("Baseline updated");
        refreshBaseline(task.result);
        loadStatus();
      } else if (action === "check") {
        renderCheck(task.result);
        toast("Check completed");
        refreshBaseline(task.result);
      } else if (action === "export") {
        renderExport(task.result);
        toast("Export completed");
      } else if (action === "translate") {
        renderTranslate(task.result);
        toast("Translation completed");
        loadStatus();
      } else if (action === "package") {
        renderPackage(task.result);
        toast("Package completed");
      } else if (action === "deploy") {
        toast("Deployed " + money(task.result.copied) + " files");
      } else if (action === "import") {
        toast("Imported " + money(task.result.written) + " entries");
        loadStatus();
      } else if (action === "qa") {
        renderQa(task.result);
        toast("QA workbook exported");
      } else if (action === "qaApply") {
        toast("Imported " + money(task.result.written) + " suggestions");
        loadStatus();
      } else if (action === "indexBuild") {
        renderIndex(task.result);
        toast("Index rebuilt: " + money(task.result.total) + " entries");
      } else if (action === "indexMissing") {
        renderIndexMissing(task.result);
        toast("Missing names: " + money(task.result.total));
      }
    }
    if (task.status === "error") {
      state.activeAction = null;
      toast("Task failed", true);
    }
    if (task.status === "cancelled") {
      state.activeAction = null;
      toast(t("toast.stopped"));
    }
  }

  function setBusy(busy) {
    ["btn-baseline", "btn-check", "btn-export", "btn-translate", "btn-package", "btn-deploy", "btn-import",
      "btn-qa-export", "btn-qa-apply", "btn-index-build", "btn-index-missing"].forEach(function (id) {
      const node = $(id);
      if (node) node.disabled = busy;
    });
  }

  window.__l10n = function (payload) {
    if (payload && payload.type === "task") applyTask(payload.data);
  };

  // ------------------------------------------------------------ Data Loading
  function refreshBaseline(result) {
    if (result && result.entries !== undefined) {
      $("foot-baseline").textContent = money(result.entries);
    } else if (result && result.current) {
      $("foot-baseline").textContent = "Updated";
    }
    if (result && result.path) {
      state.baseline = { exists: true, generated: result.current || result.generated };
    }
  }

  function loadStatus() {
    renderStats();
    call("status").then(function (result) {
      if (!result || !result.ok) {
        if (result && result.error) toast(result.error, true);
        return;
      }
      state.stats = result;
      state.memory = result.memory;
      renderStats();
      $("foot-memory").textContent = money(result.memory.total);
      $("foot-baseline").textContent = result.baseline.exists
        ? (result.baseline.generated || "Established").replace("T", " ")
        : "--";
      if (!state.selectedCategory) {
        state.selectedCategory = state.categories.length ? state.categories[0].id : null;
      }
      if (state.selectedCategory) loadCategory(state.selectedCategory);
    });
  }

  function buildChips(container) {
    container.innerHTML = "";
    state.categories.forEach(function (category) {
      const input = h("input", { type: "checkbox", value: category.id });
      input.checked = true;
      const chip = h("label", { class: "chip is-on" }, [input, h("span", { text: category.label })]);
      input.addEventListener("change", function () {
        chip.classList.toggle("is-on", input.checked);
      });
      container.appendChild(chip);
    });
  }

  function buildAliasChips(container) {
    container.innerHTML = "";
    (state.aliasFiles || []).forEach(function (name) {
      const input = h("input", { type: "checkbox", value: name });
      input.checked = true;
      const chip = h("label", { class: "chip is-on" }, [input, h("span", { text: name })]);
      input.addEventListener("change", function () {
        chip.classList.toggle("is-on", input.checked);
      });
      container.appendChild(chip);
    });
  }

  function selectedChips(container) {
    return Array.prototype.slice.call(container.querySelectorAll("input:checked")).map(function (input) {
      return input.value;
    });
  }

  function fillSettings() {
    const cfg = state.config || {};
    $("cfg-install").value = cfg.install_root || "";
    $("cfg-project").value = cfg.project_root || "";
    $("cfg-base-url").value = cfg.base_url || "";
    $("cfg-model").value = cfg.model || "";
    $("cfg-timeout").value = cfg.timeout || 90;
    $("cfg-chunk").value = cfg.chunk_chars || 900;
    $("package-version").value = cfg.package_version || "3.0.0";
    $("cfg-language").value = cfg.language || "zh-CN";
    $("cfg-target-language").value = cfg.target_language || "SimplifiedChinese";
    $("foot-install").textContent = cfg.install_root || "--";
    $("cfg-paths").textContent = "Assets: " + (state.paths ? state.paths.assets : "-") + " | Source: " + (state.paths ? state.paths.install : "-");
  }

  // ------------------------------------------------------------ Event Binding
  function bind() {
    document.querySelectorAll(".nav-item").forEach(function (item) {
      item.addEventListener("click", function () { goto(item.dataset.page); });
    });
    document.querySelectorAll("[data-jump]").forEach(function (item) {
      item.addEventListener("click", function () { goto(item.dataset.jump); });
    });
    $("btn-refresh").addEventListener("click", function () {
      toast(t("toast.refreshing"));
      loadStatus();
    });

    $("btn-baseline").addEventListener("click", function () {
      state.activeAction = "baseline";
      call("build_baseline").then(function (result) {
        if (result && result.ok) toast("Baseline recording started");
      });
    });

    $("btn-check").addEventListener("click", function () {
      state.activeAction = "check";
      $("check-hint").textContent = "Scanning…";
      clear($("check-result"), "Comparing English resources…");
      call("check_changes").then(function (result) {
        if (result && result.ok) toast("Check started");
      });
    });

    $("btn-export").addEventListener("click", function () {
      state.activeAction = "export";
      const categories = selectedChips($("export-cats"));
      const onlyMissing = $("export-only-missing").checked;
      call("export", categories, onlyMissing).then(function (result) {
        if (result && result.ok) toast("Export started");
      });
    });

    $("btn-translate").addEventListener("click", function () {
      state.activeAction = "translate";
      const categories = selectedChips($("translate-cats"));
      const limit = $("translate-limit").value;
      $("translate-hint").textContent = "Running…";
      clear($("translate-result"), "Building translation plan…");
      call("translate", categories, limit ? parseInt(limit, 10) : null,
        $("translate-index-strict").checked).then(function (result) {
        if (result && result.ok) toast("Translation started");
      });
    });

    $("btn-stop").addEventListener("click", function () {
      call("stop_task").then(function (result) {
        if (result && result.stopped) toast(t("toast.stopRequested"));
      });
    });

    $("btn-package").addEventListener("click", function () {
      state.activeAction = "package";
      call("build_package", $("package-version").value.trim()).then(function (result) {
        if (result && result.ok) toast("Packaging started");
      });
    });

    $("btn-deploy").addEventListener("click", function () {
      state.activeAction = "deploy";
      call("deploy").then(function (result) {
        if (result && result.ok) toast("Deploy started");
      });
    });

    $("btn-pick-xlsx").addEventListener("click", function () {
      call("pick_file").then(function (result) {
        if (result && result.path) {
          state.importPath = result.path;
          $("import-path").value = result.path;
        }
      });
    });

    $("btn-import").addEventListener("click", function () {
      if (!state.importPath) { toast(t("toast.needFile"), true); return; }
      state.activeAction = "import";
      call("import_xlsx", $("import-category").value, state.importPath).then(function (result) {
        if (result && result.ok) toast("Import started");
      });
    });

    $("btn-pick-install").addEventListener("click", function () {
      call("pick_folder").then(function (result) {
        if (result && result.path) $("cfg-install").value = result.path;
      });
    });

    $("btn-pick-project").addEventListener("click", function () {
      call("pick_folder").then(function (result) {
        if (result && result.path) $("cfg-project").value = result.path;
      });
    });

    $("cfg-language").addEventListener("change", function () {
      const lang = $("cfg-language").value;
      window.I18N.setLang(lang);
      // 重新渲染当前页面标题
      const activeNav = document.querySelector(".nav-item.is-active");
      if (activeNav) goto(activeNav.dataset.page);
    });

    $("btn-save-config").addEventListener("click", function () {
      const patch = {
        install_root: $("cfg-install").value.trim(),
        project_root: $("cfg-project").value.trim(),
        base_url: $("cfg-base-url").value.trim(),
        model: $("cfg-model").value.trim(),
        timeout: parseInt($("cfg-timeout").value, 10) || 90,
        chunk_chars: parseInt($("cfg-chunk").value, 10) || 900,
        package_version: $("package-version").value.trim() || "3.0.0",
        language: $("cfg-language").value,
        target_language: $("cfg-target-language").value,
      };
      call("save_config", patch).then(function (result) {
        if (!result || !result.ok) return;
        state.config = result.config;
        fillSettings();
        if (result.problems && result.problems.length) {
          toast(result.problems.join("; "), true);
        } else {
          toast(t("toast.saved"));
          loadStatus();
        }
      });
    });

    $("btn-qa-export").addEventListener("click", function () {
      state.activeAction = "qa";
      const categories = selectedChips($("qa-cats"));
      const names = selectedChips($("qa-aliases"));
      const rounds = parseInt($("qa-rounds").value, 10) || 5;
      const perGroup = parseInt($("qa-per-group").value, 10) || 4;
      const seed = parseInt($("qa-seed").value, 10) || null;
      $("qa-hint").textContent = "Sampling…";
      clear($("qa-result"), "Sampling and auditing…");
      call("qa_export", categories, names, rounds, perGroup, seed).then(function (result) {
        if (result && result.ok) toast("QA export started");
      });
    });

    $("btn-qa-pick").addEventListener("click", function () {
      call("pick_file").then(function (result) {
        if (result && result.path) {
          state.qaPath = result.path;
          $("qa-path").value = result.path;
        }
      });
    });

    $("btn-qa-apply").addEventListener("click", function () {
      if (!state.qaPath) { toast(t("toast.needFile"), true); return; }
      state.activeAction = "qaApply";
      call("qa_apply", state.qaPath).then(function (result) {
        if (result && result.ok) toast("Import started");
      });
    });

    $("btn-index-build").addEventListener("click", function () {
      state.activeAction = "indexBuild";
      call("index_build").then(function (result) {
        if (result && result.ok) toast("Index rebuild started");
      });
    });

    $("btn-index-missing").addEventListener("click", function () {
      state.activeAction = "indexMissing";
      clear($("index-missing-box"), "Scanning…");
      call("index_missing", 300).then(function (result) {
        if (result && result.ok) toast("Scan started");
      });
    });

    $("btn-index-open").addEventListener("click", function () {
      call("open_index_folder").then(function (result) {
        if (result && !result.ok) toast(result.error || "Open failed", true);
      });
    });

    $("console-toggle").addEventListener("click", function () {
      const consoleNode = $("console");
      const collapsed = consoleNode.classList.toggle("is-collapsed");
      $("console-toggle").textContent = collapsed ? t("console.expand") : t("console.collapse");
    });
  }

  // ------------------------------------------------------------ Bootstrap
  function start() {
    bind();
    call("bootstrap").then(function (result) {
      if (!result || !result.ok) {
        toast("Init failed: " + ((result && result.error) || "Unknown error"), true);
        return;
      }
      state.config = result.config;
      state.categories = result.categories;
      state.aliasFiles = result.alias_files || [];
      state.memory = result.memory;
      state.baseline = result.baseline;
      state.paths = { assets: result.assets, install: result.install };
      const targetSelect = $("cfg-target-language");
      targetSelect.innerHTML = "";
      (result.target_languages || []).forEach(function (language) {
        targetSelect.appendChild(h("option", {
          value: language.id,
          text: language.label + " / " + language.native_name + " (" + language.code + ")",
        }));
      });
      // 恢复语言设置
      if (result.config && result.config.language) {
        window.I18N.setLang(result.config.language);
      }
      buildChips($("export-cats"));
      buildChips($("translate-cats"));
      buildChips($("qa-cats"));
      buildAliasChips($("qa-aliases"));
      renderIndex(result.index);
      const select = $("import-category");
      select.innerHTML = "";
      state.categories.forEach(function (category) {
        select.appendChild(h("option", { value: category.id, text: category.label }));
      });
      fillSettings();
      applyTask(result.task);
      if (result.problems && result.problems.length) {
        toast(result.problems.join("; "), true);
      }
      loadStatus();
    });
  }

  if (window.pywebview) {
    start();
  } else {
    window.addEventListener("pywebviewready", start);
  }
})();
