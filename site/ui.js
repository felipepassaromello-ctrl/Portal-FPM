/* Acabamento de interface compartilhado por index.html e cias.html.
   1. Indicador deslizante do menu: uma pastilha que corre até o item escolhido. O menu é refeito pelo app a cada
      troca de aba; o indicador é recolocado e animado a partir da posição anterior. */
(() => {
  const nav = document.querySelector(".side-nav");
  if (!nav) return;
  let last = null;
  function place() {
    const cur = nav.querySelector('.nav-item[aria-current="page"], .nav-item.on');
    let ind = nav.querySelector(".nav-ind");
    if (!cur) { if (ind) ind.remove(); nav.classList.remove("has-ind"); return; }
    const fresh = !ind;
    if (fresh) {
      ind = document.createElement("span");
      ind.className = "nav-ind";
      ind.setAttribute("aria-hidden", "true");
      nav.prepend(ind);
    }
    const x = cur.offsetLeft, w = cur.offsetWidth;
    if (fresh && last) { // nasce onde estava e desliza até o novo item
      ind.style.setProperty("--ind-x", `${last.x}px`);
      ind.style.setProperty("--ind-w", `${last.w}px`);
      ind.classList.add("ready");
      void ind.offsetWidth;
    }
    ind.style.setProperty("--ind-x", `${x}px`);
    ind.style.setProperty("--ind-w", `${w}px`);
    if (!ind.classList.contains("ready")) requestAnimationFrame(() => ind.classList.add("ready"));
    nav.classList.add("has-ind");
    last = { x, w };
    // o item escolhido fica à vista na faixa rolável (celular)
    const nr = nav.getBoundingClientRect(), cr = cur.getBoundingClientRect();
    if (cr.left < nr.left + 8 || cr.right > nr.right - 8) nav.scrollTo({ left: cur.offsetLeft - (nav.clientWidth - w) / 2, behavior: "smooth" });
  }
  let raf = 0;
  const queue = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(place); };
  new MutationObserver((ms) => { if (ms.some((m) => !(m.target.classList && m.target.classList.contains("nav-ind")))) queue(); })
    .observe(nav, { childList: true, subtree: true, attributes: true, attributeFilter: ["aria-current", "class"] });
  addEventListener("resize", queue);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(queue);
  queue();
})();
