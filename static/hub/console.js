/* Menus, listes déroulantes, dépôt d'image, confirmation et transition de page. */
(function () {
  const body = document.body;
  const dialog = document.getElementById("confirm");
  const copy = document.getElementById("confirm-copy");
  const go = document.getElementById("confirm-go");
  let pending = null;
  let loadingTimer = 0;

  const railButtons = [...document.querySelectorAll("[data-open-rail], .menu-btn")];
  const setRail = (open) => {
    body.classList.toggle("nav-open", open);
    railButtons.forEach((button) => button.setAttribute("aria-expanded", open ? "true" : "false"));
  };
  const closeRail = () => setRail(false);
  railButtons.forEach((button) => button.addEventListener("click", () => setRail(!body.classList.contains("nav-open"))));
  document.querySelector("[data-close-rail]")?.addEventListener("click", closeRail);

  const closeDialog = () => {
    if (!dialog) return;
    dialog.hidden = true;
    pending = null;
    issueHtmx = null;
  };
  const openDialog = (form, text) => {
    pending = form;
    copy.textContent = text;
    dialog.hidden = false;
    go.focus();
  };

  const armLoading = () => {
    window.clearTimeout(loadingTimer);
    body.classList.add("is-loading");
  };
  const settle = () => {
    window.clearTimeout(loadingTimer);
    body.classList.remove("is-loading", "is-leaving");
  };
  window.addEventListener("pagehide", settle);
  window.addEventListener("pageshow", settle);
  window.addEventListener("popstate", settle);

  let issueHtmx = null;
  document.body.addEventListener("htmx:confirm", (event) => {
    const elt = event.detail.elt;
    const form = elt instanceof HTMLFormElement ? elt : elt.closest("form");
    if (!form) return;
    const submitter = event.detail.triggeringEvent && event.detail.triggeringEvent.submitter;
    const text = (submitter && submitter.dataset.danger) || form.dataset.danger;
    if (!text) return;
    event.preventDefault();
    issueHtmx = event.detail.issueRequest;
    openDialog(form, text);
  });
  document.body.addEventListener("htmx:beforeRequest", () => body.classList.add("is-loading"));
  document.body.addEventListener("htmx:afterRequest", (event) => {
    settle();
    const form = event.detail.elt;
    if (event.detail.successful && form instanceof HTMLFormElement && form.dataset.resetOnSuccess === "1" && form.querySelector("[name=action]")?.value !== "update") {
      form.reset();
    }
  });
  document.body.addEventListener("hubSheetClose", () => body.classList.remove("sheet-open"));

  const result = document.getElementById("result");
  const resultTitle = document.getElementById("result-title");
  const resultCopy = document.getElementById("result-copy");
  const closeResult = () => {
    if (result) result.hidden = true;
  };
  const openResult = (text, ok) => {
    if (!result || !text) return;
    resultTitle.textContent = ok ? "C'est enregistré" : "Une erreur est survenue";
    resultCopy.textContent = text;
    result.classList.toggle("is-error", !ok);
    result.hidden = false;
    result.querySelector("[data-result-close].act, .act")?.focus();
  };
  result?.querySelectorAll("[data-result-close]").forEach((node) => node.addEventListener("click", closeResult));
  const flash = document.getElementById("flash");
  if (flash) {
    const lines = [...flash.querySelectorAll("li")].map((item) => item.textContent.trim()).filter(Boolean);
    const failed = [...flash.querySelectorAll("li")].some((item) => /\berror\b|\bwarning\b/.test(item.className));
    if (lines.length) {
      flash.hidden = true;
      openResult(lines.join("\n"), !failed);
    }
  }
  document.body.addEventListener("hubToast", (event) => {
    const detail = event.detail || {};
    const text = detail.text || "";
    if (text) openResult(text, detail.ok !== false);
  });

  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (form.hasAttribute("hx-post") || form.hasAttribute("hx-delete") || form.hasAttribute("hx-put") || form.hasAttribute("hx-patch")) return;
    const submitter = event.submitter;
    const text = (submitter && submitter.dataset.danger) || form.dataset.danger;
    if (text && form.dataset.confirmed !== "1") {
      event.preventDefault();
      openDialog(form, text);
      return;
    }
    armLoading();
  });

  go?.addEventListener("click", () => {
    if (issueHtmx) {
      const send = issueHtmx;
      issueHtmx = null;
      closeDialog();
      send();
      return;
    }
    if (!pending) return;
    const form = pending;
    form.dataset.confirmed = "1";
    closeDialog();
    form.requestSubmit();
  });
  dialog?.querySelectorAll("[data-close]").forEach((node) => node.addEventListener("click", closeDialog));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeResult();
      closeDialog();
      document.querySelectorAll(".picker.open").forEach((picker) => {
        picker.classList.remove("open");
        picker.querySelector(".picker-face")?.setAttribute("aria-expanded", "false");
      });
      document.querySelectorAll(".picker-list").forEach((list) => { list.hidden = true; });
    }
  });

  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[href]");
    if (!link || link.target || link.origin !== location.origin || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (link.hasAttribute("download") || link.hasAttribute("hx-get") || link.hasAttribute("hx-post") || link.getAttribute("href").startsWith("#")) return;
    body.classList.add("is-leaving");
    armLoading();
  });

  document.querySelectorAll('form.filters[method="get"]').forEach((form) => {
    form.addEventListener("change", (event) => {
      if (event.target.matches("select, input")) form.requestSubmit();
    });
  });

  const enhanceSelect = (select) => {
    if (select.dataset.ready) return;
    select.dataset.ready = "1";
    const picker = document.createElement("div");
    picker.className = "picker";
    if (select.classList.contains("workspace")) picker.classList.add("workspace");
    select.parentNode.insertBefore(picker, select);
    picker.appendChild(select);
    select.classList.add("picker-native");
    select.tabIndex = -1;

    const face = document.createElement("button");
    face.type = "button";
    face.className = "picker-face";
    face.setAttribute("aria-haspopup", "listbox");
    face.setAttribute("aria-expanded", "false");
    const labelled = select.id && document.querySelector(`label[for="${CSS.escape(select.id)}"]`);
    const name = select.getAttribute("aria-label") || (labelled ? labelled.textContent.trim() : "Choisir");
    face.setAttribute("aria-label", name);
    const value = document.createElement("span");
    face.appendChild(value);

    const list = document.createElement("ul");
    list.className = "picker-list";
    list.hidden = true;
    list.setAttribute("role", "listbox");
    const close = () => {
      list.hidden = true;
      picker.classList.remove("open");
      face.setAttribute("aria-expanded", "false");
    };
    const place = () => {
      const rect = face.getBoundingClientRect();
      const width = Math.max(rect.width, 180);
      const left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8));
      list.style.position = "fixed";
      list.style.zIndex = "80";
      list.style.left = `${left}px`;
      list.style.width = `${width}px`;
      list.style.right = "auto";
      const below = window.innerHeight - rect.bottom;
      if (below < 220 && rect.top > below) {
        list.style.top = "auto";
        list.style.bottom = `${window.innerHeight - rect.top + 6}px`;
        list.style.maxHeight = `${Math.max(120, rect.top - 16)}px`;
      } else {
        list.style.bottom = "auto";
        list.style.top = `${rect.bottom + 6}px`;
        list.style.maxHeight = `${Math.max(120, below - 16)}px`;
      }
    };
    const open = () => {
      document.querySelectorAll(".picker.open").forEach((other) => {
        if (other === picker) return;
        other.classList.remove("open");
        other.querySelector(".picker-face")?.setAttribute("aria-expanded", "false");
      });
      document.querySelectorAll(".picker-list").forEach((other) => {
        if (other !== list) other.hidden = true;
      });
      if (list.parentNode !== document.body) document.body.appendChild(list);
      list.hidden = false;
      picker.classList.add("open");
      face.setAttribute("aria-expanded", "true");
      place();
    };
    const paint = (option, target) => {
      target.replaceChildren();
      if (option && (option.dataset.logo || option.dataset.initials)) {
        const badge = document.createElement(option.dataset.logo ? "img" : "span");
        badge.className = "picker-mark" + (option.dataset.color ? " color-" + option.dataset.color : "");
        if (option.dataset.logo) {
          badge.src = option.dataset.logo;
          badge.alt = "";
        } else {
          badge.textContent = option.dataset.initials || "";
        }
        target.append(badge);
      }
      target.append(document.createTextNode(option ? option.text : "Choisir"));
    };
    const sync = () => {
      const current = select.options[select.selectedIndex];
      paint(current || null, value);
      list.querySelectorAll("button").forEach((button) => {
        button.setAttribute("aria-selected", button.dataset.value === select.value ? "true" : "false");
      });
    };
    [...select.options].forEach((option) => {
      const item = document.createElement("li");
      item.setAttribute("role", "none");
      const button = document.createElement("button");
      button.type = "button";
      button.setAttribute("role", "option");
      button.dataset.value = option.value;
      paint(option, button);
      button.addEventListener("click", () => {
        select.value = option.value;
        select.dispatchEvent(new Event("change", { bubbles: true }));
        sync();
        close();
      });
      item.appendChild(button);
      list.appendChild(item);
    });
    sync();
    const colorLocked = () => picker.closest("[data-color-field]")?.classList.contains("is-locked");
    face.addEventListener("click", () => {
      if (colorLocked()) return;
      list.hidden ? open() : close();
    });
    face.addEventListener("keydown", (event) => {
      if (colorLocked()) return;
      if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        open();
        (list.querySelector('[aria-selected="true"]') || list.querySelector("button"))?.focus();
      }
    });
    list.addEventListener("keydown", (event) => {
      const buttons = [...list.querySelectorAll("button")];
      const index = buttons.indexOf(document.activeElement);
      if (event.key === "Escape") {
        event.preventDefault();
        close();
        face.focus();
      } else if (event.key === "ArrowDown") {
        event.preventDefault();
        buttons[Math.min(index + 1, buttons.length - 1)]?.focus();
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        buttons[Math.max(index - 1, 0)]?.focus();
      }
    });
    document.addEventListener("click", (event) => {
      if (!picker.contains(event.target) && !list.contains(event.target)) close();
    });
    window.addEventListener("scroll", (event) => {
      if (list.hidden) return;
      const target = event.target;
      if (target === list || (target instanceof Node && list.contains(target))) return;
      place();
    }, true);
    window.addEventListener("resize", () => { if (!list.hidden) place(); });
    picker.append(face, list);
  };

  const dressDrop = (drop, input) => {
    if (drop.dataset.ready) return;
    drop.dataset.ready = "1";
    const video = drop.dataset.kind === "video" || (input.accept || "").includes("video");
    const preview = document.createElement("span");
    preview.className = "drop-preview";
    const text = document.createElement("span");
    text.className = "drop-copy";
    text.innerHTML = video
      ? "<strong>Déposer une vidéo</strong><small>MP4 ou WebM · 20 Mo</small>"
      : input.multiple
        ? "<strong>Déposer des images</strong><small>JPG, PNG ou WebP · 5 Mo chacune</small>"
        : "<strong>Déposer une image</strong><small>JPG, PNG ou WebP · 5 Mo</small>";
    drop.append(preview, text);
    const show = (url, label) => {
      if (url && !video) preview.style.backgroundImage = `url("${url.replace(/"/g, "")}")`;
      text.querySelector("strong").textContent = label;
      drop.classList.add("has-file");
    };
    if (drop.dataset.current) show(drop.dataset.current, "Fichier actuel conservé");
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (!file) return;
      const label = input.files.length > 1 ? `${input.files.length} images choisies` : file.name;
      if (!video && file.type.startsWith("image/")) show(URL.createObjectURL(file), label);
      else text.querySelector("strong").textContent = file.name;
    });
    ["dragenter", "dragover"].forEach((name) => drop.addEventListener(name, (event) => {
      event.preventDefault();
      drop.classList.add("drag");
    }));
    ["dragleave", "drop"].forEach((name) => drop.addEventListener(name, (event) => {
      event.preventDefault();
      drop.classList.remove("drag");
    }));
    drop.addEventListener("drop", (event) => {
      const files = event.dataTransfer && event.dataTransfer.files;
      if (!files || !files.length) return;
      input.files = files;
      input.dispatchEvent(new Event("change"));
    });
  };

  const armSelects = (root) => (root || document).querySelectorAll("select").forEach(enhanceSelect);
  const armColorChoice = (root) => {
    (root || document).querySelectorAll("[data-color-choice]").forEach((box) => {
      if (box.dataset.ready) return;
      box.dataset.ready = "1";
      const field = box.querySelector("[data-color-field]");
      const select = field && field.querySelector("select");
      const radios = [...box.querySelectorAll('input[type="radio"]')];
      let remembered = select ? select.value : "white";
      const paint = (value) => {
        if (!select) return;
        const option = [...select.options].find((item) => item.value === value);
        if (!option) return;
        select.value = option.value;
        const label = field.querySelector(".picker-face > span");
        if (label) label.textContent = option.text;
      };
      const apply = () => {
        const yes = radios.some((radio) => radio.checked && radio.value === "yes");
        if (!field) return;
        field.classList.toggle("is-locked", !yes);
        const face = field.querySelector(".picker-face");
        if (face) face.setAttribute("aria-disabled", yes ? "false" : "true");
        if (!select) return;
        if (!yes) {
          if (select.value && select.value !== "white") remembered = select.value;
          paint("white");
          field.querySelector(".picker")?.classList.remove("open");
        } else if (remembered && remembered !== "white") {
          paint(remembered);
        }
      };
      radios.forEach((radio) => radio.addEventListener("change", apply));
      apply();
    });
  };
  const armModes = (root) => {
    (root || document).querySelectorAll("[data-listing-modes]").forEach((box) => {
      if (box.dataset.ready) return;
      box.dataset.ready = "1";
      const radios = [...box.querySelectorAll('input[name="listing_mode"]')];
      if (!radios.length) return;
      const apply = () => {
        const value = (radios.find((radio) => radio.checked) || {}).value || "paid";
        document.querySelectorAll("[data-for-mode]").forEach((pane) => {
          pane.classList.toggle("is-locked", pane.dataset.forMode !== value);
        });
      };
      radios.forEach((radio) => radio.addEventListener("change", apply));
      apply();
    });
  };
  armSelects(document);
  armColorChoice(document);
  armModes(document);
  document.body.addEventListener("htmx:afterSettle", (event) => {
    const scope = event.detail && event.detail.target ? event.detail.target : document;
    armSelects(scope);
    armColorChoice(scope);
  });
  document.querySelectorAll(".drop").forEach((drop) => {
    const input = drop.querySelector('input[type="file"]');
    if (input) dressDrop(drop, input);
  });
  document.querySelectorAll('input[type="file"]').forEach((input) => {
    if (input.closest(".drop")) return;
    const drop = document.createElement("label");
    drop.className = "drop";
    input.parentNode.insertBefore(drop, input);
    drop.appendChild(input);
    dressDrop(drop, input);
  });

  if (window.matchMedia("(max-width: 720px)").matches) {
    let last = window.scrollY;
    window.addEventListener("scroll", () => {
      const y = window.scrollY;
      const typing = document.activeElement && document.activeElement.closest(".search");
      if (typing || y < 40) body.classList.remove("search-away");
      else if (y > last + 28) body.classList.add("search-away");
      else if (y < last - 28) body.classList.remove("search-away");
      last = y;
    }, { passive: true });
  }

  document.querySelectorAll(".fold > summary").forEach((summary) => {
    summary.addEventListener("click", (event) => {
      if (window.innerWidth > 720) return;
      event.preventDefault();
      summary.parentElement.classList.toggle("is-open");
    });
  });

  const mountSheets = (root = document) => {
    root.querySelectorAll(".sheet-form").forEach((form) => {
      if (form.parentElement !== body) body.appendChild(form);
    });
  };
  mountSheets();
  document.body.addEventListener("htmx:afterSwap", (event) => mountSheets(event.target));
  document.body.addEventListener("htmx:afterSettle", () => mountSheets());

  document.querySelectorAll("[data-open-sheet]").forEach((link) => {
    link.addEventListener("click", (event) => {
      if (window.innerWidth > 720 || !document.querySelector(".sheet-form")) return;
      let dest;
      try { dest = new URL(link.href, location.href); } catch { return; }
      // Laisse la navigation charger le bon formulaire (édition / placement).
      if (dest.searchParams.has("edit") || dest.searchParams.get("placement")) return;
      event.preventDefault();
      body.classList.add("sheet-open");
    });
  });
  document.addEventListener("click", (event) => {
    if (event.target.closest("[data-close-sheet]")) body.classList.remove("sheet-open");
  });

  document.querySelectorAll(".dock-add").forEach((link) => body.appendChild(link));

  const profile = document.querySelector(".profile");
  const profileMenu = profile && profile.querySelector(".menu");
  if (profile && profileMenu) {
    const scrim = document.createElement("button");
    scrim.type = "button";
    scrim.className = "menu-scrim";
    scrim.setAttribute("aria-label", "Fermer le menu");
    scrim.addEventListener("click", () => { profile.open = false; });
    const placeMenu = () => {
      const header = document.querySelector("header.top");
      const top = header ? header.getBoundingClientRect().bottom + 8 : 72;
      profileMenu.style.top = `${Math.max(8, top)}px`;
    };
    const releaseMenu = () => {
      profileMenu.style.top = "";
      if (profileMenu.parentElement !== profile) profile.appendChild(profileMenu);
      scrim.remove();
    };
    profile.addEventListener("toggle", () => {
      if (window.innerWidth > 720) {
        releaseMenu();
        return;
      }
      if (profile.open) {
        body.appendChild(scrim);
        body.appendChild(profileMenu);
        placeMenu();
      } else {
        releaseMenu();
      }
    });
  }

  const stack = document.querySelector("[data-section-sort]");
  const orderForm = document.getElementById("section-order-form");
  if (stack && orderForm) {
    const token = orderForm.querySelector("[name=csrfmiddlewaretoken]");
    const status = document.querySelector("[data-order-status]");
    const ids = () => [...stack.querySelectorAll("[data-section-id]")].map((el) => el.dataset.sectionId).join(",");
    stack.dataset.saved = ids();
    const note = (text, ok) => {
      if (!status) return;
      status.hidden = false;
      status.textContent = text;
      status.style.color = ok ? "#157a42" : "#9b3b3b";
    };
    const save = () => {
      const order = ids();
      if (!token || order === stack.dataset.saved) return;
      const previous = stack.dataset.saved;
      stack.dataset.saved = order;
      const payload = new FormData();
      payload.append("action", "reorder");
      payload.append("order", order);
      payload.append("csrfmiddlewaretoken", token.value);
      fetch(location.pathname, { method: "POST", body: payload, headers: { "X-Requested-With": "fetch" } })
        .then((response) => {
          if (!response.ok) throw new Error("order");
          note("Ordre enregistré.", true);
        })
        .catch(() => {
          stack.dataset.saved = previous;
          note("L'ordre n'a pas pu être enregistré.", false);
        });
    };
    stack.addEventListener("click", (event) => {
      const button = event.target.closest("[data-move]");
      if (!button || !stack.contains(button)) return;
      const item = button.closest("[data-section-id]");
      if (!item) return;
      const sibling = button.dataset.move === "up" ? item.previousElementSibling : item.nextElementSibling;
      if (!sibling || !sibling.dataset.sectionId) return;
      if (button.dataset.move === "up") stack.insertBefore(item, sibling);
      else stack.insertBefore(sibling, item);
      save();
    });
    stack.addEventListener("pointerdown", (event) => {
      const handle = event.target.closest("[data-drag-handle]");
      if (!handle || event.button !== 0 || !stack.contains(handle)) return;
      const item = handle.closest("[data-section-id]");
      if (!item) return;
      event.preventDefault();
      item.classList.add("is-dragging");
      const move = (ev) => {
        const under = document.elementFromPoint(ev.clientX, ev.clientY);
        const target = under && under.closest("[data-section-id]");
        if (!target || target === item || !stack.contains(target)) return;
        const mid = target.getBoundingClientRect().top + target.getBoundingClientRect().height / 2;
        stack.insertBefore(item, ev.clientY > mid ? target.nextSibling : target);
      };
      const up = () => {
        item.classList.remove("is-dragging");
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        window.removeEventListener("pointercancel", up);
        save();
      };
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
      window.addEventListener("pointercancel", up);
    });
  }

  const syncAdForm = (form) => {
    const placement = form.querySelector('[name="placement"]');
    if (!placement) return;
    const isCampaign = placement.value === "modal";
    form.querySelectorAll("[data-ad-campaign]").forEach((el) => {
      el.hidden = !isCampaign;
    });
    form.querySelectorAll("[data-ad-rail]").forEach((el) => {
      el.hidden = isCampaign;
    });
    form.querySelectorAll("[data-ad-help-campaign]").forEach((el) => {
      el.hidden = !isCampaign;
    });
    form.querySelectorAll("[data-ad-label-campaign]").forEach((el) => {
      const campaign = el.getAttribute("data-ad-label-campaign");
      const rail = el.getAttribute("data-ad-label-rail");
      if (campaign && rail) el.textContent = isCampaign ? campaign : rail;
    });
  };
  const bindAdForms = (root = document) => {
    root.querySelectorAll("[data-ad-form]").forEach((form) => {
      if (form.dataset.adBound === "1") return;
      form.dataset.adBound = "1";
      const placement = form.querySelector('[name="placement"]');
      placement?.addEventListener("change", () => syncAdForm(form));
      syncAdForm(form);
    });
  };
  bindAdForms();
  document.body.addEventListener("htmx:afterSwap", (event) => bindAdForms(event.target));
})();
