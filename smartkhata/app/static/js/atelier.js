/* SmartKhata Atelier UI — Theme Switcher, Mobile Drawer, Command Palette, Filters & Confirm Modals */
(function () {
  "use strict";

  const root = document.documentElement;
  const THEME_MODE_KEY = "sk-theme-mode";
  const THEME_PRESET_KEY = "sk-theme-preset";
  const VALID_PRESETS = ["atelier-indigo", "crextio-gold", "piship-parchment", "obsidian-noir"];

  function applyTheme(mode, preset) {
    const cleanMode = mode === "dark" ? "dark" : "light";
    const cleanPreset = VALID_PRESETS.includes(preset) ? preset : "atelier-indigo";

    root.dataset.theme = cleanMode;
    root.classList.toggle("dark", cleanMode === "dark");
    if (cleanPreset === "atelier-indigo") {
      delete root.dataset.preset;
    } else {
      root.dataset.preset = cleanPreset;
    }

    try {
      localStorage.setItem(THEME_MODE_KEY, cleanMode);
      localStorage.setItem(THEME_PRESET_KEY, cleanPreset);
    } catch (_err) {
      // Ignore storage failures in restricted contexts.
    }

    document.querySelectorAll("[data-theme-mode]").forEach((btn) => {
      const active = btn.getAttribute("data-theme-mode") === cleanMode;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    document.querySelectorAll("[data-theme-select]").forEach((sel) => {
      sel.value = cleanPreset;
    });

    window.dispatchEvent(
      new CustomEvent("sk:themechange", { detail: { mode: cleanMode, preset: cleanPreset } })
    );
  }

  function initThemeControls() {
    let savedMode = "light";
    let savedPreset = "atelier-indigo";
    try {
      savedMode = localStorage.getItem(THEME_MODE_KEY) || root.dataset.theme || "light";
      savedPreset = localStorage.getItem(THEME_PRESET_KEY) || root.dataset.preset || "atelier-indigo";
    } catch (_err) {
      // Keep defaults when storage is unavailable.
    }
    applyTheme(savedMode, savedPreset);

    document.querySelectorAll("[data-theme-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        applyTheme(btn.getAttribute("data-theme-mode"), root.dataset.preset || "atelier-indigo");
      });
    });

    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextMode = root.dataset.theme === "dark" ? "light" : "dark";
        applyTheme(nextMode, root.dataset.preset || "atelier-indigo");
      });
    });

    document.querySelectorAll("[data-theme-select]").forEach((sel) => {
      sel.addEventListener("change", () => {
        applyTheme(root.dataset.theme || "light", sel.value);
      });
    });
  }

  function initMobileDrawer() {
    const sidebar = document.getElementById("sk-sidebar");
    const backdrop = document.getElementById("sk-drawer-backdrop");
    const openBtn = document.getElementById("sk-drawer-open");
    const closeBtn = document.getElementById("sk-drawer-close");
    if (!sidebar || !backdrop) return;

    const setOpen = (isOpen) => {
      sidebar.classList.toggle("is-open", isOpen);
      backdrop.classList.toggle("is-open", isOpen);
      if (openBtn) openBtn.setAttribute("aria-expanded", isOpen ? "true" : "false");
      if (isOpen && closeBtn) {
        window.setTimeout(() => closeBtn.focus(), 40);
      }
    };

    if (openBtn) openBtn.addEventListener("click", () => setOpen(true));
    if (closeBtn) closeBtn.addEventListener("click", () => setOpen(false));
    backdrop.addEventListener("click", () => setOpen(false));

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && sidebar.classList.contains("is-open")) {
        setOpen(false);
      }
    });
  }

  function updateSlidingIndicator(group) {
    const indicator = group.querySelector(".sk-sliding-indicator");
    const active = group.querySelector(".is-active");
    if (!indicator || !active) return;
    const left = active.offsetLeft - 4;
    indicator.style.width = `${active.offsetWidth}px`;
    indicator.style.transform = `translate3d(${left}px, 0, 0)`;
  }

  function initSlidingTabs() {
    document.querySelectorAll("[data-sliding-tabs]").forEach((group) => {
      updateSlidingIndicator(group);
      window.addEventListener("resize", () => updateSlidingIndicator(group));
    });
  }

  function initCustomerFilters() {
    const filterBar = document.querySelector("[data-customer-filter-bar]");
    const table = document.querySelector("[data-customer-table]");
    const emptyBox = document.querySelector("[data-filter-empty]");
    const countNode = document.querySelector("[data-customer-count]");
    if (!filterBar || !table) return;

    const buttons = Array.from(filterBar.querySelectorAll("[data-customer-filter]"));
    const rows = Array.from(table.querySelectorAll("tbody tr"));

    const applyFilter = (mode) => {
      let visible = 0;
      rows.forEach((row) => {
        const isOverdue = row.getAttribute("data-overdue") === "1";
        const isAdvance = row.getAttribute("data-advance") === "1";
        const show =
          mode === "all" ||
          (mode === "overdue" && isOverdue) ||
          (mode === "advance" && isAdvance);
        row.style.display = show ? "" : "none";
        if (show) visible += 1;
      });

      buttons.forEach((btn) => {
        const active = btn.getAttribute("data-customer-filter") === mode;
        btn.classList.toggle("is-active", active);
        btn.setAttribute("aria-pressed", active ? "true" : "false");
      });

      if (emptyBox) {
        emptyBox.style.display = visible === 0 && rows.length > 0 ? "block" : "none";
      }
      if (countNode) {
        countNode.textContent = String(visible);
      }
      updateSlidingIndicator(filterBar);
    };

    buttons.forEach((btn) => {
      btn.addEventListener("click", () => {
        applyFilter(btn.getAttribute("data-customer-filter") || "all");
      });
    });

    applyFilter("all");
  }

  function initToasts() {
    const viewport = document.getElementById("sk-toast-viewport");
    const sources = Array.from(document.querySelectorAll("[data-flash-msg]"));
    if (!viewport || sources.length === 0) return;

    sources.forEach((src, idx) => {
      const msgNode = src.querySelector("[data-flash-text]");
      const text = (msgNode ? msgNode.textContent : src.textContent).trim();
      if (!text) return;

      const toast = document.createElement("div");
      toast.className = "sk-toast";

      const msg = document.createElement("span");
      msg.style.fontSize = "13px";
      msg.style.fontWeight = "600";
      msg.textContent = text;

      const close = document.createElement("button");
      close.type = "button";
      close.className = "sk-btn sk-btn-sm";
      close.style.background = "transparent";
      close.style.color = "var(--monolith-ink)";
      close.style.minHeight = "32px";
      close.style.padding = "2px 8px";
      close.setAttribute("aria-label", "Dismiss");
      close.textContent = "×";

      const dismiss = () => {
        toast.classList.remove("is-open");
        window.setTimeout(() => toast.remove(), 220);
      };
      close.addEventListener("click", dismiss);

      toast.append(msg, close);
      viewport.appendChild(toast);

      window.setTimeout(() => toast.classList.add("is-open"), 30 + idx * 60);
      window.setTimeout(dismiss, 4500 + idx * 400);
    });
  }

  function initModalsAndOverlays() {
    const commandModal = document.getElementById("sk-command-modal");
    const shortcutsModal = document.getElementById("sk-shortcuts-modal");
    const confirmModal = document.getElementById("sk-confirm-modal");

    const allModals = [commandModal, shortcutsModal, confirmModal].filter(Boolean);
    const closeAll = () => allModals.forEach((m) => m.classList.remove("is-open"));

    allModals.forEach((modal) => {
      modal.addEventListener("click", (e) => {
        if (e.target === modal) closeAll();
      });
      modal.querySelectorAll("[data-modal-close]").forEach((btn) => {
        btn.addEventListener("click", closeAll);
      });
    });

    if (commandModal) {
      const input = commandModal.querySelector("[data-cmd-input]");
      const items = Array.from(commandModal.querySelectorAll("[data-cmd-item]"));
      let selected = 0;

      const renderFilter = () => {
        const q = (input ? input.value : "").trim().toLowerCase();
        const visible = [];
        items.forEach((item) => {
          const match = !q || item.textContent.toLowerCase().includes(q);
          item.style.display = match ? "flex" : "none";
          if (match) visible.push(item);
        });
        selected = Math.min(selected, Math.max(0, visible.length - 1));
        visible.forEach((item, idx) => {
          item.style.background = idx === selected ? "var(--paper-2)" : "transparent";
        });
        return visible;
      };

      const openCommand = () => {
        closeAll();
        commandModal.classList.add("is-open");
        if (input) {
          input.value = "";
          renderFilter();
          window.setTimeout(() => input.focus(), 20);
        }
      };

      document.querySelectorAll("[data-open-command]").forEach((btn) => {
        btn.addEventListener("click", openCommand);
      });

      if (input) {
        input.addEventListener("input", () => {
          selected = 0;
          renderFilter();
        });
        input.addEventListener("keydown", (e) => {
          const visible = renderFilter();
          if (e.key === "ArrowDown" && visible.length) {
            e.preventDefault();
            selected = Math.min(visible.length - 1, selected + 1);
            renderFilter();
          } else if (e.key === "ArrowUp" && visible.length) {
            e.preventDefault();
            selected = Math.max(0, selected - 1);
            renderFilter();
          } else if (e.key === "Enter" && visible[selected]) {
            e.preventDefault();
            visible[selected].click();
          }
        });
      }

      items.forEach((item) => {
        item.addEventListener("click", () => {
          const href = item.getAttribute("data-href");
          const action = item.getAttribute("data-cmd-action");
          closeAll();
          if (href) {
            window.location.assign(href);
          } else if (action === "toggle-theme") {
            const next = root.dataset.theme === "dark" ? "light" : "dark";
            applyTheme(next, root.dataset.preset || "atelier-indigo");
          } else if (action === "open-shortcuts" && shortcutsModal) {
            shortcutsModal.classList.add("is-open");
          } else if (action === "toggle-lang") {
            const form = document.querySelector("[data-lang-toggle-form]");
            if (form) form.submit();
          }
        });
      });

      window.addEventListener("keydown", (e) => {
        if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
          e.preventDefault();
          if (commandModal.classList.contains("is-open")) {
            closeAll();
          } else {
            openCommand();
          }
        }
      });
    }

    if (shortcutsModal) {
      document.querySelectorAll("[data-open-shortcuts]").forEach((btn) => {
        btn.addEventListener("click", () => {
          closeAll();
          shortcutsModal.classList.add("is-open");
        });
      });

      window.addEventListener("keydown", (e) => {
        const tag = (e.target && e.target.tagName) || "";
        const editing = ["INPUT", "TEXTAREA", "SELECT"].includes(tag) || (e.target && e.target.isContentEditable);
        if (e.key === "Escape") {
          closeAll();
        } else if (!editing && e.key === "?") {
          e.preventDefault();
          if (shortcutsModal.classList.contains("is-open")) {
            closeAll();
          } else {
            closeAll();
            shortcutsModal.classList.add("is-open");
          }
        }
      });
    }

    if (confirmModal) {
      let pendingForm = null;
      const acceptBtn = confirmModal.querySelector("[data-confirm-accept]");
      const msgNode = confirmModal.querySelector("[data-confirm-body]");

      document.querySelectorAll("[data-confirm-form]").forEach((form) => {
        form.addEventListener("submit", (e) => {
          e.preventDefault();
          pendingForm = form;
          if (msgNode) {
            msgNode.textContent = form.getAttribute("data-confirm-text") || msgNode.textContent;
          }
          closeAll();
          confirmModal.classList.add("is-open");
        });
      });

      if (acceptBtn) {
        acceptBtn.addEventListener("click", () => {
          if (pendingForm) {
            const target = pendingForm;
            pendingForm = null;
            closeAll();
            HTMLFormElement.prototype.submit.call(target);
          }
        });
      }
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    initThemeControls();
    initMobileDrawer();
    initSlidingTabs();
    initCustomerFilters();
    initToasts();
    initModalsAndOverlays();
  });
})();
