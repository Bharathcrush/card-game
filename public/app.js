(() => {
  "use strict";

  const COUNTRY_THEMES = {
    IND: { grad: "linear-gradient(90deg,#1d4ed8,#38bdf8,#f97316)", bg: "linear-gradient(160deg,#123466 0%,#091b33 100%)" },
    AUS: { grad: "linear-gradient(90deg,#facc15,#15803d)", bg: "linear-gradient(160deg,#3d360d 0%,#0e2318 100%)" },
    ENG: { grad: "linear-gradient(90deg,#e11d48,#1d4ed8)", bg: "linear-gradient(160deg,#4c1227 0%,#10203a 100%)" },
    SA:  { grad: "linear-gradient(90deg,#16a34a,#facc15)", bg: "linear-gradient(160deg,#0f3d23 0%,#0d2219 100%)" },
    PAK: { grad: "linear-gradient(90deg,#10b981,#065f46)", bg: "linear-gradient(160deg,#0b3d2c 0%,#071b16 100%)" },
    NZ:  { grad: "linear-gradient(90deg,#94a3b8,#1e293b)", bg: "linear-gradient(160deg,#24303e 0%,#0c131b 100%)" },
    AFG: { grad: "linear-gradient(90deg,#2563eb,#dc2626)", bg: "linear-gradient(160deg,#122e61 0%,#2b1019 100%)" },
    WI:  { grad: "linear-gradient(90deg,#9f1239,#f59e0b)", bg: "linear-gradient(160deg,#4c1122 0%,#1c1317 100%)" },
    SL:  { grad: "linear-gradient(90deg,#1e40af,#f59e0b)", bg: "linear-gradient(160deg,#152b61 0%,#1a1c28 100%)" },
    BAN: { grad: "linear-gradient(90deg,#059669,#dc2626)", bg: "linear-gradient(160deg,#0b3b2e 0%,#261317 100%)" },
    ZIM: { grad: "linear-gradient(90deg,#dc2626,#eab308)", bg: "linear-gradient(160deg,#4a1515 0%,#1d1d11 100%)" },
    NAM: { grad: "linear-gradient(90deg,#1d4ed8,#dc2626)", bg: "linear-gradient(160deg,#142c5c 0%,#0f1a2b 100%)" },
    SCO: { grad: "linear-gradient(90deg,#1e3a8a,#38bdf8)", bg: "linear-gradient(160deg,#132854 0%,#0b1726 100%)" },
    NEP: { grad: "linear-gradient(90deg,#dc2626,#1d4ed8)", bg: "linear-gradient(160deg,#491321 0%,#112242 100%)" },
    IRE: { grad: "linear-gradient(90deg,#16a34a,#84cc16)", bg: "linear-gradient(160deg,#0f3b21 0%,#0b1f16 100%)" },
    NED: { grad: "linear-gradient(90deg,#f97316,#ea580c)", bg: "linear-gradient(160deg,#4d210b 0%,#1b120e 100%)" },
    USA: { grad: "linear-gradient(90deg,#1d4ed8,#dc2626)", bg: "linear-gradient(160deg,#142857 0%,#26111b 100%)" },
    OMA: { grad: "linear-gradient(90deg,#dc2626,#f8fafc,#16a34a)", bg: "linear-gradient(160deg,#471515 0%,#0d241b 100%)" },
    UAE: { grad: "linear-gradient(90deg,#15803d,#dc2626,#94a3b8)", bg: "linear-gradient(160deg,#172e22 0%,#161822 100%)" },
    CAN: { grad: "linear-gradient(90deg,#dc2626,#f8fafc,#dc2626)", bg: "linear-gradient(160deg,#471313 0%,#1b1214 100%)" },
    ITA: { grad: "linear-gradient(90deg,#0284c7,#1d4ed8)", bg: "linear-gradient(160deg,#0c2f4f 0%,#091829 100%)" },
  };

  const STAT_DEFS = [
    { key: "iccRank", label: "ICC Rank", dir: "↓ Lower wins", format: (v) => (v == null ? "—" : `#${v}`) },
    { key: "runs", label: "Runs", dir: "↑ Higher wins", format: (v) => (v == null ? "—" : Number(v).toLocaleString()) },
    { key: "average", label: "Average", dir: "↑ Higher wins", format: (v) => (v == null ? "—" : Number(v).toFixed(2)) },
    { key: "wickets", label: "Wickets", dir: "↑ Higher wins", format: (v) => (v == null ? "—" : Number(v).toLocaleString()) },
    { key: "economy", label: "Economy", dir: "↓ Lower wins", format: (v) => (v == null ? "—" : Number(v).toFixed(2)) },
  ];

  // App state
  let serverInfo = null;
  let createFormat = "ODI";
  let createDeckSize = 24;
  let albumFormat = "ODI";
  let albumRole = "ALL";
  let albumSearch = "";
  let albumCache = {};
  let rematchFormat = "ODI";

  let session = loadSession(); // { roomCode, token, playerId }
  let roomState = null;
  let pollAbort = null;
  let pollActive = false;
  let lastVersionSeen = 0;
  let lastRevealKey = null;
  let soundMuted = localStorage.getItem("ct_muted") === "1";
  let actionBusy = false;

  // Audio FX (zero external files)
  let audioCtx = null;
  function getAudio() {
    if (soundMuted) return null;
    if (!audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) audioCtx = new AC();
    }
    if (audioCtx && audioCtx.state === "suspended") {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  }

  function playTone(freq, duration = 0.14, type = "triangle", gainVal = 0.08, delay = 0) {
    const ctx = getAudio();
    if (!ctx) return;
    const now = ctx.currentTime + delay;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = type;
    osc.frequency.setValueAtTime(freq, now);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.exponentialRampToValueAtTime(gainVal, now + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(now);
    osc.stop(now + duration + 0.02);
  }

  const sfx = {
    tap: () => playTone(520, 0.06, "sine", 0.05),
    call: () => {
      playTone(440, 0.09, "triangle", 0.07, 0);
      playTone(620, 0.12, "triangle", 0.07, 0.06);
    },
    win: () => {
      playTone(523, 0.14, "triangle", 0.08, 0);
      playTone(659, 0.14, "triangle", 0.08, 0.09);
      playTone(784, 0.24, "triangle", 0.09, 0.18);
    },
    lose: () => {
      playTone(300, 0.18, "sawtooth", 0.04, 0);
      playTone(230, 0.25, "sawtooth", 0.035, 0.12);
    },
    tie: () => {
      playTone(360, 0.12, "square", 0.04, 0);
      playTone(360, 0.16, "square", 0.04, 0.13);
    },
    champion: () => {
      [523, 659, 784, 1046].forEach((f, i) => playTone(f, 0.28, "triangle", 0.09, i * 0.11));
    },
  };

  // Helpers
  const $ = (id) => document.getElementById(id);

  function loadSession() {
    try {
      const raw = localStorage.getItem("ct_session");
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }
  function saveSession(s) {
    session = s;
    if (s) localStorage.setItem("ct_session", JSON.stringify(s));
    else localStorage.removeItem("ct_session");
  }

  let toastTimer = null;
  function showToast(msg, duration = 2600) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), duration);
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function getInitials(name) {
    return String(name || "?")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() || "")
      .join("");
  }

  function setSegmentedActive(containerId, attr, value) {
    const box = $(containerId);
    if (!box) return;
    box.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.classList.toggle("active", String(btn.dataset[attr]) === String(value));
    });
  }

  function updateSoundUI() {
    $("soundIcon").textContent = soundMuted ? "🔇" : "🔊";
  }

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      ...opts,
      headers: {
        "Content-Type": "application/json",
        ...(opts.headers || {}),
      },
    });
    let data = {};
    try {
      data = await res.json();
    } catch {
      data = {};
    }
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  // Card Rendering
  function buildTrumpCard(card, formatLabel, options = {}) {
    const {
      interactive = false,
      highlightStat = null,
      highlightClass = "",
      cardClass = "",
      onPickStat = null,
    } = options;

    const theme = COUNTRY_THEMES[card.code] || COUNTRY_THEMES.IND;
    const tierClass = card.iccRank === 1 ? "tier-1" : card.iccRank === 2 ? "tier-2" : card.iccRank === 3 ? "tier-3" : "";
    const el = document.createElement("article");
    el.className = `trump-card ${tierClass} ${cardClass}`.trim();
    el.style.setProperty("--accent-grad", theme.grad);
    el.style.setProperty("--accent-bg", theme.bg);

    const initials = getInitials(card.name);
    const portraitInner = card.image
      ? `<img class="card-portrait-img" src="${escapeHtml(card.image)}" alt="${escapeHtml(card.name)}" loading="lazy" />`
      : `<div class="portrait-fallback"><span class="portrait-initials">${escapeHtml(initials)}</span><span class="country-pill">${escapeHtml(card.code)}</span></div>`;

    const statsHtml = STAT_DEFS.map((st) => {
      const val = card[st.key];
      const formatted = st.format(val);
      const isHighlight = highlightStat === st.key;
      const cls = [
        "stat-row",
        interactive ? "interactive" : "",
        isHighlight ? highlightClass || "selected-stat" : "",
      ]
        .filter(Boolean)
        .join(" ");
      const tag = interactive ? "button" : "div";
      const extraAttr = interactive ? `type="button" data-stat="${st.key}"` : "";
      return `
        <${tag} class="${cls}" ${extraAttr}>
          <span class="stat-left">
            <span class="stat-name">${st.label}</span>
            <span class="stat-dir">${st.dir}</span>
          </span>
          <span class="stat-value">${escapeHtml(formatted)}</span>
        </${tag}>
      `;
    }).join("");

    el.innerHTML = `
      <div class="card-accent-bar"></div>
      <div class="card-top-meta">
        <span class="rank-crest">${escapeHtml(card.role)} #${card.iccRank}</span>
        <span class="card-format-tag">${escapeHtml(formatLabel)}</span>
      </div>
      <div class="card-portrait-box">${portraitInner}</div>
      <div class="card-identity">
        <h3 class="card-player-name">${escapeHtml(card.name)}</h3>
        <div class="card-country-row">
          <span class="country-pill">${escapeHtml(card.code)}</span>
          <span>${escapeHtml(card.country)}</span>
          <span class="role-tag ${escapeHtml(card.role)}">${escapeHtml(card.roleLabel || card.role)}</span>
        </div>
      </div>
      <div class="card-stats">${statsHtml}</div>
    `;

    // Safe fallback if a downloaded image fails to load
    const img = el.querySelector(".card-portrait-img");
    if (img) {
      img.addEventListener("error", () => {
        const box = el.querySelector(".card-portrait-box");
        if (box) {
          box.innerHTML = `<div class="portrait-fallback"><span class="portrait-initials">${escapeHtml(initials)}</span><span class="country-pill">${escapeHtml(card.code)}</span></div>`;
        }
      });
    }

    if (interactive && onPickStat) {
      el.querySelectorAll(".stat-row.interactive").forEach((btn) => {
        btn.addEventListener("click", () => onPickStat(btn.dataset.stat));
      });
    }
    return el;
  }

  // Screen Management
  function showScreen(name) {
    $("homeScreen").classList.toggle("hidden", name !== "home");
    $("lobbyScreen").classList.toggle("hidden", name !== "lobby");
    $("gameScreen").classList.toggle("hidden", name !== "game");
    $("leaveRoomBtn").classList.toggle("hidden", name === "home");
    if (name === "home") {
      $("revealOverlay").classList.add("hidden");
      $("victoryOverlay").classList.add("hidden");
    }
  }

  function renderRoomState(state) {
    roomState = state;
    lastVersionSeen = state.version;

    if (state.phase === "lobby") {
      $("revealOverlay").classList.add("hidden");
      $("victoryOverlay").classList.add("hidden");
      showScreen("lobby");
      renderLobby(state);
    } else if (state.phase === "playing" || state.phase === "reveal") {
      $("victoryOverlay").classList.add("hidden");
      showScreen("game");
      renderGame(state);
      if (state.phase === "reveal" && state.lastReveal) {
        renderReveal(state);
      } else {
        $("revealOverlay").classList.add("hidden");
      }
    } else if (state.phase === "finished") {
      $("revealOverlay").classList.add("hidden");
      showScreen("game");
      renderGame(state);
      renderVictory(state);
    }
  }

  function getShareUrl(info) {
    const host = window.location.hostname;
    const isLocalHost = host === "localhost" || host === "127.0.0.1" || host === "::1";
    // When opened via a public HTTPS link (tunnel or cloud host), always share that exact URL!
    if (!isLocalHost) {
      return { url: window.location.origin, isPublic: !/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(host) };
    }
    if (info?.publicUrl) {
      return { url: info.publicUrl, isPublic: true };
    }
    return { url: info?.joinUrl || window.location.origin, isPublic: false };
  }

  function renderLobby(state) {
    const isHost = state.meId === state.hostId;
    $("lobbyRoomCode").textContent = state.code;
    $("lobbyFormatBadge").textContent = state.formatInfo?.label || state.format;
    $("lobbyPlayerCount").textContent = String(state.players.length);

    const share = getShareUrl(state.serverInfo);
    $("lobbyJoinUrl").textContent = share.url;
    $("lobbyShareLabel").textContent = share.isPublic
      ? "Share this public link with friends anywhere:"
      : "Friends on the same Wi-Fi open:";

    $("addBotBtn").classList.toggle("hidden", !isHost || state.players.length >= 6);

    const list = $("lobbyPlayerList");
    list.innerHTML = "";
    state.players.forEach((p) => {
      const row = document.createElement("div");
      row.className = "player-item";
      const badges = [];
      if (p.id === state.hostId) badges.push('<span class="tiny-badge host">HOST</span>');
      if (p.id === state.meId) badges.push('<span class="tiny-badge you">YOU</span>');
      if (p.isBot) badges.push('<span class="tiny-badge bot">BOT</span>');

      row.innerHTML = `
        <div class="player-item-left">
          <span class="avatar-dot" style="background:${escapeHtml(p.color)}">${escapeHtml(getInitials(p.name))}</span>
          <span class="player-name">${escapeHtml(p.name)}</span>
          <div class="player-badges">${badges.join("")}</div>
        </div>
        ${isHost && p.id !== state.hostId ? `<button class="kick-btn" title="Remove player" data-kick="${escapeHtml(p.id)}">✕</button>` : ""}
      `;
      const kickBtn = row.querySelector("[data-kick]");
      if (kickBtn) {
        kickBtn.addEventListener("click", () => handleKick(kickBtn.dataset.kick));
      }
      list.appendChild(row);
    });

    setSegmentedActive("lobbyFormatTabs", "format", state.format);
    setSegmentedActive("lobbyDeckTabs", "size", state.deckSize);
    $("lobbyFormatTabs").querySelectorAll(".seg-btn").forEach((b) => (b.disabled = !isHost));
    $("lobbyDeckTabs").querySelectorAll(".seg-btn").forEach((b) => (b.disabled = !isHost));

    const n = state.players.length;
    const avail = state.availableCards || 100;
    const each = Math.floor(Math.min(state.deckSize, avail) / Math.max(n, 1));
    $("lobbyDealPreview").textContent =
      n < 2
        ? `${avail} ${state.formatInfo?.label || state.format} stars available — add a friend or Bot!`
        : `Each player starts with ${each} ${state.formatInfo?.label || state.format} cards (${each * n} dealt from ${avail})`;

    $("startGameBtn").classList.toggle("hidden", !isHost);
    $("startGameBtn").disabled = n < 2;
    $("lobbyWaitText").classList.toggle("hidden", isHost);
  }

  function renderGame(state) {
    $("hudRoomCode").textContent = `ROOM ${state.code}`;
    $("hudFormat").textContent = state.formatInfo?.label || state.format;
    $("hudRound").textContent = `RD ${state.roundNumber}`;

    const potEl = $("hudPot");
    if (state.potSize > 0) {
      potEl.textContent = `CLASH POT · ${state.potSize}`;
      potEl.classList.remove("hidden");
    } else {
      potEl.classList.add("hidden");
    }

    const strip = $("scoreboardStrip");
    strip.innerHTML = "";
    state.players.forEach((p) => {
      const pill = document.createElement("div");
      const isTurn = state.phase === "playing" && p.id === state.turnPlayerId;
      pill.className = `score-pill ${isTurn ? "active-turn" : ""} ${p.eliminated ? "eliminated" : ""}`;
      pill.innerHTML = `
        <span class="avatar-dot" style="background:${escapeHtml(p.color)}">${escapeHtml(getInitials(p.name))}</span>
        <span class="score-name">${escapeHtml(p.name)}${p.id === state.meId ? " (You)" : ""}</span>
        <span class="score-cards">${p.cardCount}</span>
      `;
      strip.appendChild(pill);
    });

    const isMyTurn = state.phase === "playing" && state.turnPlayerId === state.meId;
    const turnPlayer = state.players.find((p) => p.id === state.turnPlayerId);
    const banner = $("turnBanner");
    banner.classList.toggle("my-turn", isMyTurn);

    if (state.phase === "playing") {
      $("turnText").textContent = isMyTurn
        ? "YOUR TURN — Tap a stat to challenge everyone!"
        : `Waiting for ${turnPlayer ? turnPlayer.name : "player"} to choose a stat…`;
    } else if (state.phase === "reveal") {
      $("turnText").textContent = "Round showdown!";
    } else {
      $("turnText").textContent = "Match complete!";
    }

    const dock = $("myCardDock");
    const spec = $("spectatorPanel");

    if (state.myCardCount === 0 && state.phase === "playing") {
      dock.innerHTML = "";
      spec.classList.remove("hidden");
      return;
    }
    spec.classList.add("hidden");

    if (state.phase === "playing" && state.myTopCard) {
      dock.innerHTML = "";
      const wrap = document.createElement("div");
      wrap.className = "card-stack-wrap";
      if (state.myCardCount > 2) wrap.insertAdjacentHTML("beforeend", '<div class="stack-back layer-2"></div>');
      if (state.myCardCount > 1) wrap.insertAdjacentHTML("beforeend", '<div class="stack-back layer-1"></div>');

      const cardEl = buildTrumpCard(state.myTopCard, state.formatInfo?.label || state.format, {
        interactive: isMyTurn && !actionBusy,
        onPickStat: handlePlayStat,
      });
      wrap.appendChild(cardEl);
      dock.appendChild(wrap);

      const cap = document.createElement("div");
      cap.className = "card-count-caption";
      cap.textContent = `You hold ${state.myCardCount} card${state.myCardCount === 1 ? "" : "s"}${state.potSize > 0 ? ` · ${state.potSize} up for grabs in the Pot!` : ""}`;
      dock.appendChild(cap);
    }
  }

  function renderReveal(state) {
    const rev = state.lastReveal;
    if (!rev) return;

    const revealKey = `${state.code}-${rev.roundNumber}-${state.version}`;
    if (lastRevealKey !== revealKey) {
      lastRevealKey = revealKey;
      if (rev.isTie) sfx.tie();
      else if (rev.winnerId === state.meId) sfx.win();
      else sfx.lose();
    }

    $("revealStatBadge").textContent = `${rev.statLabel.toUpperCase()} · ${rev.higherWins ? "HIGHER WINS ↑" : "LOWER WINS ↓"}`;
    const head = $("revealHeadline");
    const sub = $("revealSubline");

    if (rev.isTie) {
      head.className = "reveal-headline tie";
      head.textContent = "CLASH! IT'S A TIE!";
      sub.textContent = `${rev.potSizeAfter} card${rev.potSizeAfter === 1 ? "" : "s"} now in the pot — winner of the next round sweeps them all!`;
    } else {
      head.className = "reveal-headline win";
      head.textContent = rev.winnerId === state.meId ? "YOU WIN THIS ROUND!" : `${rev.winnerName.toUpperCase()} WINS!`;
      sub.textContent = `${rev.callerName} called ${rev.statLabel} · ${rev.winnerName} collects ${rev.cardsAwarded} card${rev.cardsAwarded === 1 ? "" : "s"}.`;
    }

    const grid = $("revealGrid");
    grid.innerHTML = "";
    rev.entries.forEach((entry) => {
      const isWinner = !rev.isTie && entry.playerId === rev.winnerId;
      const isTied = rev.isTie && rev.tiedPlayerIds.includes(entry.playerId);
      const wrap = document.createElement("div");
      wrap.className = "reveal-entry";

      const ownerClass = isWinner ? "winner" : isTied ? "tied" : "";
      const prefix = isWinner ? "👑 " : isTied ? "⚔️ " : "";
      wrap.innerHTML = `<div class="reveal-owner ${ownerClass}">${prefix}${escapeHtml(entry.playerName)}${entry.playerId === state.meId ? " (You)" : ""}</div>`;

      const cardEl = buildTrumpCard(entry.card, state.formatInfo?.label || state.format, {
        interactive: false,
        highlightStat: rev.stat,
        highlightClass: isWinner ? "winner-stat" : "selected-stat",
        cardClass: isWinner ? "winner-card" : isTied ? "tied-card" : "dimmed-card",
      });
      wrap.appendChild(cardEl);
      grid.appendChild(wrap);
    });

    const activeLeft = state.players.filter((p) => !p.eliminated).length;
    $("nextRoundBtn").textContent = activeLeft <= 1 ? "See Champion →" : "Next Round →";
    $("revealOverlay").classList.remove("hidden");
  }

  function renderVictory(state) {
    const winner = state.players.find((p) => p.id === state.winnerId) || state.players[0];
    sfx.champion();
    $("victoryTitle").textContent = winner ? (winner.id === state.meId ? "YOU ARE CHAMPION!" : `${winner.name} Wins!`) : "Match Complete";
    $("victorySub").textContent = `${state.formatInfo?.label || state.format} Series · ${state.roundNumber} rounds played`;

    const standings = [...state.players].sort((a, b) => b.cardCount - a.cardCount || b.roundsWon - a.roundsWon);
    const list = $("standingsList");
    list.innerHTML = "";
    standings.forEach((p, idx) => {
      const row = document.createElement("div");
      row.className = `standing-row ${idx === 0 ? "first" : ""}`;
      const medal = idx === 0 ? "🥇" : idx === 1 ? "🥈" : idx === 2 ? "🥉" : `#${idx + 1}`;
      row.innerHTML = `
        <span>${medal} ${escapeHtml(p.name)}${p.id === state.meId ? " (You)" : ""}</span>
        <span>${p.roundsWon} rd won · ${p.cardCount} cards</span>
      `;
      list.appendChild(row);
    });

    const isHost = state.meId === state.hostId;
    rematchFormat = state.format;
    setSegmentedActive("rematchFormatTabs", "format", rematchFormat);
    $("victoryHostControls").classList.toggle("hidden", !isHost);
    $("victoryWaitHint").classList.toggle("hidden", isHost);
    $("victoryOverlay").classList.remove("hidden");
  }

  // Long-polling Loop
  function stopPolling() {
    pollActive = false;
    if (pollAbort) {
      pollAbort.abort();
      pollAbort = null;
    }
  }

  async function startPolling() {
    stopPolling();
    if (!session) return;
    pollActive = true;

    while (pollActive && session) {
      pollAbort = new AbortController();
      try {
        const url = `/api/room/${encodeURIComponent(session.roomCode)}/state?token=${encodeURIComponent(session.token)}&since=${lastVersionSeen}`;
        const res = await fetch(url, { signal: pollAbort.signal });
        if (res.status === 403 || res.status === 404) {
          saveSession(null);
          roomState = null;
          stopPolling();
          showScreen("home");
          showToast("Room ended or session expired.");
          return;
        }
        if (res.ok) {
          const data = await res.json();
          if (!pollActive) break;
          if (!roomState || data.version !== lastVersionSeen) {
            renderRoomState(data);
          }
        } else {
          await new Promise((r) => setTimeout(r, 1200));
        }
      } catch (err) {
        if (err.name === "AbortError") break;
        await new Promise((r) => setTimeout(r, 1500));
      }
    }
  }

  // Actions
  function getPlayerName() {
    const val = $("playerNameInput").value.trim();
    if (val) localStorage.setItem("ct_name", val);
    return val;
  }

  async function handleCreateRoom() {
    const name = getPlayerName();
    if (!name) {
      showToast("Please enter your name first!");
      $("playerNameInput").focus();
      return;
    }
    sfx.tap();
    try {
      const data = await api("/api/room/create", {
        method: "POST",
        body: JSON.stringify({ name, format: createFormat, deckSize: createDeckSize }),
      });
      saveSession({ roomCode: data.roomCode, token: data.token, playerId: data.playerId });
      lastVersionSeen = 0;
      renderRoomState(data.state);
      startPolling();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleJoinRoom() {
    const name = getPlayerName();
    if (!name) {
      showToast("Please enter your name first!");
      $("playerNameInput").focus();
      return;
    }
    const code = $("roomCodeInput").value.trim().toUpperCase();
    if (!code || code.length < 4) {
      showToast("Enter the 4-letter room code!");
      $("roomCodeInput").focus();
      return;
    }
    sfx.tap();
    try {
      const data = await api("/api/room/join", {
        method: "POST",
        body: JSON.stringify({ name, code }),
      });
      saveSession({ roomCode: data.roomCode, token: data.token, playerId: data.playerId });
      lastVersionSeen = 0;
      renderRoomState(data.state);
      startPolling();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function postRoomAction(action, payload = {}) {
    if (!session) return null;
    return api(`/api/room/${encodeURIComponent(session.roomCode)}/${action}`, {
      method: "POST",
      body: JSON.stringify({ token: session.token, ...payload }),
    });
  }

  async function handleLobbySetting(payload) {
    try {
      const data = await postRoomAction("settings", payload);
      if (data?.state) renderRoomState(data.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleAddBot() {
    sfx.tap();
    try {
      const data = await postRoomAction("add-bot");
      if (data?.state) renderRoomState(data.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleKick(playerId) {
    try {
      const data = await postRoomAction("kick", { playerId });
      if (data?.state) renderRoomState(data.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleStartGame() {
    sfx.call();
    try {
      const data = await postRoomAction("start");
      if (data?.state) renderRoomState(data.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handlePlayStat(stat) {
    if (actionBusy) return;
    actionBusy = true;
    sfx.call();
    try {
      const data = await postRoomAction("play", { stat });
      if (data?.state) renderRoomState(data.state);
    } catch (err) {
      showToast(err.message);
    } finally {
      actionBusy = false;
    }
  }

  async function handleNextRound() {
    sfx.tap();
    try {
      const data = await postRoomAction("next");
      if (data?.state) renderRoomState(data.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleRematch() {
    sfx.tap();
    try {
      const data = await postRoomAction("rematch", { format: rematchFormat });
      if (data?.state) renderRoomState(data.state);
    } catch (err) {
      showToast(err.message);
    }
  }

  async function handleLeaveRoom() {
    stopPolling();
    if (session) {
      try {
        await postRoomAction("leave");
      } catch {
        // ignore
      }
    }
    saveSession(null);
    roomState = null;
    lastVersionSeen = 0;
    showScreen("home");
  }

  // Copy helper (works on http:// LAN IPs where clipboard API may be restricted)
  async function copyText(text, successMsg) {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }
      showToast(successMsg);
    } catch {
      showToast(`Copy: ${text}`);
    }
  }

  // Album Modal
  async function openAlbum() {
    sfx.tap();
    $("albumOverlay").classList.remove("hidden");
    await loadAndRenderAlbum();
  }

  async function loadAndRenderAlbum() {
    if (!albumCache[albumFormat]) {
      try {
        const data = await api(`/api/cards?format=${encodeURIComponent(albumFormat)}`);
        albumCache[albumFormat] = data;
      } catch (err) {
        showToast(err.message);
        return;
      }
    }
    const bundle = albumCache[albumFormat];
    const q = albumSearch.trim().toLowerCase();
    const filtered = bundle.info.players.filter((p) => {
      if (albumRole !== "ALL" && p.role !== albumRole) return false;
      if (q && !p.name.toLowerCase().includes(q) && !p.country.toLowerCase().includes(q) && !p.code.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
    $("albumMetaText").textContent = `${bundle.info.fullName} · Showing ${filtered.length} of ${bundle.info.players.length} cards · Updated ${bundle.info.updated}`;
    const grid = $("albumGrid");
    grid.innerHTML = "";
    filtered.forEach((p) => {
      grid.appendChild(buildTrumpCard(p, bundle.info.label, { interactive: false }));
    });
  }

  // Event Wiring
  function bindEvents() {
    $("soundToggleBtn").addEventListener("click", () => {
      soundMuted = !soundMuted;
      localStorage.setItem("ct_muted", soundMuted ? "1" : "0");
      updateSoundUI();
      if (!soundMuted) sfx.tap();
    });

    $("brandBtn").addEventListener("click", () => {
      if (!session) showScreen("home");
    });
    $("openAlbumBtn").addEventListener("click", openAlbum);
    $("closeAlbumBtn").addEventListener("click", () => $("albumOverlay").classList.add("hidden"));
    $("albumOverlay").addEventListener("click", (e) => {
      if (e.target === $("albumOverlay")) $("albumOverlay").classList.add("hidden");
    });

    $("leaveRoomBtn").addEventListener("click", handleLeaveRoom);
    $("victoryHomeBtn").addEventListener("click", handleLeaveRoom);

    $("createRoomBtn").addEventListener("click", handleCreateRoom);
    $("joinRoomBtn").addEventListener("click", handleJoinRoom);
    $("roomCodeInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") handleJoinRoom();
    });
    $("roomCodeInput").addEventListener("input", (e) => {
      e.target.value = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "");
    });

    $("createFormatTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      createFormat = btn.dataset.format;
      setSegmentedActive("createFormatTabs", "format", createFormat);
    });
    $("createDeckTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      createDeckSize = Number(btn.dataset.size);
      setSegmentedActive("createDeckTabs", "size", createDeckSize);
    });

    $("lobbyFormatTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || btn.disabled) return;
      handleLobbySetting({ format: btn.dataset.format });
    });
    $("lobbyDeckTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn || btn.disabled) return;
      handleLobbySetting({ deckSize: Number(btn.dataset.size) });
    });

    $("copyCodeBtn").addEventListener("click", () => {
      if (roomState) copyText(roomState.code, `Copied room code ${roomState.code}!`);
    });
    $("copyLinkBtn").addEventListener("click", () => {
      const share = getShareUrl(roomState?.serverInfo);
      copyText(share.url, "Link copied! Share it with friends.");
    });

    $("addBotBtn").addEventListener("click", handleAddBot);
    $("startGameBtn").addEventListener("click", handleStartGame);
    $("nextRoundBtn").addEventListener("click", handleNextRound);
    $("rematchBtn").addEventListener("click", handleRematch);

    $("rematchFormatTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      rematchFormat = btn.dataset.format;
      setSegmentedActive("rematchFormatTabs", "format", rematchFormat);
    });

    $("albumFormatTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      albumFormat = btn.dataset.format;
      setSegmentedActive("albumFormatTabs", "format", albumFormat);
      loadAndRenderAlbum();
    });
    $("albumRoleTabs").addEventListener("click", (e) => {
      const btn = e.target.closest(".seg-btn");
      if (!btn) return;
      albumRole = btn.dataset.role;
      setSegmentedActive("albumRoleTabs", "role", albumRole);
      loadAndRenderAlbum();
    });
    $("albumSearchInput").addEventListener("input", (e) => {
      albumSearch = e.target.value;
      loadAndRenderAlbum();
    });
  }

  async function init() {
    updateSoundUI();
    bindEvents();

    const savedName = localStorage.getItem("ct_name");
    if (savedName) $("playerNameInput").value = savedName;

    try {
      const info = await api("/api/info");
      serverInfo = info.server;
      if (info.meta?.updated) {
        $("heroUpdated").textContent = info.meta.updated.toUpperCase();
      }
      if (serverInfo) {
        const share = getShareUrl(serverInfo);
        $("homeWifiUrl").textContent = share.url;
        $("homeShareLabel").textContent = share.isPublic
          ? "Play anywhere — share this link:"
          : "Friends on this Wi-Fi open:";
        $("homeWifiTip").classList.remove("hidden");
      }
    } catch {
      // ignore if offline
    }

    // Resume existing room if still valid
    if (session?.roomCode && session?.token) {
      try {
        const res = await fetch(
          `/api/room/${encodeURIComponent(session.roomCode)}/state?token=${encodeURIComponent(session.token)}&since=0`
        );
        if (res.ok) {
          const data = await res.json();
          renderRoomState(data);
          startPolling();
          return;
        }
      } catch {
        // ignore
      }
      saveSession(null);
    }

    showScreen("home");
  }

  init();
})();
