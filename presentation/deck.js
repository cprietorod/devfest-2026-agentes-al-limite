(() => {
  "use strict";

  const slides = Array.from(document.querySelectorAll(".slide"));
  const total = slides.length;
  if (total === 0) return;

  const progressFill = document.getElementById("progressFill");
  const slideCounter = document.getElementById("slideCounter");
  const btnPrev = document.getElementById("btnPrev");
  const btnNext = document.getElementById("btnNext");
  const btnNotes = document.getElementById("btnNotes");
  const btnCloseNotes = document.getElementById("btnCloseNotes");
  const notesDrawer = document.getElementById("notesDrawer");
  const notesTitle = document.getElementById("notesTitle");
  const notesBody = document.getElementById("notesBody");
  const btnOverview = document.getElementById("btnOverview");
  const btnCloseOverview = document.getElementById("btnCloseOverview");
  const overviewModal = document.getElementById("overviewModal");
  const overviewGrid = document.getElementById("overviewGrid");
  const btnFullscreen = document.getElementById("btnFullscreen");

  let currentIndex = 0;
  let notesOpen = false;
  let overviewOpen = false;
  let touchStartX = null;

  function pad2(n) {
    return String(n).padStart(2, "0");
  }

  function parseHash() {
    const match = window.location.hash.match(/^#slide-(\d+)$/);
    if (!match) return 0;
    const idx = parseInt(match[1], 10) - 1;
    return Number.isFinite(idx) ? Math.max(0, Math.min(total - 1, idx)) : 0;
  }

  function buildOverview() {
    overviewGrid.innerHTML = "";
    slides.forEach((slide, idx) => {
      const tile = document.createElement("button");
      tile.type = "button";
      tile.className = "overview-tile";
      tile.dataset.index = String(idx);

      const num = document.createElement("span");
      num.className = "overview-num";
      num.textContent = `${pad2(idx + 1)} / ${pad2(total)}`;

      const title = document.createElement("span");
      title.className = "overview-title";
      title.textContent = slide.dataset.title || `Diapositiva ${idx + 1}`;

      const tag = document.createElement("span");
      tag.className = "overview-tag";
      tag.textContent = slide.dataset.tag || "";

      tile.append(num, title, tag);
      tile.addEventListener("click", () => {
        goTo(idx);
        setOverview(false);
      });
      overviewGrid.appendChild(tile);
    });
  }

  function syncMedia(activeIdx) {
    slides.forEach((slide, idx) => {
      const videos = slide.querySelectorAll("video");
      videos.forEach((video) => {
        if (idx === activeIdx) {
          video.play().catch(() => {});
        } else {
          video.pause();
        }
      });
    });
  }

  function syncNotes(idx) {
    const slide = slides[idx];
    const aside = slide.querySelector(".speaker-notes");
    const title = slide.dataset.title || `Slide ${pad2(idx + 1)}`;
    notesTitle.textContent = `Notas del orador · ${pad2(idx + 1)}/${pad2(total)} — ${title}`;
    notesBody.innerHTML = aside ? aside.innerHTML : "<p>Sin notas para esta diapositiva.</p>";
  }

  function syncOverviewHighlight(idx) {
    const tiles = overviewGrid.querySelectorAll(".overview-tile");
    tiles.forEach((tile, i) => {
      tile.classList.toggle("is-current", i === idx);
    });
  }

  // --- Simulador de saltos (taxímetro animado) ---
  const simTimers = new Map();

  function stopSim(el) {
    const t = simTimers.get(el);
    if (t) window.clearInterval(t);
    simTimers.set(el, null);
  }

  function runSim(el) {
    stopSim(el);
    const stop = Number(el.dataset.stop);
    const total = Number(el.dataset.cost);
    const max = Number(el.dataset.max) || total;
    const num = el.querySelector(".hop-num");
    const cost = el.querySelector(".hop-cost");
    const ball = el.querySelector(".hop-ball");
    const status = el.querySelector(".hop-status");
    const meter = el.querySelector(".hop-meter span");
    const nodes = el.querySelectorAll(".hop-node");
    let n = 0;
    el.classList.remove("is-done");
    num.textContent = "0";
    cost.textContent = "$0.0000";
    meter.style.width = "0%";
    ball.classList.remove("right");
    nodes.forEach((node) => node.classList.remove("is-hit"));
    status.textContent = el.dataset.running || "corriendo…";
    simTimers.set(el, window.setInterval(() => {
      n += 1;
      const c = (total * n) / stop;
      num.textContent = String(n);
      cost.textContent = `$${c.toFixed(4)}`;
      meter.style.width = `${Math.min(100, (c / max) * 100)}%`;
      ball.classList.toggle("right", n % 2 === 1);
      nodes.forEach((node, i) => node.classList.toggle("is-hit", i === (n % 2 === 1 ? 1 : 0)));
      if (n >= stop) {
        stopSim(el);
        el.classList.add("is-done");
        status.textContent = el.dataset.done || "listo";
      }
    }, 620));
  }

  function syncSims(activeIdx) {
    slides.forEach((slide, idx) => {
      slide.querySelectorAll(".hop-sim").forEach((el) => {
        if (idx === activeIdx) runSim(el);
        else stopSim(el);
      });
    });
  }

  // --- Números que suben al entrar a la diapositiva ---
  function runCountups(slide) {
    slide.querySelectorAll(".countup").forEach((el) => {
      const to = Number(el.dataset.to);
      const dec = Number(el.dataset.dec || 0);
      const pre = el.dataset.prefix || "";
      const suf = el.dataset.suffix || "";
      const t0 = performance.now();
      const step = (t) => {
        const p = Math.min(1, (t - t0) / 1100);
        el.textContent = `${pre}${(to * (1 - Math.pow(1 - p, 3))).toFixed(dec)}${suf}`;
        if (p < 1) window.requestAnimationFrame(step);
      };
      window.requestAnimationFrame(step);
    });
  }

  // --- Fragmentos: un elemento por clic antes de avanzar de diapositiva ---
  function next() {
    const hidden = slides[currentIndex].querySelector(".frag:not(.is-shown)");
    if (hidden) {
      hidden.classList.add("is-shown");
      return;
    }
    goTo(currentIndex + 1, true, false);
  }

  function goTo(index, updateHash = true, revealAll = true) {
    const clamped = Math.max(0, Math.min(total - 1, index));
    currentIndex = clamped;

    slides.forEach((slide, idx) => {
      slide.classList.remove("is-active", "is-prev");
      if (idx === currentIndex) {
        slide.classList.add("is-active");
      } else if (idx < currentIndex) {
        slide.classList.add("is-prev");
      }
    });

    const activeSlide = slides[currentIndex];
    document.body.dataset.theme = activeSlide.dataset.theme || "hero";
    activeSlide.querySelectorAll(".frag").forEach((f) => f.classList.toggle("is-shown", revealAll));

    const pct = ((currentIndex + 1) / total) * 100;
    progressFill.style.width = `${pct.toFixed(2)}%`;
    slideCounter.textContent = `${pad2(currentIndex + 1)} / ${pad2(total)}`;

    btnPrev.disabled = currentIndex === 0;
    btnNext.disabled = currentIndex === total - 1;

    syncNotes(currentIndex);
    syncOverviewHighlight(currentIndex);
    syncMedia(currentIndex);
    syncSims(currentIndex);
    runCountups(activeSlide);

    if (updateHash) {
      const nextHash = `#slide-${currentIndex + 1}`;
      if (window.location.hash !== nextHash) {
        history.replaceState(null, "", nextHash);
      }
    }
  }

  function setNotes(open) {
    notesOpen = Boolean(open);
    notesDrawer.classList.toggle("is-open", notesOpen);
    btnNotes.classList.toggle("is-active", notesOpen);
  }

  function setOverview(open) {
    overviewOpen = Boolean(open);
    overviewModal.classList.toggle("is-open", overviewOpen);
    btnOverview.classList.toggle("is-active", overviewOpen);
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  }

  // Click-to-copy command blocks
  document.querySelectorAll(".cmd-block[data-copy]").forEach((block) => {
    block.addEventListener("click", () => {
      const cmd = block.dataset.copy;
      if (!cmd || !navigator.clipboard) return;
      navigator.clipboard.writeText(cmd).then(() => {
        block.classList.add("copied");
        const hint = block.querySelector(".copy-hint");
        if (hint) hint.textContent = "Copiado ✓";
        window.setTimeout(() => {
          block.classList.remove("copied");
          if (hint) hint.textContent = "Click para copiar";
        }, 1400);
      }).catch(() => {});
    });
  });

  // Button bindings
  btnPrev.addEventListener("click", () => goTo(currentIndex - 1));
  btnNext.addEventListener("click", next);
  document.querySelectorAll(".hop-replay").forEach((btn) => {
    btn.addEventListener("click", () => runSim(btn.closest(".hop-sim")));
  });
  btnNotes.addEventListener("click", () => setNotes(!notesOpen));
  btnCloseNotes.addEventListener("click", () => setNotes(false));
  btnOverview.addEventListener("click", () => setOverview(!overviewOpen));
  btnCloseOverview.addEventListener("click", () => setOverview(false));
  btnFullscreen.addEventListener("click", toggleFullscreen);

  document.addEventListener("fullscreenchange", () => {
    btnFullscreen.classList.toggle("is-active", Boolean(document.fullscreenElement));
  });

  // Keyboard navigation
  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;

    const key = e.key;

    if (key === "Escape") {
      if (overviewOpen) {
        e.preventDefault();
        setOverview(false);
        return;
      }
      if (notesOpen) {
        e.preventDefault();
        setNotes(false);
        return;
      }
      return;
    }

    if (key === "o" || key === "O") {
      e.preventDefault();
      setOverview(!overviewOpen);
      return;
    }

    if (key === "s" || key === "S") {
      e.preventDefault();
      setNotes(!notesOpen);
      return;
    }

    if (key === "f" || key === "F") {
      e.preventDefault();
      toggleFullscreen();
      return;
    }

    if (overviewOpen) return;

    if (key === "ArrowRight" || key === "PageDown" || key === " ") {
      e.preventDefault();
      next();
    } else if (key === "ArrowLeft" || key === "PageUp") {
      e.preventDefault();
      goTo(currentIndex - 1);
    } else if (key === "Home") {
      e.preventDefault();
      goTo(0);
    } else if (key === "End") {
      e.preventDefault();
      goTo(total - 1);
    }
  });

  // Touch swipe navigation
  document.addEventListener("touchstart", (e) => {
    if (e.touches.length === 1) {
      touchStartX = e.touches[0].clientX;
    }
  }, { passive: true });

  document.addEventListener("touchend", (e) => {
    if (touchStartX === null || overviewOpen) return;
    const dx = e.changedTouches[0].clientX - touchStartX;
    touchStartX = null;
    if (Math.abs(dx) > 50) {
      if (dx < 0) next();
      else goTo(currentIndex - 1);
    }
  }, { passive: true });

  window.addEventListener("hashchange", () => {
    goTo(parseHash(), false);
  });

  // Initialize
  buildOverview();
  goTo(parseHash(), true);
})();
