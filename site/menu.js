/* Menus do portal: troca o menu nativo do navegador (a lista cinza do sistema) por um menu próprio, no computador.
   No celular fica o seletor do sistema, que já é o melhor jeito de escolher com o dedo.

   O <select> original continua na página, escondido, e segue sendo a fonte do valor: o resto do código lê
   select.value e escuta "input" como antes. Quando o código muda o valor ou troca as opções, o botão acompanha.

   Teclado: seta para baixo, Enter ou espaço abrem; setas e Home/End andam; Enter escolhe; Esc fecha; digitar
   uma letra pula para a opção. Lista longa (mais de 12 opções) ganha um campo para filtrar. */
(() => {
  if (!matchMedia("(hover: hover) and (pointer: fine)").matches) return;

  const desc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value");
  const idxDesc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "selectedIndex");
  const fold = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  const CHEV = `<svg class="mn-chev" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  const CHECK = `<svg class="mn-check" viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 6.2 5 8.6l4.5-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  // "Aquisição (616)" vira o nome e a contagem, que fica à direita
  const split = (t) => { const m = String(t).trim().match(/^(.*?)\s*\((\d[\d.]*)\)$/); return m ? [m[1], m[2]] : [String(t).trim(), ""]; };

  let pop = null, open = null; // o menu aberto: { sel, btn, items, active }
  let seq = 0;

  function label(sel, btn) {
    const o = sel.options[sel.selectedIndex];
    btn.querySelector(".mn-label").textContent = o ? split(o.textContent)[0] : "";
    // filtro ligado (valor diferente da primeira opção) fica em negrito, como o resto do que está escolhido
    btn.classList.toggle("is-set", sel.selectedIndex > 0);
  }

  function enhance(sel) {
    if (sel.dataset.mn) return;
    sel.dataset.mn = "1";
    const wrap = sel.parentElement;
    wrap.classList.add("mn");
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "mn-trigger";
    btn.id = sel.id ? `${sel.id}-mn` : `mn-${++seq}`;
    btn.setAttribute("aria-haspopup", "listbox");
    btn.setAttribute("aria-expanded", "false");
    if (sel.getAttribute("aria-label")) btn.setAttribute("aria-label", sel.getAttribute("aria-label"));
    btn.innerHTML = `<span class="mn-label"></span>${CHEV}`;
    sel.after(btn);
    sel.classList.add("mn-native");
    sel.tabIndex = -1;
    sel.setAttribute("aria-hidden", "true");
    const sync = () => label(sel, btn);
    // o código do portal muda select.value direto ("Limpar filtros"); o botão precisa saber
    Object.defineProperty(sel, "value", { configurable: true, get() { return desc.get.call(this); }, set(v) { desc.set.call(this, v); sync(); } });
    Object.defineProperty(sel, "selectedIndex", { configurable: true, get() { return idxDesc.get.call(this); }, set(v) { idxDesc.set.call(this, v); sync(); } });
    new MutationObserver(sync).observe(sel, { childList: true, subtree: true, attributes: true });
    sel.addEventListener("input", sync);
    sel.addEventListener("change", sync);
    btn.addEventListener("click", () => (open && open.sel === sel ? close(true) : show(sel, btn)));
    btn.addEventListener("keydown", (e) => {
      if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); show(sel, btn); }
    });
    sync();
  }

  function build() {
    pop = document.createElement("div");
    pop.className = "mn-pop";
    pop.hidden = true;
    pop.innerHTML = `<input class="mn-filter" type="search" placeholder="Filtrar" aria-label="Filtrar opções" autocomplete="off"><div class="mn-list" role="listbox" tabindex="-1"></div>`;
    document.body.append(pop);
    const list = pop.querySelector(".mn-list"), filter = pop.querySelector(".mn-filter");
    list.addEventListener("pointermove", (e) => { const it = e.target.closest(".mn-item"); if (it) setActive(open.items.indexOf(it), false); });
    list.addEventListener("click", (e) => { const it = e.target.closest(".mn-item"); if (it) choose(it); });
    filter.addEventListener("input", () => {
      const q = fold(filter.value.trim());
      for (const it of open.items) it.hidden = q && !fold(it.textContent).includes(q);
      // "saú" escolhe "Saúde" antes de "Alimentos (snacks saudáveis)": quem começa com o texto vem primeiro
      const starts = open.items.findIndex((it) => !it.hidden && fold(it.querySelector(".mn-name").textContent).startsWith(q));
      setActive(starts >= 0 ? starts : open.items.findIndex((it) => !it.hidden));
    });
    pop.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", (e) => { if (open && !pop.contains(e.target) && !open.btn.contains(e.target)) close(false); }, true);
    addEventListener("resize", () => open && close(false));
    addEventListener("scroll", (e) => { if (open && !pop.contains(e.target)) close(false); }, true);
  }

  function show(sel, btn) {
    if (!pop) build();
    if (open) close(false);
    const list = pop.querySelector(".mn-list"), filter = pop.querySelector(".mn-filter");
    const opts = [...sel.options].filter((o) => !o.hidden && !o.disabled);
    list.innerHTML = opts.map((o, i) => {
      const [name, count] = split(o.textContent);
      const on = o.index === sel.selectedIndex;
      return `<div class="mn-item${on ? " on" : ""}${i === 0 && sel.options[0] === o && o.value === "" ? " mn-all" : ""}" role="option" id="mn-o-${i}" aria-selected="${on}" data-i="${o.index}">${CHECK}<span class="mn-name"></span>${count ? `<span class="mn-count">${count}</span>` : ""}</div>`;
    }).join("");
    list.querySelectorAll(".mn-name").forEach((n, i) => { n.textContent = split(opts[i].textContent)[0]; });
    list.setAttribute("aria-labelledby", btn.id);
    const long = opts.length > 12;
    filter.hidden = !long;
    filter.value = "";
    const items = [...list.children];
    open = { sel, btn, items, active: -1 };
    btn.setAttribute("aria-expanded", "true");
    btn.classList.add("is-open");
    // posição: embaixo do botão, alinhado à esquerda; sem espaço embaixo, abre para cima
    pop.hidden = false;
    pop.style.minWidth = `${Math.max(btn.offsetWidth, 200)}px`;
    const r = btn.getBoundingClientRect();
    const h = Math.min(pop.scrollHeight, 380);
    const below = innerHeight - r.bottom - 12, up = below < Math.min(h, 260) && r.top > below; // só abre para cima se embaixo não couber quase nada
    // perto da borda direita, o menu se alinha pela direita do botão
    const w = pop.offsetWidth;
    pop.style.left = `${Math.max(12, r.left + w > innerWidth - 12 ? r.right - w : r.left)}px`;
    pop.style.top = up ? `${Math.max(12, r.top - h - 6)}px` : `${r.bottom + 6}px`;
    pop.style.maxHeight = `${up ? r.top - 18 : below}px`;
    pop.style.transformOrigin = `${r.left + w > innerWidth - 12 ? "right" : "left"} ${up ? "bottom" : "top"}`;
    pop.classList.remove("in");
    requestAnimationFrame(() => pop.classList.add("in"));
    const cur = items.findIndex((it) => it.classList.contains("on"));
    setActive(cur < 0 ? 0 : cur);
    (long ? filter : list).focus({ preventScroll: true });
  }

  function setActive(i, scroll = true) {
    if (!open) return;
    const { items } = open;
    items.forEach((it, k) => it.classList.toggle("active", k === i));
    open.active = i;
    const it = items[i];
    if (it) {
      pop.querySelector(".mn-list").setAttribute("aria-activedescendant", it.id);
      if (scroll) it.scrollIntoView({ block: "nearest" });
    }
  }

  function choose(it) {
    const { sel } = open;
    const i = +it.dataset.i;
    close(true);
    if (i === sel.selectedIndex) return;
    idxDesc.set.call(sel, i);
    sel.dispatchEvent(new Event("input", { bubbles: true }));
    sel.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function close(focus) {
    if (!open) return;
    const { btn } = open;
    btn.setAttribute("aria-expanded", "false");
    btn.classList.remove("is-open");
    pop.classList.remove("in");
    pop.hidden = true;
    open = null;
    if (focus) btn.focus({ preventScroll: true });
  }

  let typed = "", typedAt = 0;
  function onKey(e) {
    if (!open) return;
    const vis = open.items.map((it, k) => (it.hidden ? -1 : k)).filter((k) => k >= 0);
    const pos = vis.indexOf(open.active);
    if (e.key === "ArrowDown") { e.preventDefault(); setActive(vis[Math.min(vis.length - 1, pos + 1)]); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive(vis[Math.max(0, pos - 1)]); }
    else if (e.key === "Home") { e.preventDefault(); setActive(vis[0]); }
    else if (e.key === "End") { e.preventDefault(); setActive(vis[vis.length - 1]); }
    else if (e.key === "Enter") { e.preventDefault(); const it = open.items[open.active]; if (it && !it.hidden) choose(it); }
    else if (e.key === "Escape") { e.preventDefault(); close(true); }
    else if (e.key === "Tab") close(false);
    else if (e.key.length === 1 && e.target.classList.contains("mn-list")) {
      // digitar pula para a primeira opção que começa com o que foi digitado
      typed = Date.now() - typedAt > 700 ? e.key : typed + e.key;
      typedAt = Date.now();
      const k = vis.find((k) => fold(open.items[k].textContent).startsWith(fold(typed)));
      if (k != null) setActive(k);
    }
  }

  const run = () => document.querySelectorAll(".select-wrap select, .edition-pick select").forEach(enhance);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", run); else run();
})();
