// The project tour's shared script: glossary pop-overs, clickable figures,
// and the adapter chapter's animations and calculator. No libraries, no build step.
(function () {
  "use strict";

  const SVG = "http://www.w3.org/2000/svg";
  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // The code's numbers and the glossary's definitions at the pinned commit, which
  // tools/tour_numbers.py writes into the page.
  const NUMBERS = readNumbers();
  function readNumbers() {
    const node = document.getElementById("tour-numbers");
    return node ? JSON.parse(node.textContent) : { constants: {}, formulas: {}, adrs: {}, terms: {} };
  }
  function constant(name) {
    const found = NUMBERS.constants[name];
    if (!found) throw new Error("The page's tour-numbers has no " + name + ": add it to tools/tour_numbers.py");
    return found;
  }
  function value(name) { return constant(name).value; }
  function text(name) { return constant(name).text; }

  function el(tag, attrs, parent, text) {
    const node = document.createElementNS(SVG, tag);
    for (const key in attrs) node.setAttribute(key, attrs[key]);
    if (text !== undefined) node.textContent = text;
    if (parent) parent.appendChild(node);
    return node;
  }
  function fmt(x, digits) { return x.toFixed(digits === undefined ? 2 : digits); }
  function onActivate(node, handler) {
    node.addEventListener("click", handler);
    node.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " ") { event.preventDefault(); handler(event); }
    });
  }

  // --- Pop-overs: glossary terms, and numbers from the code ------------------------------
  const POPS = ".term, .from-code";
  function newTabLink(href, label) {
    const a = document.createElement("a");
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener";
    a.textContent = label;
    return a;
  }
  function popTitle(label, isCode) {
    const title = document.createElement("b");
    if (isCode) {
      const code = document.createElement("code");
      code.textContent = label;
      title.appendChild(code);
    } else {
      title.textContent = label;
    }
    return title;
  }
  function popNote(className, parts) {
    const note = document.createElement("span");
    note.className = className;
    note.append.apply(note, parts);
    return note;
  }
  // A docstring's text, with each ADR it cites as a link.
  function cited(description) {
    return description.split(/(ADR-\d{4})/).map(function (part) {
      return NUMBERS.adrs[part] ? newTabLink(NUMBERS.adrs[part], part) : document.createTextNode(part);
    });
  }
  function popContent(node) {
    const term = node.getAttribute("data-term");
    if (term !== null) {
      const definition = NUMBERS.terms[term];
      if (!definition) return null;
      return [popTitle(term, false), document.createTextNode(definition), popNote("from", ["From the project's glossary"])];
    }
    const name = node.getAttribute("data-const");
    const found = name !== null ? NUMBERS.constants[name] : null;
    if (found) {
      return [popTitle(found.code, true)].concat(cited(found.description), [
        popNote("from", ["From the code: ", newTabLink(found.url, found.label)]),
      ]);
    }
    // A pop-up written on the page itself, for a word that isn't a glossary term.
    const title = node.getAttribute("data-pop-title");
    if (title !== null) {
      // The "dots" joke: its definition is "See dots", with a dotted word that opens it again.
      const body = node.hasAttribute("data-pop-see-itself")
        ? popNote("see", ["See ", node.cloneNode(true), "."])
        : document.createTextNode(node.getAttribute("data-pop-text") || "");
      return [popTitle(title, false), body, popNote("from", [node.getAttribute("data-pop-from") || ""])];
    }
    const key = node.getAttribute("data-formula");
    const formula = key !== null ? NUMBERS.formulas[key] : null;
    if (formula) {
      return [
        popTitle(formula.formula, true),
      ].concat(cited(formula.description), [
        popNote("worked", [formula.worked + " = " + formula.text]),
        popNote("from", ["Worked out from the code's numbers"]),
      ]);
    }
    return null;
  }
  function setupTerms() {
    const pop = document.getElementById("term-pop");
    if (!pop) return;
    let pinned = null;
    function show(node) {
      const content = popContent(node);
      if (!content) return;
      const rect = node.getBoundingClientRect(); // read first: the node may be inside the pop-up
      pop.textContent = "";
      pop.append.apply(pop, content);
      pop.hidden = false;
      const width = pop.offsetWidth;
      const left = Math.max(16, Math.min(rect.left + window.scrollX, window.scrollX + document.documentElement.clientWidth - width - 16));
      pop.style.left = left + "px";
      pop.style.top = rect.bottom + window.scrollY + 8 + "px";
    }
    function hide() { pop.hidden = true; pinned = null; }
    document.addEventListener("mouseover", function (event) {
      const node = event.target.closest && event.target.closest(POPS);
      if (node && !pinned) show(node);
    });
    document.addEventListener("mouseout", function (event) {
      const node = event.target.closest && event.target.closest(POPS);
      if (node && !pinned) hide();
    });
    document.addEventListener("focusin", function (event) {
      // A word inside the pop-up waits for its click: moving the pop-up on focus would lose the click.
      if (event.target.matches && event.target.matches(POPS) && !pop.contains(event.target)) show(event.target);
    });
    document.addEventListener("focusout", function (event) {
      if (event.target.matches && event.target.matches(POPS) && !pinned) hide();
    });
    document.addEventListener("click", function (event) {
      const node = event.target.closest && event.target.closest(POPS);
      if (node) {
        event.preventDefault();
        if (pinned === node) { hide(); return; }
        show(node);
        pinned = node;
      } else if (pinned && !pop.contains(event.target)) {
        hide();
      }
    });
    document.addEventListener("keydown", function (event) { if (event.key === "Escape") hide(); });
    window.addEventListener("resize", hide);
  }

  // --- Click-to-select figures: the layers, the modules, the failure branches ---------
  function setupSelect(itemSelector, keyAttr, cardSelector, onPick) {
    const items = document.querySelectorAll(itemSelector);
    items.forEach(function (item) {
      onActivate(item, function () {
        const key = item.getAttribute(keyAttr);
        items.forEach(function (other) {
          const on = other === item;
          other.classList.toggle("sel", on);
          if (other.tagName === "BUTTON") other.setAttribute("aria-pressed", String(on));
        });
        document.querySelectorAll(cardSelector).forEach(function (card) {
          card.hidden = card.getAttribute("data-for") !== key;
        });
        if (onPick) onPick(key);
      });
    });
  }

  // --- Section 3: two threads, one lock --------------------------------------------------
  // The code's numbers come from the page. The window, the lost packets and where each stream starts are
  // chosen for the drawing.
  const WINDOW = 1.2;
  const GAP = [0.45, 0.85];
  function timelineNumbers() {
    const stale = value("STALE_AFTER");
    function stream(key, label, periodName, phase, color) {
      return { key: key, label: label, sub: "every " + text(periodName), period: value(periodName) / 1000, phase: phase, color: color };
    }
    return {
      tick: 1 / value("TICK_RATE"),
      streams: [
        stream("state", "State block", "STATE_PERIOD_MS", 0.004, "var(--s-state)"),
        stream("down", "Down range block", "DOWN_RANGE_PERIOD_MS", 0.013, "var(--s-down)"),
        stream("ranger", "Multi-ranger", "MULTIRANGER_PERIOD_MS", 0.037, "var(--s-ranger)"),
        stream("battery", "Battery", "BATTERY_PERIOD_MS", 0.42, "var(--s-battery)"),
      ],
      values: [
        // `checked` tags what the safety pre-check checks (safety_layer.py 94-100 and, in flight, 139-163).
        { name: "position estimate", stream: "state", limit: stale, checked: "pre-check" },
        { name: "velocity estimate", stream: "state", limit: stale, checked: "" },
        { name: "drone status", stream: "state", limit: stale, checked: "pre-check" },
        { name: "down range", stream: "down", limit: stale, checked: "pre-check" },
        { name: "velocity uncertainty", stream: "down", limit: stale, checked: "pre-check, in flight" },
        { name: "front, back, left, right, up", stream: "ranger", limit: stale, checked: "" },
        { name: "battery voltage", stream: "battery", limit: value("BATTERY_STALE_AFTER"), checked: "pre-check" },
      ],
    };
  }

  function setupTimeline() {
    const svg = document.getElementById("timeline");
    if (!svg) return;
    const numbers = timelineNumbers();
    const TICK = numbers.tick, STREAMS = numbers.streams, VALUES = numbers.values;
    const x0 = 170, x1 = 740, laneTop = 22, laneStep = 44, tickY = 22 + 4 * 44 + 4;
    const scale = (x1 - x0) / WINDOW;
    const X = function (t) { return x0 + t * scale; };
    let gapOn = false;
    let playing = !reduceMotion;
    let now = 0;
    let pinnedTick = reduceMotion ? 12 : null;
    let last = null;

    function arrivals(stream) {
      const list = [];
      for (let k = -60; ; k++) {
        const t = stream.phase + k * stream.period;
        if (t > WINDOW) break;
        if (gapOn && t >= GAP[0] && t < GAP[1]) continue;
        list.push(t);
      }
      return list;
    }

    let packetNodes = [];
    let tickNodes = [];
    let playhead = null;
    function draw() {
      svg.textContent = "";
      packetNodes = [];
      tickNodes = [];
      if (gapOn) {
        el("rect", { x: X(GAP[0]), y: 8, width: X(GAP[1]) - X(GAP[0]), height: tickY + 14, style: "fill:var(--critical);opacity:0.12" }, svg);
        el("text", { x: X(GAP[0]) + 6, y: 18, class: "axis-text", style: "fill:#ff8a8a" }, svg, "no packets");
      }
      for (let t = 0; t <= WINDOW + 1e-9; t += 0.2) {
        el("line", { x1: X(t), y1: 10, x2: X(t), y2: tickY + 18, class: "grid-line" }, svg);
        el("text", { x: X(t), y: tickY + 34, "text-anchor": "middle", class: "axis-text" }, svg, fmt(t, 1) + " s");
      }
      STREAMS.forEach(function (stream, i) {
        const y = laneTop + i * laneStep;
        el("text", { x: 0, y: y + 13, class: "lane-label" }, svg, stream.label);
        el("text", { x: 0, y: y + 28, class: "lane-sub" }, svg, stream.sub);
        el("line", { x1: x0, y1: y + 22, x2: x1, y2: y + 22, class: "grid-line" }, svg);
        arrivals(stream).forEach(function (t) {
          if (t < 0) return;
          const node = el("rect", { x: X(t) - 2, y: y + 6, width: 4, height: 22, rx: 2, style: "fill:" + stream.color }, svg);
          packetNodes.push({ node: node, t: t });
        });
      });
      el("text", { x: 0, y: tickY + 6, class: "lane-label" }, svg, "Tick");
      el("text", { x: 0, y: tickY + 21, class: "lane-sub" }, svg, "snapshot, " + text("TICK_RATE"));
      for (let k = 0; k * TICK <= WINDOW + 1e-9; k++) {
        const t = k * TICK;
        const group = el("g", { class: "click", tabindex: "0", role: "button", "aria-label": "Tick at " + fmt(t) + " s" }, svg);
        const line = el("line", { x1: X(t), y1: 14, x2: X(t), y2: tickY + 16, style: "stroke:var(--ink-3);stroke-width:1;stroke-dasharray:2 3;opacity:0.5" }, group);
        const mark = el("circle", { cx: X(t), cy: tickY + 8, r: 4.5, style: "fill:var(--ink)" }, group);
        el("rect", { x: X(t) - 6, y: 10, width: 12, height: tickY + 10, style: "fill:transparent" }, group);
        tickNodes.push({ line: line, mark: mark, k: k });
        onActivate(group, function () { pinnedTick = k; setPlaying(false); now = t; render(); });
      }
      playhead = el("line", { x1: X(0), y1: 8, x2: X(0), y2: tickY + 18, class: "playhead" }, svg);
    }

    function lastArrival(streamKey, t) {
      const stream = STREAMS.find(function (s) { return s.key === streamKey; });
      let best = null;
      arrivals(stream).forEach(function (a) { if (a <= t + 1e-9) best = a; });
      return best;
    }

    const title = document.getElementById("ages-title");
    const body = document.querySelector("#ages tbody");
    const verdict = document.getElementById("ages-verdict");
    function showAges(k) {
      const t = k * TICK;
      title.textContent = "Ages at tick " + k + ", t = " + fmt(t) + " s";
      body.textContent = "";
      const stale = [];
      VALUES.forEach(function (value) {
        const arrived = lastArrival(value.stream, t);
        const age = arrived === null ? Infinity : t - arrived;
        const isStale = age > value.limit;
        if (isStale && value.checked) stale.push(value.name + " (" + fmt(age) + " s)");
        const row = document.createElement("tr");
        const stream = STREAMS.find(function (s) { return s.key === value.stream; });
        [value.name, stream.label, fmt(age) + " s", fmt(value.limit) + " s"].forEach(function (text, i) {
          const cell = document.createElement("td");
          cell.textContent = text;
          if (i >= 2) cell.className = "num";
          if (i === 0 && value.checked) {
            const tag = document.createElement("span");
            tag.className = "checked";
            tag.textContent = value.checked;
            cell.append(" ", tag);
          }
          row.appendChild(cell);
        });
        const chipCell = document.createElement("td");
        const chip = document.createElement("span");
        chip.className = "state-chip " + (isStale ? "stale" : "fresh");
        chip.textContent = isStale ? "stale" : "fresh";
        chipCell.appendChild(chip);
        row.appendChild(chipCell);
        body.appendChild(row);
      });
      verdict.textContent = stale.length
        ? "The safety pre-check fails on this snapshot: " + stale.join(", ") + " too old. The drone lands."
        : "The safety pre-check passes on these ages: every value it checks is fresh.";
      tickNodes.forEach(function (n) {
        const on = n.k === k;
        n.mark.setAttribute("r", on ? 7 : 4.5);
        n.mark.style.fill = on ? "var(--accent)" : "var(--ink)";
        n.line.style.opacity = on ? "1" : "0.5";
        n.line.style.stroke = on ? "var(--accent)" : "var(--ink-3)";
      });
    }

    let shownTick = -1;
    function render() {
      playhead.setAttribute("x1", X(now));
      playhead.setAttribute("x2", X(now));
      packetNodes.forEach(function (p) { p.node.style.opacity = p.t <= now ? "1" : "0.22"; });
      const k = pinnedTick !== null ? pinnedTick : Math.floor(now / TICK + 1e-9);
      if (k !== shownTick) { showAges(k); shownTick = k; }
    }
    function frame(stamp) {
      if (!playing) { last = null; return; }
      if (last !== null) now += ((stamp - last) / 1000) * 0.2;
      last = stamp;
      if (now > WINDOW) now = 0;
      render();
      requestAnimationFrame(frame);
    }
    const playButton = document.getElementById("tl-play");
    function setPlaying(on) {
      playing = on;
      playButton.textContent = on ? "Pause" : "Play";
      if (on) { pinnedTick = null; requestAnimationFrame(frame); }
    }
    playButton.addEventListener("click", function () { setPlaying(!playing); });
    const gapButton = document.getElementById("tl-gap");
    gapButton.addEventListener("click", function () {
      gapOn = !gapOn;
      gapButton.setAttribute("aria-pressed", String(gapOn));
      draw();
      shownTick = -1;
      pinnedTick = gapOn ? 16 : 12;
      now = pinnedTick * TICK;
      setPlaying(false);
      render();
    });
    draw();
    if (pinnedTick !== null) now = pinnedTick * TICK;
    render();
    setPlaying(playing);
  }

  // --- Section 5: crossing the bad-flow zone ---------------------------------------------
  // The code's numbers come from the page. The take-off target (as in the transcript), the hover's length
  // and when the down range is read are the model's. The drone follows each command at once; readings are exact.
  function flightNumbers() {
    return {
      tick: 1 / value("TICK_RATE"),
      climbSpeed: value("INITIAL_CLIMB_SPEED"),
      finalHeight: value("FINAL_DESCENT_HEIGHT"),
      vertical: value("VERTICAL_SPEED"),
      minMove: value("MIN_MOVE_DURATION"),
      aimBelow: value("LANDING_APPROACH_AIM_BELOW"),
      backup: value("LANDING_APPROACH_BACKUP"),
      finalSpeed: value("FINAL_DESCENT_SPEED"),
      touchdownRange: value("TOUCHDOWN_DOWN_RANGE"),
      hold: value("TOUCHDOWN_HOLD"),
      recent: value("RECENT_WINDOW"),
      margin: value("FINAL_DESCENT_MARGIN"),
      readPeriod: value("DOWN_RANGE_PERIOD_MS") / 1000,
      target: 0.5, hover: 2.0, readPhase: 0.005,
    };
  }
  function smooth(s) { return s <= 0 ? 0 : s >= 1 ? 1 : s * s * s * (10 - 15 * s + 6 * s * s); }

  function flightModel(F) {
    const TICK = F.tick;
    const m = {};
    const readingBefore = function (t, h) {
      const k = Math.floor((t - F.readPhase) / F.readPeriod + 1e-9);
      const at = F.readPhase + k * F.readPeriod;
      return { at: at, value: h(at) };
    };
    // Initial climb: level, one setpoint each tick, until a reading at or above the final descent height.
    const climb = function (t) { return F.climbSpeed * Math.max(t, 0); };
    let t = 0;
    while (true) {
      t += TICK;
      if (readingBefore(t, climb).value >= F.finalHeight) break;
    }
    m.tH = t;
    m.z0 = climb(m.tH);
    m.d1 = Math.max((F.target - m.z0) / F.vertical, F.minMove);
    m.tHoverStart = m.tH + m.d1;
    m.tL = Math.ceil((m.tHoverStart + F.hover) / TICK - 1e-9) * TICK;
    m.aim = Math.min(F.target, F.finalHeight - F.aimBelow);
    m.d2 = Math.max((F.target - m.aim) / F.vertical, F.minMove);
    m.backupAt = m.tL + m.d2 + F.backup;
    const before = function (x) {
      if (x <= m.tH) return climb(x);
      if (x <= m.tHoverStart) return m.z0 + (F.target - m.z0) * smooth((x - m.tH) / m.d1);
      if (x <= m.tL) return F.target;
      return F.target - (F.target - m.aim) * smooth((x - m.tL) / m.d2);
    };
    // Landing approach: ends at the first tick whose reading is at or below the final descent height.
    const seen = [];
    t = m.tL;
    while (true) {
      t += TICK;
      const r = readingBefore(t, before);
      if (!seen.length || seen[seen.length - 1].at !== r.at) seen.push(r);
      if (r.value <= F.finalHeight) { m.downAtF = r.value; break; }
    }
    m.tF = t;
    m.hF = before(m.tF);
    const recent = seen.filter(function (r) { return m.tF - r.at <= F.recent; }).map(function (r) { return r.value; });
    m.highest = Math.max.apply(null, recent.concat([m.downAtF]));
    m.deadline = m.tF + m.highest / F.finalSpeed + F.margin;
    m.floorAt = m.tF + m.hF / F.finalSpeed;
    m.h = function (x) {
      if (x <= m.tF) return before(x);
      return Math.max(0, m.hF - F.finalSpeed * (x - m.tF));
    };
    // Final descent: the touchdown hold starts at the first low reading a tick sees.
    m.lowSince = null;
    t = m.tF;
    while (true) {
      t += TICK;
      const r = readingBefore(t, m.h);
      if (r.value > F.touchdownRange) m.lowSince = null;
      else if (m.lowSince === null) m.lowSince = r.at;
      if (m.lowSince !== null && t - m.lowSince >= F.hold - 1e-9) break;
    }
    m.tS = t;
    m.end = m.tS + 0.4;
    return m;
  }

  function setupFlight() {
    const svg = document.getElementById("flight");
    if (!svg) return;
    const F = flightNumbers();
    const TICK = F.tick;
    const m = flightModel(F);
    const x0 = 56, x1 = 744, yFloor = 286, yTop = 36, hMax = 0.6, tMax = 8.6;
    const X = function (t) { return x0 + (t / tMax) * (x1 - x0); };
    const Y = function (h) { return yFloor - (h / hMax) * (yFloor - yTop); };

    // Static layers: grid, zone, reference heights, time marks.
    for (let h = 0; h <= hMax + 1e-9; h += 0.1) {
      el("line", { x1: x0, y1: Y(h), x2: x1, y2: Y(h), class: "grid-line" }, svg);
      el("text", { x: x0 - 8, y: Y(h) + 4, "text-anchor": "end", class: "axis-text" }, svg, fmt(h, 1) + " m");
    }
    for (let s = 0; s <= 8; s += 1) {
      el("text", { x: X(s), y: yFloor + 18, "text-anchor": "middle", class: "axis-text" }, svg, s + " s");
    }
    for (let k = 0; k * TICK <= tMax; k++) {
      el("line", { x1: X(k * TICK), y1: yFloor, x2: X(k * TICK), y2: yFloor + (k % 10 === 0 ? 6 : 3), style: "stroke:var(--ink-3);stroke-width:0.6" }, svg);
    }
    el("rect", { x: x0, y: Y(0.1), width: x1 - x0, height: Y(0) - Y(0.1), style: "fill:var(--caution);opacity:0.13" }, svg);
    el("text", { x: X(0.7), y: Y(0.1) + 14, class: "axis-text", style: "fill:var(--caution)" }, svg, "bad-flow zone: at least 0.1 m");
    el("line", { x1: x0, y1: Y(F.finalHeight), x2: x1, y2: Y(F.finalHeight), style: "stroke:var(--ink-2);stroke-dasharray:6 4" }, svg);
    el("text", { x: x1 - 6, y: Y(F.finalHeight) - 6, "text-anchor": "end", class: "axis-text" }, svg, "final descent height " + text("FINAL_DESCENT_HEIGHT"));
    el("line", { x1: x0, y1: Y(F.touchdownRange), x2: x1, y2: Y(F.touchdownRange), style: "stroke:var(--ink-3);stroke-dasharray:1 3" }, svg);
    el("text", { x: X(6.2), y: Y(F.touchdownRange) - 4, class: "axis-text" }, svg, "touchdown: down range ≤ " + text("TOUCHDOWN_DOWN_RANGE"));
    el("line", { x1: x0, y1: yFloor, x2: x1, y2: yFloor, style: "stroke:var(--ink-2)" }, svg);

    // A time limit's line, its label in lines to the left of it.
    function vmark(t, lines, color, row) {
      el("line", { x1: X(t), y1: yTop - 6, x2: X(t), y2: yFloor, style: "stroke:" + color + ";stroke-dasharray:4 4;opacity:0.85" }, svg);
      lines.forEach(function (line, i) {
        el("text", { x: X(t) - 4, y: yTop + 4 + (row + i) * 13, "text-anchor": "end", class: "axis-text", style: "fill:" + color }, svg, line);
      });
    }
    vmark(m.backupAt, ["landing approach backup", "not needed"], "var(--caution)", 0);
    vmark(m.deadline, ["touchdown deadline " + fmt(m.deadline, 1) + " s", "not reached"], "var(--caution)", 3);

    // The flight path, colored by who commands the motion.
    function path(from, to, color) {
      const points = [];
      for (let t = from; t <= to + 1e-9; t += 0.01) points.push(fmt(X(t), 1) + "," + fmt(Y(m.h(t)), 1));
      points.push(fmt(X(to), 1) + "," + fmt(Y(m.h(to)), 1));
      el("polyline", { points: points.join(" "), style: "fill:none;stroke:" + color + ";stroke-width:2.5;stroke-linejoin:round" }, svg);
    }
    path(0, m.tH, "var(--stream)");
    path(m.tH, m.tF, "var(--planner)");
    path(m.tF, m.tS, "var(--stream)");
    el("line", { x1: X(m.tS), y1: yFloor, x2: X(m.end), y2: yFloor, style: "stroke:var(--ink-3);stroke-width:2.5" }, svg);
    [[m.tH, "hand-over"], [m.tL, "landing approach"], [m.tF, "final descent"]].forEach(function (pair) {
      el("circle", { cx: X(pair[0]), cy: Y(m.h(pair[0])), r: 4.5, style: "fill:var(--bg);stroke:var(--ink);stroke-width:2" }, svg);
    });
    el("text", { x: X(m.tH) + 8, y: Y(F.finalHeight) + 15, class: "axis-text" }, svg, "hand-over");
    el("text", { x: X(m.tL) + 8, y: Y(m.h(m.tL)) - 9, class: "axis-text" }, svg, "landing approach");
    el("text", { x: X(m.tF) + 10, y: Y(F.finalHeight) - 8, class: "axis-text" }, svg, "final descent");
    el("rect", { x: X(m.lowSince), y: yFloor - 18, width: X(m.tS) - X(m.lowSince), height: 12, rx: 3, style: "fill:var(--good);opacity:0.35" }, svg);
    el("text", { x: X(m.tS) + 8, y: yFloor - 8, class: "axis-text", style: "fill:var(--good)" }, svg, "hold " + text("TOUCHDOWN_HOLD") + ", then the motor stop");

    // Moving parts: the playhead and the drone.
    const playhead = el("line", { x1: X(0), y1: yTop - 6, x2: X(0), y2: yFloor, class: "playhead", style: "opacity:0.5" }, svg);
    const drone = el("g", {}, svg);
    el("line", { x1: -11, y1: -5, x2: 11, y2: -5, style: "stroke:var(--ink);stroke-width:2" }, drone);
    el("rect", { x: -6, y: -5, width: 12, height: 7, rx: 2, style: "fill:var(--ink)" }, drone);
    const rotors = el("g", {}, drone);
    el("line", { x1: -16, y1: -8, x2: -6, y2: -8, style: "stroke:var(--accent);stroke-width:2" }, rotors);
    el("line", { x1: 6, y1: -8, x2: 16, y2: -8, style: "stroke:var(--accent);stroke-width:2" }, rotors);
    // Labels paint last, so their dark outline masks the lines and the playhead behind them.
    svg.querySelectorAll("text").forEach(function (t) { svg.appendChild(t); });

    const range = document.getElementById("fl-time");
    const out = document.getElementById("fl-out");
    const readout = document.getElementById("fl-readout");
    const speedSelect = document.getElementById("fl-speed");
    const playButton = document.getElementById("fl-play");
    range.max = String(Math.ceil(m.end * 100) * 10);
    const nodes = {};
    document.querySelectorAll("#sm .node").forEach(function (n) { nodes[n.getAttribute("data-node")] = n; });
    const sends = document.querySelectorAll("#sends > div");

    function phaseAt(t) {
      if (t < m.tH) return "climb";
      if (t < m.tHoverStart) return "handover";
      if (t < m.tL) return "hover";
      if (t < m.tF) return "approach";
      if (t < m.tS) return "final";
      return "stop";
    }
    const NODE_OF = { climb: "climb", handover: "flying", hover: "flying", approach: "approach", final: "final", stop: "stop" };
    function describe(t, phase, h) {
      const at = "t = " + fmt(t) + " s · height " + fmt(h) + " m";
      switch (phase) {
        case "climb":
          return at + "<br><b>Initial climb.</b> One level setpoint up at " + text("INITIAL_CLIMB_SPEED") + " each tick, roll and pitch held at 0.";
        case "handover":
          return at + "<br><b>Hand-over at " + fmt(m.tH) + " s</b>, at " + fmt(m.z0) + " m with flow: the last setpoint, go_to(0.5 m, " + fmt(m.d1) + " s), then the release. The drone's own planner climbs now.";
        case "hover":
          return at + "<br><b>Hovering.</b> The high-level commander holds the position until the behavior asks to land.";
        case "approach":
          return at + "<br><b>Landing approach.</b> go_to aimed at " + fmt(m.aim) + " m over " + fmt(m.d2) + " s. The down range reaching " + text("FINAL_DESCENT_HEIGHT") + " ends it.";
        case "final": {
          const hold = m.lowSince !== null && t >= m.lowSince ? " Touchdown hold: " + fmt(Math.min(t - m.lowSince, F.hold)) + " s of " + text("TOUCHDOWN_HOLD") + "." : "";
          return at + "<br><b>Final descent.</b> One level setpoint down at " + text("FINAL_DESCENT_SPEED") + " each tick. Deadline set at " + fmt(m.deadline) + " s." + hold;
        }
        default:
          return at + "<br><b>Touchdown confirmed at " + fmt(m.tS) + " s.</b> Motor stop: the stop setpoint, the high-level stop, then the release.";
      }
    }

    let t = 0;
    let playing = false;
    let last = null;
    function render() {
      const h = m.h(t);
      playhead.setAttribute("x1", X(t));
      playhead.setAttribute("x2", X(t));
      drone.setAttribute("transform", "translate(" + fmt(X(t), 1) + "," + fmt(Y(h) - 2, 1) + ")");
      rotors.style.opacity = t >= m.tS ? "0.25" : "1";
      const phase = phaseAt(t);
      for (const key in nodes) nodes[key].classList.toggle("on", key === NODE_OF[phase]);
      sends.forEach(function (line) { line.classList.toggle("on", line.getAttribute("data-phase") === phase); });
      range.value = String(Math.round(t * 1000));
      out.textContent = fmt(t) + " s";
      readout.innerHTML = describe(t, phase, h);
    }
    function frame(stamp) {
      if (!playing) { last = null; return; }
      if (last !== null) t += ((stamp - last) / 1000) * parseFloat(speedSelect.value);
      last = stamp;
      if (t >= m.end) { t = m.end; setPlaying(false); }
      render();
      if (playing) requestAnimationFrame(frame);
    }
    function setPlaying(on) {
      playing = on;
      playButton.textContent = on ? "Pause" : t >= m.end ? "Replay" : "Play";
      if (on) {
        last = null; // time spent stopped doesn't count
        requestAnimationFrame(frame);
      }
    }
    playButton.addEventListener("click", function () {
      if (!playing && t >= m.end) t = 0;
      setPlaying(!playing);
    });
    range.addEventListener("input", function () { setPlaying(false); t = parseInt(range.value, 10) / 1000; render(); });
    render();
  }

  // --- Section 4: the firmware's setpoint watchdog ------------------------------------------
  // The 500 ms and 2000 ms are the firmware's, from the facts register. When the ticks stop and the
  // chart's length are the model's.
  const WATCHDOG_WARNING = 0.5;
  const WATCHDOG_TIMEOUT = 2.0;
  const TICKS_STOP = 1.0;
  const WATCHDOG_END = 3.2;
  function setupWatchdog() {
    const svg = document.getElementById("watchdog");
    if (!svg) return;
    const TICK = 1 / value("TICK_RATE");
    const x0 = 64, x1 = 744, yTop = 18, yBottom = 206, ageMax = 2.4;
    const X = function (t) { return x0 + (t / WATCHDOG_END) * (x1 - x0); };
    const Y = function (age) { return yBottom - (Math.min(age, ageMax) / ageMax) * (yBottom - yTop); };
    let mode = "stream";
    let now = 0;
    let playing = false;
    let last = null;

    function age(t) {
      if (mode === "high") return 0;
      const lastSend = Math.floor(Math.min(t, TICKS_STOP - 1e-9) / TICK + 1e-9) * TICK;
      return t - lastSend;
    }
    for (let a = 0; a <= 2 + 1e-9; a += 0.5) {
      el("line", { x1: x0, y1: Y(a), x2: x1, y2: Y(a), class: "grid-line" }, svg);
      el("text", { x: x0 - 8, y: Y(a) + 4, "text-anchor": "end", class: "axis-text" }, svg, fmt(a, 1) + " s");
    }
    for (let t = 0; t <= WATCHDOG_END + 1e-9; t += 0.5) {
      el("text", { x: X(t), y: yBottom + 18, "text-anchor": "middle", class: "axis-text" }, svg, fmt(t, 1) + " s");
    }
    el("text", { x: 4, y: yTop - 4, class: "axis-text" }, svg, "setpoint age");
    el("line", { x1: x0, y1: Y(WATCHDOG_WARNING), x2: x1, y2: Y(WATCHDOG_WARNING), style: "stroke:var(--caution);stroke-dasharray:6 4" }, svg);
    el("text", { x: x1 - 4, y: Y(WATCHDOG_WARNING) - 6, "text-anchor": "end", class: "axis-text", style: "fill:var(--caution)" }, svg, "500 ms: warning, levels out");
    el("line", { x1: x0, y1: Y(WATCHDOG_TIMEOUT), x2: x1, y2: Y(WATCHDOG_TIMEOUT), style: "stroke:var(--critical);stroke-dasharray:6 4" }, svg);
    el("text", { x: x1 - 4, y: Y(WATCHDOG_TIMEOUT) - 6, "text-anchor": "end", class: "axis-text", style: "fill:#ff8a8a" }, svg, "2000 ms: motors off");
    el("line", { x1: X(TICKS_STOP), y1: yTop, x2: X(TICKS_STOP), y2: yBottom, style: "stroke:var(--ink-3);stroke-dasharray:2 3" }, svg);
    el("text", { x: X(TICKS_STOP) + 6, y: yTop + 10, class: "axis-text" }, svg, "the ticks stop");
    el("line", { x1: x0, y1: yBottom, x2: x1, y2: yBottom, style: "stroke:var(--ink-2)" }, svg);
    const line = el("polyline", { style: "fill:none;stroke:var(--stream);stroke-width:2.5;stroke-linejoin:round" }, svg);
    const head = el("circle", { r: 4.5, style: "fill:var(--ink)" }, svg);
    // Labels paint last, so their dark outline masks the lines behind them.
    svg.querySelectorAll("text").forEach(function (t) { svg.appendChild(t); });

    const readout = document.getElementById("wd-readout");
    const playButton = document.getElementById("wd-play");
    function describe(t, a) {
      const at = "t = " + fmt(t) + " s · setpoint age " + fmt(a) + " s<br>";
      if (mode === "high") return at + "<b>A high-level move renews its own setpoint on the drone,</b> so the age stays at zero and the move goes on, ticks or not. Then the drone holds the move's target.";
      if (t < TICKS_STOP) return at + "<b>A setpoint every tick:</b> the age never passes one tick, " + fmt(TICK) + " s.";
      if (a < WATCHDOG_WARNING) return at + "<b>No new setpoints.</b> The drone still follows the last one.";
      if (a < WATCHDOG_TIMEOUT) return at + "<b>Past 500 ms:</b> the drone warns and levels out.";
      return at + "<b>Past 2000 ms: the motors go off.</b> The drone drops, and it refuses to arm again until it's power cycled.";
    }
    function render() {
      const points = [];
      for (let t = 0; t <= now + 1e-9; t += 0.005) points.push(fmt(X(t), 1) + "," + fmt(Y(age(t)), 1));
      points.push(fmt(X(now), 1) + "," + fmt(Y(age(now)), 1));
      line.setAttribute("points", points.join(" "));
      line.style.stroke = mode === "high" ? "var(--planner)" : "var(--stream)";
      head.setAttribute("cx", X(now));
      head.setAttribute("cy", Y(age(now)));
      readout.innerHTML = describe(now, age(now));
    }
    function frame(stamp) {
      if (!playing) { last = null; return; }
      if (last !== null) now += (stamp - last) / 1000;
      last = stamp;
      if (now >= WATCHDOG_END) { now = WATCHDOG_END; setPlaying(false); }
      render();
      if (playing) requestAnimationFrame(frame);
    }
    function setPlaying(on) {
      playing = on;
      playButton.textContent = on ? "Pause" : now >= WATCHDOG_END ? "Replay" : "Play";
      if (on) {
        last = null; // time spent stopped doesn't count
        requestAnimationFrame(frame);
      }
    }
    playButton.addEventListener("click", function () {
      if (!playing && now >= WATCHDOG_END) now = 0;
      setPlaying(!playing);
    });
    const tabs = document.querySelectorAll("[data-wd]");
    tabs.forEach(function (tab) {
      tab.addEventListener("click", function () {
        mode = tab.getAttribute("data-wd");
        tabs.forEach(function (other) { other.setAttribute("aria-pressed", String(other === tab)); });
        document.querySelectorAll("[data-wd-for]").forEach(function (panel) {
          panel.hidden = panel.getAttribute("data-wd-for") !== mode;
        });
        now = reduceMotion ? WATCHDOG_END : 0;
        render();
        setPlaying(!reduceMotion);
      });
    });
    now = reduceMotion ? WATCHDOG_END : 0;
    render();
    setPlaying(false);
  }

  // --- Section 6: may be flying, the adapter's four rules --------------------------------------
  // The same rules as TakeOffAndLanding.may_be_flying, in the same order. The examples' inputs are the model's.
  const MBF_EXAMPLES = {
    hovering: { sent: "take-off", status: "flying", age: 0.02, since: 2.5 },
    "took-off": { sent: "take-off", status: "floor", age: 0.02, since: 0.3 },
    landed: { sent: "none", status: "flying", age: 0.02, since: 2.5 },
    stale: { sent: "take-off", status: "floor", age: 0.4, since: 2.5 },
    "taken-over": { sent: "take-over", status: "floor", age: 0.02, since: 0 },
  };
  function mayBeFlying(input) {
    if (input.sent === "none") return { flying: false, rule: 1 };
    if (input.status === "none" || input.age > value("STALE_AFTER") || input.status === "flying") return { flying: true, rule: 2 };
    // Taking over sets the take-off's time to minus infinity, so the grace is always over.
    const since = input.sent === "take-over" ? Infinity : input.since;
    return since < value("TAKE_OFF_STATUS_GRACE") ? { flying: true, rule: 3 } : { flying: false, rule: 4 };
  }
  function setupMayBeFlying() {
    const root = document.getElementById("mbf");
    if (!root) return;
    const age = document.getElementById("mbf-age");
    const since = document.getElementById("mbf-since");
    const ageOut = document.getElementById("mbf-age-out");
    const sinceOut = document.getElementById("mbf-since-out");
    const answer = document.getElementById("mbf-answer");
    const effects = document.getElementById("mbf-effects");
    const presets = root.querySelectorAll("[data-preset]");
    function checked(name) { return root.querySelector('input[name="' + name + '"]:checked').value; }
    function read() {
      return { sent: checked("mbf-sent"), status: checked("mbf-status"), age: parseFloat(age.value), since: parseFloat(since.value) };
    }
    function render() {
      const input = read();
      const result = mayBeFlying(input);
      age.disabled = input.status === "none";
      since.disabled = input.sent !== "take-off";
      ageOut.textContent = input.status === "none" ? "—" : fmt(input.age) + " s";
      sinceOut.textContent = input.sent === "take-off" ? fmt(input.since) + " s" : input.sent === "take-over" ? "taken over" : "—";
      answer.textContent = "May be flying: " + (result.flying ? "yes" : "no") + ", by rule " + result.rule;
      document.querySelectorAll("#mbf-rules li").forEach(function (li) {
        li.classList.toggle("on", li.getAttribute("data-rule") === String(result.rule));
      });
      const rows = result.flying
        ? [["land()", "a landing: the approach, then the final descent"], ["take_off()", "a high-level climb, no initial climb"], ["hover()", "a hover"], ["reset_estimate()", "ignored, with a warning"], ["Safety pre-check", "checks the velocity uncertainty, outside the initial climb"]]
        : [["land()", "only the motor stop"], ["take_off()", "the initial climb"], ["hover()", "ignored"], ["reset_estimate()", "sent"], ["Safety pre-check", "doesn't check the velocity uncertainty"]];
      effects.textContent = "";
      rows.forEach(function (row) {
        const dt = document.createElement("dt");
        if (row[0].indexOf("(") >= 0) {
          const code = document.createElement("code");
          code.textContent = row[0];
          dt.appendChild(code);
        } else {
          dt.textContent = row[0];
        }
        const dd = document.createElement("dd");
        dd.textContent = row[1];
        effects.append(dt, dd);
      });
    }
    function apply(example) {
      root.querySelector('input[name="mbf-sent"][value="' + example.sent + '"]').checked = true;
      root.querySelector('input[name="mbf-status"][value="' + example.status + '"]').checked = true;
      age.value = String(example.age);
      since.value = String(example.since);
    }
    function press(key) {
      presets.forEach(function (other) { other.setAttribute("aria-pressed", String(other.getAttribute("data-preset") === key)); });
    }
    presets.forEach(function (button) {
      button.addEventListener("click", function () {
        const key = button.getAttribute("data-preset");
        apply(MBF_EXAMPLES[key]);
        press(key);
        render();
      });
    });
    root.addEventListener("input", function (event) {
      if (event.target.matches("input")) { press(null); render(); }
    });
    apply(MBF_EXAMPLES["took-off"]);
    press("took-off");
    render();
  }

  // --- Section 7: each step's time limit as a bar, scaled to the longest -------------------
  function setupStepBars() {
    const bars = document.querySelectorAll("[data-bar]");
    let longest = 0;
    bars.forEach(function (bar) { longest = Math.max(longest, value(bar.getAttribute("data-bar"))); });
    bars.forEach(function (bar) { bar.style.width = (100 * value(bar.getAttribute("data-bar"))) / longest + "%"; });
  }

  // --- The overview: a stepper's Next button presses the next step ------------------------
  function setupNext(itemSelector, keyAttr, nextAttr) {
    document.querySelectorAll("[" + nextAttr + "]").forEach(function (button) {
      button.addEventListener("click", function () {
        const item = document.querySelector(itemSelector + "[" + keyAttr + '="' + button.getAttribute(nextAttr) + '"]');
        if (!item) return;
        item.click();
        item.focus({ preventScroll: true }); // the Next button was in the card that just closed
      });
    });
  }

  // --- The overview's snapshot: a click shows a field's card, and opens or closes its parts --
  function setupTree() {
    const tree = document.getElementById("snap");
    if (!tree) return;
    const nodes = tree.querySelectorAll(".node");
    nodes.forEach(function (node) {
      // A button's click also comes from Enter and Space, so no key handler is needed.
      node.addEventListener("click", function () {
        nodes.forEach(function (other) { other.setAttribute("aria-pressed", String(other === node)); });
        const key = node.getAttribute("data-node");
        document.querySelectorAll(".snap-card").forEach(function (card) {
          card.hidden = card.getAttribute("data-for") !== key;
        });
        const parts = node.hasAttribute("aria-controls") ? document.getElementById(node.getAttribute("aria-controls")) : null;
        if (!parts) return;
        const open = node.getAttribute("aria-expanded") !== "true";
        node.setAttribute("aria-expanded", String(open));
        parts.hidden = !open;
      });
    });
  }

  // --- Section 8: the link lost before each cflib call of connect() ---------------------
  // The cases are written into the page's link-loss data by tools/tour_link_loss.py, from the pinned commit.
  const LL_W = 760, LL_X0 = 8, LL_GAP = 2, LL_GROUP_GAP = 14, LL_Y = 32, LL_H = 40;
  const LL_OUTCOMES = {
    radio_link_only: {
      short: "The drone may be flying: only the radio link closes",
      close: 'The <span class="term" tabindex="0" data-term="Drone status">drone status</span> hasn\'t arrived yet, so the drone may be flying. Only the radio link closes: cflib\'s own <code>close_link()</code> sends a zero-thrust setpoint first, which would drop a flying drone.',
    },
    cflib_close: {
      short: "The drone status said on the floor: cflib's close",
      close: 'The <span class="term" tabindex="0" data-term="Drone status">drone status</span> said the drone is on the floor, so cflib\'s own <code>close_link()</code> is safe, zero-thrust setpoint and all.',
    },
    first_snapshot: {
      short: "connect() has returned: the first snapshot raises",
      close: "Nothing in <code>connect()</code> fails, so it returns with the link still open. The drone is on the floor, and nothing has been sent that moves it.",
    },
  };
  function escapeHtml(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }
  function linkLossCard(c, position, total, pin) {
    const raise = c.outcome === "first_snapshot"
      ? 'The first tick\'s <span class="term" tabindex="0" data-term="Snapshot">snapshot</span> raises the <span class="term" tabindex="0" data-term="Lost link">lost link</span>\'s error, as it would in flight, and the run ends.'
      : '<code>connect()</code> raises the <span class="term" tabindex="0" data-term="Lost link">lost link</span>\'s error once the link is closed, and the run ends.';
    const test = pin + "tests/drone/crazyflie/test_adapter_connect.py#L1566-L1603";
    return '<span class="label">Link lost before call ' + position + " of " + total + "</span>" +
      '<code class="call">' + escapeHtml(c.call) + "</code>" +
      '<ol class="chain">' +
      "<li>It drops while <code>connect()</code> runs line " + c.connect_line + ':<code class="call">' + escapeHtml(c.connect_step) + "</code></li>" +
      "<li>" + LL_OUTCOMES[c.outcome].close + "</li>" +
      "<li>" + raise + '<span class="log">' + escapeHtml(c.error) + "</span></li>" +
      "</ol>" +
      '<div class="links"><a class="src" target="_blank" rel="noopener" href="' + pin + "src/crazyflie_behavior/drone/crazyflie/adapter.py#L" + c.connect_line + '">adapter.py ' + c.connect_line + " · connect()</a>" +
      '<a class="src" target="_blank" rel="noopener" href="' + test + '">test, case ' + c.index + "</a></div>";
  }
  function setupLinkLoss() {
    const svg = document.getElementById("ll-strip");
    const data = document.getElementById("link-loss");
    if (!svg || !data) return;
    const cases = JSON.parse(data.textContent).cases;
    // The repository at the pinned commit, from the figure's own link to the test.
    const testLink = svg.closest("figure").querySelector("figcaption a.src");
    const pin = testLink.href.slice(0, testLink.href.indexOf("/blob/") + "/blob/".length + NUMBERS.commit.length + 1);
    document.querySelectorAll("[data-link-loss-count]").forEach(function (node) { node.textContent = String(cases.length); });

    // Runs of cases with the same outcome, in order: the strip's groups.
    const groups = [];
    cases.forEach(function (c, i) {
      const last = groups[groups.length - 1];
      if (last && last.outcome === c.outcome) last.last = i;
      else groups.push({ outcome: c.outcome, first: i, last: i });
    });
    const tickW = (LL_W - 2 * LL_X0 - (groups.length - 1) * LL_GROUP_GAP + LL_GAP) / cases.length - LL_GAP;
    const xs = [];
    let x = LL_X0;
    groups.forEach(function (g, n) {
      if (n > 0) x += LL_GROUP_GAP;
      g.x0 = x;
      for (let i = g.first; i <= g.last; i++) { xs.push(x); x += tickW + LL_GAP; }
      g.x1 = x - LL_GAP;
      const mid = (g.x0 + g.x1) / 2;
      el("line", { class: "bracket o-" + g.outcome, x1: g.x0, x2: g.x1, y1: LL_Y - 6, y2: LL_Y - 6 }, svg);
      el("circle", { class: "marker o-" + g.outcome, cx: mid, cy: 13, r: 11 }, svg);
      el("text", { class: "marker-n", x: mid, y: 18, "text-anchor": "middle" }, svg, String(n + 1));
    });
    const ticks = cases.map(function (c, i) {
      return el("rect", { class: "tick o-" + c.outcome, x: xs[i], y: LL_Y, width: tickW, height: LL_H, rx: 1.5 }, svg);
    });
    const cutLine = el("line", { class: "cut", y1: LL_Y - 3, y2: LL_Y + LL_H + 8 }, svg);

    const outcomes = document.getElementById("ll-outcomes");
    const groupButtons = groups.map(function (g, n) {
      const button = document.createElement("button");
      button.type = "button";
      const calls = g.first === g.last ? "Call " + (g.first + 1) : "Calls " + (g.first + 1) + "–" + (g.last + 1);
      button.innerHTML = '<i class="o-' + g.outcome + '">' + (n + 1) + "</i>" +
        '<span class="calls">' + calls + "</span>" + escapeHtml(LL_OUTCOMES[g.outcome].short);
      button.addEventListener("click", function () { setCut(g.first); });
      outcomes.appendChild(button);
      return button;
    });

    const card = document.getElementById("ll-card");
    const readout = document.getElementById("ll-readout");
    let cut = 0;
    function render() {
      const c = cases[cut];
      ticks.forEach(function (t, i) { t.classList.toggle("picked", i === cut); });
      const cx = xs[cut] - LL_GAP / 2;
      cutLine.setAttribute("x1", cx);
      cutLine.setAttribute("x2", cx);
      svg.setAttribute("aria-valuenow", String(cut + 1));
      svg.setAttribute("aria-valuemax", String(cases.length));
      svg.setAttribute("aria-valuetext", "Lost before " + c.call);
      groupButtons.forEach(function (button, n) {
        button.setAttribute("aria-pressed", String(cut >= groups[n].first && cut <= groups[n].last));
      });
      readout.textContent = "call " + (cut + 1) + " of " + cases.length;
      card.innerHTML = linkLossCard(c, cut + 1, cases.length, pin);
    }
    function setCut(i) { cut = Math.max(0, Math.min(cases.length - 1, i)); render(); }
    function fromPointer(event) {
      const box = svg.getBoundingClientRect();
      const vx = (event.clientX - box.left) * LL_W / box.width;
      let best = 0, bestDistance = Infinity;
      xs.forEach(function (tx, i) {
        const d = Math.abs(tx + tickW / 2 - vx);
        if (d < bestDistance) { bestDistance = d; best = i; }
      });
      return best;
    }
    let dragging = false;
    svg.addEventListener("pointerdown", function (e) { dragging = true; svg.setPointerCapture(e.pointerId); setCut(fromPointer(e)); });
    svg.addEventListener("pointermove", function (e) { if (dragging) setCut(fromPointer(e)); });
    svg.addEventListener("pointerup", function () { dragging = false; });
    svg.addEventListener("pointercancel", function () { dragging = false; });
    svg.addEventListener("keydown", function (e) {
      const moves = { ArrowLeft: cut - 1, ArrowDown: cut - 1, ArrowRight: cut + 1, ArrowUp: cut + 1, Home: 0, End: cases.length - 1 };
      if (e.key in moves) { setCut(moves[e.key]); e.preventDefault(); }
    });
    document.getElementById("ll-prev").addEventListener("click", function () { setCut(cut - 1); });
    document.getElementById("ll-next").addEventListener("click", function () { setCut(cut + 1); });
    document.getElementById("ll-random").addEventListener("click", function () {
      let i = cut;
      while (i === cut) i = Math.floor(Math.random() * cases.length);
      setCut(i);
    });
    // Opens on the first call where the loss leads to cflib's own close.
    const start = cases.findIndex(function (c) { return c.outcome === "cflib_close"; });
    setCut(start < 0 ? 0 : start);
  }

  // --- Evidence links open in a new tab, so the reader keeps their place in the tour ------
  function setupLinks() {
    document.querySelectorAll('a[href^="https://"]').forEach(function (a) {
      a.target = "_blank";
      a.rel = "noopener";
    });
  }

  // --- Chapter 2, the safety layer ---------------------------------------------------------
  // Each calculator follows the safety layer's rules in its code's order, with its numbers from the page.
  // The examples' inputs are chosen to show a rule; they aren't flight data unless the page says so.
  function formula(key) {
    const found = NUMBERS.formulas[key];
    if (!found) throw new Error("The page's tour-numbers has no formula " + key + ": add it to tools/tour_numbers.py");
    return found.value;
  }
  function g(x) { return String(Number(x.toFixed(6))); }
  function checkedIn(root, name) { return root.querySelector('input[name="' + name + '"]:checked').value; }
  function setRadio(root, name, v) { root.querySelector('input[name="' + name + '"][value="' + v + '"]').checked = true; }
  function presetsOf(root, examples, apply, render, first) {
    const buttons = root.querySelectorAll("[data-preset]");
    function press(key) {
      buttons.forEach(function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-preset") === key)); });
    }
    buttons.forEach(function (b) {
      b.addEventListener("click", function () {
        const key = b.getAttribute("data-preset");
        apply(examples[key]);
        press(key);
        render();
      });
    });
    root.addEventListener("input", function (event) {
      if (event.target.matches("input")) { press(null); render(); }
    });
    apply(examples[first]);
    press(first);
    render();
  }
  function lightRules(listId, on) {
    document.querySelectorAll("#" + listId + " li").forEach(function (li) {
      li.classList.toggle("on", on.indexOf(li.getAttribute("data-rule")) >= 0);
    });
  }
  // The in-flight velocity uncertainty limit at a height, or at an unknown height (null).
  function flowLimit(height) {
    const floor = value("FLOW_VELOCITY_UNCERTAINTY");
    if (height === null) return floor;
    return Math.min(value("MAX_VELOCITY_UNCERTAINTY_LIMIT"), Math.max(floor, value("VELOCITY_UNCERTAINTY_LIMIT_PER_METER") * height));
  }

  // Section 2: the safety pre-check, as safety_pre_check() lists its reasons
  const PC_EXAMPLES = {
    hover: { where: "flight", quiet: "none", age: 0.1, volts: 3.6, prev: "ok", status: "ok", height: 0.5, unc: 0.02 },
    quiet: { where: "flight", quiet: "status", age: 0.6, volts: 3.6, prev: "ok", status: "ok", height: 0.5, unc: 0.02 },
    dip: { where: "climb", quiet: "none", age: 0.1, volts: 3.1, prev: "ok", status: "ok", height: 0.1, unc: 0.05 },
    low: { where: "flight", quiet: "none", age: 0.1, volts: 3.15, prev: "low", status: "ok", height: 0.5, unc: 0.02 },
    dark: { where: "flight", quiet: "none", age: 0.1, volts: 3.6, prev: "ok", status: "ok", height: 0.5, unc: 0.09 },
    floor: { where: "floor", quiet: "none", age: 0.1, volts: 3.9, prev: "ok", status: "ok", height: 0, unc: 0.12 },
  };
  function setupPreCheck() {
    const root = document.getElementById("pc");
    if (!root) return;
    const input = {};
    ["age", "volts", "height", "unc"].forEach(function (k) { input[k] = document.getElementById("pc-" + k); });
    const out = {};
    ["age", "volts", "height", "unc"].forEach(function (k) { out[k] = document.getElementById("pc-" + k + "-out"); });
    const answer = document.getElementById("pc-answer");
    const reasons = document.getElementById("pc-reasons");
    const NAMES = { position: "position estimate", status: "drone status", down: "down range", battery: "battery voltage" };
    function render() {
      const where = checkedIn(root, "pc-where");
      const quiet = checkedIn(root, "pc-quiet");
      const age = parseFloat(input.age.value);
      const volts = parseFloat(input.volts.value);
      const height = parseFloat(input.height.value);
      const unc = parseFloat(input.unc.value);
      const prev = checkedIn(root, "pc-prev");
      const status = checkedIn(root, "pc-status");
      const low = value("LOW_BATTERY_VOLTAGE");
      input.age.disabled = quiet === "none";
      input.height.disabled = where !== "flight";
      input.unc.disabled = where !== "flight";
      out.age.textContent = quiet === "none" ? "—" : fmt(age) + " s";
      out.volts.textContent = fmt(volts) + " V";
      out.height.textContent = fmt(height) + " m";
      out.unc.textContent = fmt(unc, 3) + " m/s";
      const failures = [];
      const on = [];
      if (quiet !== "none") {
        const limit = value(quiet === "battery" ? "BATTERY_STALE_AFTER" : "STALE_AFTER");
        if (age > limit) {
          failures.push(NAMES[quiet] + " is " + fmt(age) + " s old (stale after " + g(limit) + " s)");
          on.push("age");
        }
      }
      if (volts < low && prev !== "ok") {
        failures.push("battery at " + fmt(volts) + " V (land below " + fmt(low) + " V)");
        on.push("battery");
      }
      if (status === "crashed") { failures.push("the drone reports a crash"); on.push("status"); }
      if (status === "tumbled") { failures.push("the drone reports it has tumbled"); on.push("status"); }
      if (where === "flight") {
        const known = !(quiet === "position" && age > value("STALE_AFTER"));
        const limit = flowLimit(known ? height : null);
        if (!(unc < limit)) {
          failures.push("velocity uncertainty " + fmt(unc, 3) + " m/s in flight, must be under " + g(limit) + " at " + (known ? fmt(height) + " m" : "an unknown height") + ": no flow");
          on.push("flow");
        }
      }
      answer.textContent = failures.length ? "Fails, " + failures.length + (failures.length === 1 ? " reason" : " reasons") : "Passes";
      reasons.textContent = failures.length ? "Safety pre-check failed: " + failures.join("; ") + ". Landing." : "Nothing logged: the behavior may run this tick.";
      lightRules("pc-rules", on);
    }
    function apply(e) {
      setRadio(root, "pc-where", e.where);
      setRadio(root, "pc-quiet", e.quiet);
      setRadio(root, "pc-prev", e.prev);
      setRadio(root, "pc-status", e.status);
      input.age.value = String(e.age);
      input.volts.value = String(e.volts);
      input.height.value = String(e.height);
      input.unc.value = String(e.unc);
    }
    presetsOf(root, PC_EXAMPLES, apply, render, "hover");
  }

  // Section 4: the low-battery limit's two readings in a row, one reading a second
  const BATT_EXAMPLES = { dip: [1], down: [6, 7, 8, 9], first: [0] };
  function setupBattery() {
    const root = document.getElementById("batt");
    if (!root) return;
    const strip = document.getElementById("batt-strip");
    const answer = document.getElementById("batt-answer");
    const low = value("LOW_BATTERY_VOLTAGE");
    let lows = [];
    const cells = [];
    for (let i = 0; i < 10; i++) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "batt-cell";
      b.addEventListener("click", function () {
        lows[i] = !lows[i];
        root.querySelectorAll("[data-preset]").forEach(function (p) { p.setAttribute("aria-pressed", "false"); });
        render();
      });
      strip.appendChild(b);
      cells.push(b);
    }
    function render() {
      let fail = -1;
      for (let i = 0; i < 10 && fail < 0; i++) if (lows[i] && (i === 0 || lows[i - 1])) fail = i;
      cells.forEach(function (b, i) {
        const v = lows[i] ? low - 0.05 : low + 0.08;
        b.textContent = "";
        const t = document.createElement("span");
        t.className = "t";
        t.textContent = i + " s";
        const volts = document.createElement("b");
        volts.textContent = fmt(v) + " V";
        b.append(t, volts);
        b.classList.toggle("low", lows[i]);
        b.classList.toggle("fail", i === fail);
        b.classList.toggle("after", fail >= 0 && i > fail);
        b.setAttribute("aria-pressed", String(!!lows[i]));
        b.setAttribute("aria-label", i + " s, " + fmt(v) + " V" + (i === fail ? ", the pre-check fails" : ""));
      });
      if (fail === 0) answer.textContent = "Fails at 0 s: the first reading has none before it, so it decides alone. The drone lands.";
      else if (fail > 0) answer.textContent = "Fails at " + fail + " s: two readings in a row below " + fmt(low) + " V. The drone lands.";
      else if (lows.some(Boolean)) answer.textContent = "Passes every reading: a low reading alone, with a good one before it, doesn't fail it.";
      else answer.textContent = "Passes every reading.";
    }
    presetsOf(root, BATT_EXAMPLES, function (picked) {
      lows = [];
      for (let i = 0; i < 10; i++) lows.push(picked.indexOf(i) >= 0);
    }, render, "dip");
  }

  // Section 5: the in-flight velocity uncertainty limit against height
  const VU_EXAMPLES = {
    low: { height: 0.2, unc: 0.02, known: "known" },
    ff3: { height: 0.5, unc: 0.031, known: "known" },
    dark: { height: 0.5, unc: 0.09, known: "known" },
    unknown: { height: 0.5, unc: 0.031, known: "unknown" },
  };
  function setupFlowLimit() {
    const root = document.getElementById("vu");
    const svg = document.getElementById("vu-chart");
    if (!root || !svg) return;
    const height = document.getElementById("vu-height");
    const unc = document.getElementById("vu-unc");
    const answer = document.getElementById("vu-answer");
    const note = document.getElementById("vu-note");
    const X0 = 56, X1 = 404, Y0 = 220, Y1 = 16, HMAX = 1.5, UMAX = 0.15;
    function x(h) { return X0 + (h / HMAX) * (X1 - X0); }
    function y(u) { return Y0 - (u / UMAX) * (Y0 - Y1); }
    [0, 0.05, 0.1, 0.15].forEach(function (u) {
      el("line", { x1: X0, x2: X1, y1: y(u), y2: y(u), class: "grid-line" }, svg);
      el("text", { x: X0 - 8, y: y(u) + 4, "text-anchor": "end", class: "axis-text" }, svg, g(u));
    });
    [0, 0.5, 1, 1.5].forEach(function (h) {
      el("text", { x: x(h), y: Y0 + 16, "text-anchor": "middle", class: "axis-text" }, svg, g(h) + " m");
    });
    el("text", { x: X1, y: Y0 + 34, "text-anchor": "end", class: "axis-text" }, svg, "height");
    el("text", { x: 4, y: Y1 - 4, class: "axis-text" }, svg, "m/s");
    const points = [0, formula("velocity-uncertainty-limit-grows-from"), formula("velocity-uncertainty-limit-capped-from"), HMAX]
      .map(function (h) { return x(h) + "," + y(flowLimit(h)); }).join(" ");
    el("polyline", { points: points, fill: "none", style: "stroke: var(--accent); stroke-width: 2" }, svg);
    const strict = el("line", { x1: X0, x2: X1, y1: y(flowLimit(null)), y2: y(flowLimit(null)), style: "stroke: var(--accent); stroke-dasharray: 4 4" }, svg);
    const guide = el("line", { y1: Y0, class: "grid-line" }, svg);
    const dot = el("circle", { r: 6 }, svg);
    function render() {
      const h = parseFloat(height.value);
      const u = parseFloat(unc.value);
      const known = checkedIn(root, "vu-known") === "known";
      const limit = flowLimit(known ? h : null);
      const passes = u < limit;
      document.getElementById("vu-height-out").textContent = fmt(h) + " m";
      document.getElementById("vu-unc-out").textContent = fmt(u, 3) + " m/s";
      strict.style.display = known ? "none" : "";
      guide.setAttribute("x1", x(h));
      guide.setAttribute("x2", x(h));
      guide.setAttribute("y2", y(u));
      dot.setAttribute("cx", x(h));
      dot.setAttribute("cy", y(Math.min(u, UMAX)));
      dot.style.fill = passes ? "var(--good)" : "var(--critical)";
      answer.textContent = (passes ? "Passes: " : "Fails: ") + fmt(u, 3) + (passes ? " is under " : " isn't under ") + g(limit) + " m/s";
      const fixed = value("FLOW_VELOCITY_UNCERTAINTY");
      note.textContent = !known
        ? "The height isn't known, so the strictest limit applies, " + g(fixed) + " m/s, whatever the drone's real height."
        : passes && !(u < fixed)
          ? "With the old fixed limit of " + g(fixed) + " m/s, this reading would have landed the drone."
          : "The limit at " + fmt(h) + " m is " + g(limit) + " m/s.";
    }
    presetsOf(root, VU_EXAMPLES, function (e) {
      height.value = String(e.height);
      unc.value = String(e.unc);
      setRadio(root, "vu-known", e.known);
    }, render, "ff3");
    // Click or drag in the chart to set the height and the velocity uncertainty there.
    function setFromPointer(event) {
      const m = svg.getScreenCTM();
      if (!m) return;
      const p = new DOMPoint(event.clientX, event.clientY).matrixTransform(m.inverse());
      const h = Math.min(HMAX, Math.max(0, ((p.x - X0) / (X1 - X0)) * HMAX));
      const u = Math.min(UMAX, Math.max(0, ((Y0 - p.y) / (Y0 - Y1)) * UMAX));
      height.value = String(Math.round(h * 100) / 100);
      unc.value = String(Math.round(u * 1000) / 1000);
      setRadio(root, "vu-known", "known");
      height.dispatchEvent(new Event("input", { bubbles: true }));
    }
    let dragging = false;
    svg.addEventListener("pointerdown", function (event) {
      dragging = true;
      svg.setPointerCapture(event.pointerId);
      setFromPointer(event);
    });
    svg.addEventListener("pointermove", function (event) {
      if (dragging) setFromPointer(event);
    });
    ["pointerup", "pointercancel"].forEach(function (type) {
      svg.addEventListener(type, function () { dragging = false; });
    });
  }

  // Section 6: the take-off rule, as judge() and the functions it calls give the verdict
  const TO_EXAMPLES = {
    ready: { status: "armed", volts: 3.9, down: 0.02, unc: 0.01, speed: 0, dist: 0.01 },
    landed: { status: "flying", volts: 3.7, down: 0.02, unc: 0.01, speed: 0, dist: 0.02 },
    flat: { status: "armed", volts: 3.61, down: 0.02, unc: 0.01, speed: 0, dist: 0.01 },
    moving: { status: "armed", volts: 3.9, down: 0.02, unc: 0.01, speed: 0.08, dist: 0.02 },
    moved: { status: "armed", volts: 3.9, down: 0.02, unc: 0.01, speed: 0, dist: 0.2 },
    dark: { status: "armed", volts: 3.9, down: 0.02, unc: 0.12, speed: 0.1, dist: 0.25 },
  };
  function setupTakeOff() {
    const root = document.getElementById("to");
    if (!root) return;
    const keys = ["volts", "down", "unc", "speed", "dist"];
    const input = {};
    keys.forEach(function (k) { input[k] = document.getElementById("to-" + k); });
    const answer = document.getElementById("to-answer");
    const reason = document.getElementById("to-reason");
    function verdict(s) {
      if (s.status === "unarmed") return [1, "the drone isn't armed"];
      if (s.status === "flying") return [1, "the drone is already flying"];
      const takeOff = formula("take-off-battery-voltage");
      if (s.volts < takeOff) return [2, "battery at " + fmt(s.volts) + " V (take off from " + fmt(takeOff) + " V)"];
      const floor = value("TOUCHDOWN_DOWN_RANGE");
      if (!(s.down <= floor)) return [3, "the down range doesn't read the floor: " + fmt(s.down, 3) + " m (floor up to " + g(floor) + ")"];
      if (s.unc >= value("FLOW_VELOCITY_UNCERTAINTY")) return [5, null];
      const maxSpeed = value("FLOOR_MAX_SPEED");
      if (!(s.speed < maxSpeed)) return [6, "the estimate is moving on the floor: " + fmt(s.speed, 3) + " m/s, must be under " + g(maxSpeed)];
      const maxDistance = value("TAKE_OFF_MAX_DISTANCE_FROM_RESET_POINT");
      if (!(s.dist <= maxDistance)) return [7, "the estimate is " + fmt(s.dist, 3) + " m from the reset point, must be within " + g(maxDistance) + ": request an estimate reset"];
      return [8, null];
    }
    function render() {
      const s = { status: checkedIn(root, "to-status") };
      keys.forEach(function (k) { s[k] = parseFloat(input[k].value); });
      document.getElementById("to-volts-out").textContent = fmt(s.volts) + " V";
      document.getElementById("to-down-out").textContent = fmt(s.down, 3) + " m";
      document.getElementById("to-unc-out").textContent = fmt(s.unc, 3) + " m/s";
      document.getElementById("to-speed-out").textContent = fmt(s.speed, 3) + " m/s";
      document.getElementById("to-dist-out").textContent = fmt(s.dist, 3) + " m";
      const result = verdict(s);
      const approved = result[1] === null;
      answer.textContent = (approved ? "Approved" : "Refused") + ", by rule " + result[0];
      reason.textContent = approved
        ? result[0] === 5 ? "No reason: with no flow, the initial climb checks the flow once it's above the floor." : "No reason: approved."
        : result[1];
      lightRules("to-rules", [String(result[0])]);
    }
    presetsOf(root, TO_EXAMPLES, function (e) {
      setRadio(root, "to-status", e.status);
      keys.forEach(function (k) { input[k].value = String(e[k]); });
    }, render, "ready");
  }

  // Section 7: the command slots in one tick, with the warning once per streak
  function setupSlots() {
    const root = document.getElementById("slots");
    if (!root) return;
    const log = document.getElementById("slot-log");
    let tick = 1;
    let reset = false;
    const slots = {
      movement: { request: null, replacedThisTick: false, replacedLastTick: false },
      buzzer: { request: null, replacedThisTick: false, replacedLastTick: false },
    };
    function line(level, message) {
      const li = document.createElement("li");
      const lv = document.createElement("span");
      lv.className = "lvl " + level.toLowerCase();
      lv.textContent = level;
      li.append(lv, document.createTextNode("tick " + tick + ": " + message));
      log.prepend(li);
      while (log.children.length > 14) log.lastElementChild.remove();
    }
    function show() {
      document.getElementById("slot-movement").textContent = slots.movement.request || "empty";
      document.getElementById("slot-buzzer").textContent = slots.buzzer.request || "empty";
      document.getElementById("slot-reset").textContent = reset ? "ResetEstimate()" : "none";
    }
    root.querySelectorAll("[data-ask]").forEach(function (button) {
      button.addEventListener("click", function () {
        const request = button.getAttribute("data-ask");
        const name = button.getAttribute("data-slot");
        if (name === "reset") {
          reset = true;
        } else {
          const slot = slots[name];
          const replaced = slot.request;
          slot.request = request;
          if (replaced) {
            line("DEBUG", request + " replaces " + replaced + " in the " + name + " slot");
            if (!(slot.replacedThisTick || slot.replacedLastTick)) {
              line("WARNING", "Two " + name + " requests in one tick: " + request + " replaces " + replaced + ". Warned once per streak; every replacement is logged at debug level.");
            }
            slot.replacedThisTick = true;
          }
        }
        show();
      });
    });
    document.getElementById("slots-send").addEventListener("click", function () {
      let sent = false;
      ["movement", "buzzer"].forEach(function (name) {
        const slot = slots[name];
        if (slot.request) { line("INFO", "Sending " + slot.request); sent = true; }
        slot.request = null;
        slot.replacedLastTick = slot.replacedThisTick;
        slot.replacedThisTick = false;
      });
      if (reset) { line("INFO", "Sending ResetEstimate()"); sent = true; }
      reset = false;
      if (!sent) line("INFO", "nothing to send");
      tick += 1;
      show();
    });
    show();
  }

  document.addEventListener("DOMContentLoaded", function () {
    setupLinks();
    setupTerms();
    setupSelect("#layers .layer", "data-layer", ".layer-card");
    setupSelect("#modules .mod", "data-mod", ".mod-card");
    setupSelect("#sm .branch", "data-branch", ".branch-card");
    setupSelect("#steps .step", "data-step", ".step-card");
    setupSelect("#whatifs .wi", "data-wi", ".wi-card");
    setupSelect("#trip .trip", "data-trip", ".trip-card");
    setupSelect("#reading .reading", "data-reading", ".reading-card");
    setupSelect("#cmd .cmd", "data-cmd", ".cmd-card");
    setupSelect("#tickorder .mod", "data-tk", ".tk-card");
    setupSelect("#reqs .mod", "data-req", ".req-card");
    setupSelect("#ends .mod", "data-end", ".end-card");
    setupNext("#reading .reading", "data-reading", "data-reading-next");
    setupNext("#cmd .cmd", "data-cmd", "data-cmd-next");
    setupTree();
    setupTimeline();
    setupFlight();
    setupWatchdog();
    setupMayBeFlying();
    setupStepBars();
    setupHeroTick();
    setupAssembly();
    setupLinkLoss();
    setupPreCheck();
    setupBattery();
    setupFlowLimit();
    setupTakeOff();
    setupSlots();
  });

  // Chapter 1's assembly drawing: the parts drop into their slots in turn, play their own pictures while seated,
  // then lift out in turn. Without this, or for a reader who prefers reduced motion, they sit in their slots.
  function setupAssembly() {
    const drawing = document.querySelector(".asm-drawing svg");
    if (!drawing || reduceMotion) return;
    const parts = Array.from(drawing.querySelectorAll(".asm-part"));
    const STAGGER_MS = 250;  // between one part and the next
    const MOVE_MS = 900;     // a drop or a lift, as tour.css's transition
    const HOLD_MS = 6500;    // seated after the last part lands, so each picture plays through at least twice
    const REST_MS = 1200;    // all out, before the next drop
    const everyPart = (step) => parts.forEach((part, i) => setTimeout(() => step(part), i * STAGGER_MS));
    const allMoved = (parts.length - 1) * STAGGER_MS + MOVE_MS;
    drawing.classList.add("asm-live");
    function drop() {
      everyPart((part) => {
        part.classList.add("in");
        setTimeout(() => part.classList.add("seated"), MOVE_MS);
      });
      setTimeout(lift, allMoved + HOLD_MS);
    }
    function lift() {
      everyPart((part) => part.classList.remove("seated", "in"));
      setTimeout(drop, allMoved + REST_MS);
    }
    setTimeout(drop, REST_MS);
  }

  // The hero's readout counts ticks at the tick rate. It stays still for a reader who prefers reduced motion.
  function setupHeroTick() {
    const counter = document.querySelector(".hero-tick");
    if (!counter || reduceMotion) return;
    let tick = 0;
    setInterval(() => {
      tick = (tick + 1) % 100000;
      counter.textContent = String(tick).padStart(5, "0");
    }, 1000 / value("TICK_RATE"));
  }
})();
