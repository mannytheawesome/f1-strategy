(() => {
  const SVG_NS = "http://www.w3.org/2000/svg";
  const TYPE_LABEL = { SC: "SC", VSC: "VSC", REDFLAG: "RED" };
  const TYPE_TAG_CLASS = { SC: "sc", VSC: "vsc", REDFLAG: "redflag" };

  // The map card is deliberately a light, literal circuit-diagram surface
  // (matching the reference photo format) inside an otherwise dark page --
  // colors here are drawn directly, not sourced from the page's dark-theme
  // CSS custom properties, since those were tuned for a dark background and
  // would be low-contrast or invisible on this one.
  const MAP_TRACK = "#15171c";
  const MAP_LINE = "#2f8fd1";
  const MAP_BADGE_FILL = "#15171c";
  const MAP_BADGE_TEXT = "#f4f2ec";
  const MAP_TEXT_DIM = "#5a5f6b";
  const MAP_SF = "#15171c";
  const DRS_COLOR = "#1f9d55";
  const SPEED_TRAP_COLOR = "#d4268f";
  const TYPE_COLOR_MAP = { SC: "#b8891f", VSC: "#c06a1f", REDFLAG: "#c23a3a" };

  const params = new URLSearchParams(location.search);
  const circuit = (params.get("circuit") || "baku").toLowerCase();

  const $ = (id) => document.getElementById(id);

  function el(tag, attrs, text) {
    const e = document.createElementNS(SVG_NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    return e;
  }

  // A true hairpin (Monaco's Fairmont/Grand Hotel hairpin is the extreme
  // case, but every circuit has at least one tight corner) reverses
  // direction by upwards of 150 degrees in a small physical space. Fed
  // straight into the Catmull-Rom spline below, a single sparse vertex at
  // that kind of angle renders as a narrow pointed "V" wedge, not a rounded
  // loop -- there simply isn't enough point density there for the spline to
  // show the real curvature, no matter how the tangents are fit. Detour
  // sharp vertices (deflection angle past ANGLE_THRESHOLD_DEG) through a
  // real circular arc, tangent to both adjacent edges, and feed the spline
  // several sampled points along that arc instead of the one sharp vertex --
  // this is the standard "rounded polygon corner" construction (the same
  // idea as a rounded-rect corner), just applied per-vertex at whatever
  // angle that vertex actually turns through. Gentle corners (most of any
  // track) are far under the threshold and pass through untouched.
  function roundSharpCorners(points) {
    const ANGLE_THRESHOLD_DEG = 100;
    const EDGE_FRACTION = 0.35; // cap tangent distance to this fraction of the shorter adjacent edge
    const ARC_SAMPLES = 3;
    // Found on Shanghai's turn 13, right before its ~718-unit back straight
    // (by far the longest segment on that track): rounding a sharp vertex
    // whose two adjacent segments are this imbalanced backfires. The arc
    // insertion packs several new points into a tiny span (short side), and
    // that short internal spacing paired with the one genuinely long
    // neighbor distorts the spline's tangent there enough to pull the curve
    // back through the track's own entry path a few corners earlier --
    // measured directly (closest approach of non-adjacent track points went
    // from a safe 19.4 units on the raw straight-line polygon to 7.5 units,
    // under half the rendered stroke width, after rounding). Leaving a
    // vertex like this as a single sharp point and letting the natural
    // (unrounded) spline handle it measured consistently better: 21.2 units
    // for Shanghai, plus real improvements on Suzuka and Miami's own most
    // imbalanced vertices, with no regression on any of the other 24
    // circuits checked the same way.
    const RATIO_SUPPRESS = 0.12;
    const n = points.length;
    const result = [];
    for (let i = 0; i < n; i++) {
      const prev = points[(i - 1 + n) % n], curr = points[i], next = points[(i + 1) % n];
      const ax = prev[1], ay = prev[2], bx = curr[1], by = curr[2], cx = next[1], cy = next[2];
      const v1x = bx - ax, v1y = by - ay, v2x = cx - bx, v2y = cy - by;
      const len1 = Math.hypot(v1x, v1y), len2 = Math.hypot(v2x, v2y);
      const dot = (v1x * v2x + v1y * v2y) / (len1 * len2 || 1);
      const deflectionDeg = Math.acos(Math.max(-1, Math.min(1, dot))) * 180 / Math.PI;
      const segmentRatio = Math.min(len1, len2) / (Math.max(len1, len2) || 1);
      if (deflectionDeg < ANGLE_THRESHOLD_DEG || segmentRatio < RATIO_SUPPRESS) {
        result.push(curr); continue;
      }

      // interior angle at the vertex, between (vertex->prev) and (vertex->next)
      const uax = ax - bx, uay = ay - by, wcx = cx - bx, wcy = cy - by;
      const ulen = Math.hypot(uax, uay), wlen = Math.hypot(wcx, wcy);
      const cosPhi = (uax * wcx + uay * wcy) / (ulen * wlen || 1);
      const phi = Math.acos(Math.max(-1, Math.min(1, cosPhi)));
      if (phi < 1e-3) { result.push(curr); continue; } // degenerate (near-180 straight-back), leave as-is

      const t = EDGE_FRACTION * Math.min(len1, len2);
      const r = t * Math.tan(phi / 2);
      const uax_n = uax / ulen, uay_n = uay / ulen, wcx_n = wcx / wlen, wcy_n = wcy / wlen;
      const T1x = bx + uax_n * t, T1y = by + uay_n * t;
      const T2x = bx + wcx_n * t, T2y = by + wcy_n * t;
      let bisx = uax_n + wcx_n, bisy = uay_n + wcy_n;
      const bisLen = Math.hypot(bisx, bisy) || 1;
      bisx /= bisLen; bisy /= bisLen;
      const centerDist = r / Math.sin(phi / 2);
      const Ox = bx + bisx * centerDist, Oy = by + bisy * centerDist;
      const a1 = Math.atan2(T1y - Oy, T1x - Ox), a2 = Math.atan2(T2y - Oy, T2x - Ox);
      let delta = a2 - a1;
      while (delta > Math.PI) delta -= 2 * Math.PI;
      while (delta < -Math.PI) delta += 2 * Math.PI;

      result.push([curr[0], T1x, T1y]);
      for (let s = 1; s <= ARC_SAMPLES; s++) {
        const a = a1 + delta * (s / (ARC_SAMPLES + 1));
        result.push([curr[0], Ox + r * Math.cos(a), Oy + r * Math.sin(a)]);
      }
      result.push([curr[0], T2x, T2y]);
    }
    return result;
  }

  // Straight-line segments between corner points read as an artificial,
  // faceted polygon no matter how many points are used -- real corners are
  // curved, not pointed, and stroke-linejoin:round only softens the joint at
  // a fixed radius scaled to stroke-width, not to the corner's real geometry.
  // Fit a closed centripetal Catmull-Rom spline through the points instead
  // (converted to cubic Bezier segments) so the track reads as a continuous
  // curve. Centripetal (alpha=0.5), not the simpler uniform parametrization,
  // specifically because point spacing here is wildly uneven -- long gaps on
  // straights, tightly clustered points through a hairpin -- and uniform
  // Catmull-Rom is prone to overshoot loops/cusps exactly in that situation.
  function pathFromPoints(rawPoints) {
    if (rawPoints.length < 3) {
      return rawPoints.map((p, i) => `${i === 0 ? "M" : "L"} ${p[1]},${p[2]}`).join(" ") + " Z";
    }
    const points = roundSharpCorners(rawPoints);
    const pts = points.map(p => [p[1], p[2]]);
    const n = pts.length;

    const alpha = 0.5;
    const at = (i) => pts[((i % n) + n) % n];
    const dist = (a, b) => Math.max(Math.hypot(b[0] - a[0], b[1] - a[1]), 1e-6);

    let d = `M ${pts[0][0]},${pts[0][1]}`;
    for (let i = 0; i < n; i++) {
      const p0 = at(i - 1), p1 = at(i), p2 = at(i + 1), p3 = at(i + 2);
      const t1 = Math.pow(dist(p0, p1), alpha);
      const t2 = t1 + Math.pow(dist(p1, p2), alpha);
      const t3 = t2 + Math.pow(dist(p2, p3), alpha);

      const m1x = (t2 - t1) * ((p1[0] - p0[0]) / t1 - (p2[0] - p0[0]) / t2 + (p2[0] - p1[0]) / (t2 - t1));
      const m1y = (t2 - t1) * ((p1[1] - p0[1]) / t1 - (p2[1] - p0[1]) / t2 + (p2[1] - p1[1]) / (t2 - t1));
      const m2x = (t2 - t1) * ((p2[0] - p1[0]) / (t2 - t1) - (p3[0] - p1[0]) / (t3 - t1) + (p3[0] - p2[0]) / (t3 - t2));
      const m2y = (t2 - t1) * ((p2[1] - p1[1]) / (t2 - t1) - (p3[1] - p1[1]) / (t3 - t1) + (p3[1] - p2[1]) / (t3 - t2));

      const c1x = p1[0] + m1x / 3, c1y = p1[1] + m1y / 3;
      const c2x = p2[0] - m2x / 3, c2y = p2[1] - m2y / 3;

      d += ` C ${c1x.toFixed(2)},${c1y.toFixed(2)} ${c2x.toFixed(2)},${c2y.toFixed(2)} ${p2[0]},${p2[1]}`;
    }
    return d + " Z";
  }

  function checkeredFlagIcon(cx, cy, size) {
    const g = el("g", {});
    const cols = 2, rows = 4, cellW = size / cols, cellH = size / rows;
    for (let r = 0; r < rows; r++) {
      for (let c = 0; c < cols; c++) {
        const dark = (r + c) % 2 === 0;
        g.appendChild(el("rect", {
          x: cx - size / 2 + c * cellW, y: cy - size / 2 + r * cellH,
          width: cellW, height: cellH,
          fill: dark ? MAP_SF : "#f4f2ec", stroke: MAP_SF, "stroke-width": 0.5,
        }));
      }
    }
    return g;
  }

  function directionChevron(x, y, angleRad, size) {
    return el("path", {
      d: `M ${-size * 0.4} ${-size * 0.6} L ${size * 0.5} 0 L ${-size * 0.4} ${size * 0.6}`,
      transform: `translate(${x},${y}) rotate(${angleRad * 180 / Math.PI})`,
      fill: "none", stroke: MAP_SF, "stroke-width": 2.5,
      "stroke-linecap": "round", "stroke-linejoin": "round",
    });
  }

  // A small leader-line callout box, same visual idea wherever it's used
  // (DRS zone, speed trap, incident) -- a dot at the real track point, a
  // line out to a label stacked away from the track so text never sits on
  // top of the curve itself.
  function calloutLabel(svg, px, py, labelX, labelY, color, lines, opts) {
    opts = opts || {};
    svg.appendChild(el("line", {
      x1: px, y1: py, x2: labelX, y2: labelY + 6,
      stroke: color, "stroke-width": 1.5, opacity: 0.85,
    }));
    const g = el("g", { transform: `translate(${labelX},${labelY})` });
    lines.forEach((line, i) => {
      g.appendChild(el("text", {
        y: i * (line.size + 4), "font-family": line.mono ? "IBM Plex Mono" : "Big Shoulders Display",
        "font-weight": line.mono ? 600 : 700, "font-size": line.size, fill: line.color || color,
      }, line.text));
    });
    svg.appendChild(g);
  }

  function buildMap(svg, guide) {
    const [x0, y0, w, h] = guide.view_box;
    svg.setAttribute("viewBox", `${x0} ${y0} ${w} ${h}`);

    const d = pathFromPoints(guide.points);
    // track body (thick, near-black asphalt) + a thin racing-line overlay,
    // matching the reference photo's literal style -- this card is a light
    // surface by design, independent of the page's dark theme (see the
    // MAP_* color constants above).
    svg.appendChild(el("path", {
      d, fill: "none", stroke: MAP_TRACK, "stroke-width": Math.max(w, h) * 0.0135,
      "stroke-linejoin": "round", "stroke-linecap": "round",
    }));
    svg.appendChild(el("path", {
      d, fill: "none", stroke: MAP_LINE, "stroke-width": Math.max(w, h) * 0.0016,
      "stroke-linejoin": "round", "stroke-linecap": "round", opacity: 0.85,
    }));

    // start/finish: line, checkered-flag glyph, direction chevrons
    const sf = guide.start_finish;
    if (sf) {
      const g = el("g", {});
      g.appendChild(el("line", { x1: sf.x1, y1: sf.y1, x2: sf.x2, y2: sf.y2, stroke: MAP_SF, "stroke-width": 5 }));
      const flagSize = Math.max(w, h) * 0.012;
      g.appendChild(checkeredFlagIcon((sf.x1 + sf.x2) / 2, (sf.y1 + sf.y2) / 2 - flagSize, flagSize));
      g.appendChild(el("text", {
        x: sf.label_x, y: sf.label_y, "font-family": "IBM Plex Mono", "font-weight": 600,
        "font-size": 12, fill: MAP_SF,
      }, "START"));

      // direction chevrons point from the line toward Turn 1
      const turn1 = guide.points.find(p => p[0] === "1");
      if (turn1) {
        const mx = (sf.x1 + sf.x2) / 2, my = (sf.y1 + sf.y2) / 2;
        const dx = turn1[1] - mx, dy = turn1[2] - my;
        const len = Math.hypot(dx, dy) || 1;
        const angle = Math.atan2(dy / len, dx / len);
        const chevronSize = Math.max(w, h) * 0.018;
        [0.5, 1.0].forEach(mult => {
          g.appendChild(directionChevron(mx + (dx / len) * 22 * mult, my + (dy / len) * 22 * mult, angle, chevronSize));
        });
      }
      svg.appendChild(g);
    }

    // highlight ring on the repeat flashpoint, if any
    if (guide.highlight_point) {
      svg.appendChild(el("circle", {
        cx: guide.highlight_point[0], cy: guide.highlight_point[1], r: 30,
        fill: "#c23a3a", opacity: 0.12,
      }));
    }

    // corner numbers: large black badges with a bold white number, matching
    // the reference photo's treatment (replacing the old small faint text).
    const badgeR = Math.max(w, h) * 0.011;
    for (const [label, lx, ly] of (guide.corner_labels || [])) {
      const g = el("g", {});
      g.appendChild(el("circle", { cx: lx, cy: ly, r: badgeR, fill: MAP_BADGE_FILL, stroke: "#ffffff", "stroke-width": 2 }));
      g.appendChild(el("text", {
        x: lx, y: ly + badgeR * 0.35, "text-anchor": "middle", "font-family": "IBM Plex Mono",
        "font-weight": 700, "font-size": badgeR * 0.95, fill: MAP_BADGE_TEXT,
      }, label));
      svg.appendChild(g);
    }

    // DRS detection zones -- a dot at each real detection point, stacked
    // callouts along the top-right so they don't collide with the incident
    // stack (top-left) or the track itself.
    let drsY = 16;
    const drsZones = guide.drs_zones || [];
    drsZones.forEach((zone, i) => {
      const [dx, dy] = zone.detection;
      svg.appendChild(el("circle", { cx: dx, cy: dy, r: 7, fill: DRS_COLOR, stroke: "#fff", "stroke-width": 2 }));
      calloutLabel(svg, dx, dy, w - 230, drsY, DRS_COLOR, [
        { text: drsZones.length > 1 ? `DRS DETECTION ${i + 1}` : "DRS DETECTION", size: 13, mono: true },
      ]);
      drsY += 30;
    });

    // speed trap -- single dot + callout, placed below the DRS stack.
    if (guide.speed_trap) {
      const [tx, ty] = guide.speed_trap;
      svg.appendChild(el("circle", { cx: tx, cy: ty, r: 7, fill: SPEED_TRAP_COLOR, stroke: "#fff", "stroke-width": 2 }));
      calloutLabel(svg, tx, ty, w - 230, drsY + 10, SPEED_TRAP_COLOR, [
        { text: "SPEED TRAP", size: 13, mono: true },
      ]);
    }

    // incidents: one marker per unique point, one stacked label per incident.
    // Stacked top-to-bottom in the same order as their real track position
    // (not authored order) so leader lines flow roughly parallel instead of
    // crossing every which way.
    const seenPoints = new Set();
    const leftX = 30, lineEndX = 300;
    let stackY = 16;
    const rowH = 46;

    const ordered = [...guide.incidents].sort((a, b) => a.point[1] - b.point[1]);
    for (const inc of ordered) {
      const [px, py] = inc.point;
      const key = `${px},${py}`;
      if (!seenPoints.has(key)) {
        seenPoints.add(key);
        const color = TYPE_COLOR_MAP[inc.type] || TYPE_COLOR_MAP.SC;
        if (inc.type === "REDFLAG") {
          svg.appendChild(el("rect", {
            x: px - 8.5, y: py - 8.5, width: 17, height: 17,
            fill: color, stroke: "#f4f2ec", "stroke-width": 2,
          }));
        } else {
          svg.appendChild(el("circle", {
            cx: px, cy: py, r: 9, fill: color, stroke: "#f4f2ec", "stroke-width": 2,
          }));
        }
      }

      const color = TYPE_COLOR_MAP[inc.type] || TYPE_COLOR_MAP.SC;
      calloutLabel(svg, px, py, leftX, stackY, color, [
        { text: `${inc.year} · ${inc.corner_label}`, size: 15 },
        { text: `${inc.who}, lap ${inc.lap}. ${TYPE_LABEL[inc.type] || inc.type}.`, size: 10.5, mono: false, color: MAP_TEXT_DIM },
      ]);
      stackY += rowH;
    }
  }

  function renderPitLoss(container, pitLoss) {
    const rows = [
      ["Green flag", pitLoss.green, "var(--ink-faint)", pitLoss.green],
      ["Full Safety Car", pitLoss.sc, "var(--sc)", pitLoss.green],
      ["Virtual SC", pitLoss.vsc, "var(--vsc)", pitLoss.green],
      ["Red flag", pitLoss.redflag, "var(--redflag)", pitLoss.green],
    ];
    for (const [name, val, color, base] of rows) {
      const pct = Math.max(2, (val / base) * 100);
      const row = document.createElement("div");
      row.className = "pit-row";
      row.innerHTML = `
        <div class="pit-name">${name}</div>
        <div class="pit-bar-track"><div class="pit-bar" style="width:${pct}%;background:${color}"></div></div>
        <div class="pit-val">${val}s</div>`;
      container.appendChild(row);
    }
  }

  function renderFavourite(tbody, emptyEl, stageEl, favourites) {
    if (!favourites || !favourites.length) {
      stageEl.hidden = false;
      emptyEl.hidden = false;
      return;
    }
    stageEl.hidden = false;
    const mostRecentYear = Math.max(...favourites.map(f => f.year));
    // oldest -> newest in the cache; show newest first, matching the
    // incident log's own "most recent news first" reading order.
    const rows = [...favourites].sort((a, b) => b.year - a.year);
    for (const f of rows) {
      const tr = document.createElement("tr");
      const isMostRecent = f.year === mostRecentYear;
      tr.innerHTML = `
        <td class="yr">${f.year}${isMostRecent ? ' <span class="tl-clean">most recent</span>' : ""}</td>
        <td>
          <span class="odds-bar-track"><span class="odds-bar" style="width:${Math.max(4, f.predicted_win_pct)}%"></span></span>
          <span class="acr">${f.predicted_acronym}</span> ${f.predicted_win_pct}%
        </td>
        <td class="acr">${f.actual_acronym}</td>
        <td class="grid-pos">${f.actual_grid != null ? "P" + f.actual_grid : "—"}</td>
        <td><span class="hit-tag ${f.hit ? "hit" : "miss"}">${f.hit ? "HIT" : "MISS"}</span></td>`;
      tbody.appendChild(tr);
    }
  }

  function renderTimeline(container, stageEl, timeline) {
    if (!timeline || !timeline.length) return;
    stageEl.hidden = false;
    const rows = [...timeline].sort((a, b) => b.year - a.year);
    for (const t of rows) {
      const row = document.createElement("div");
      row.className = "tl-row";
      const segs = (t.events || []).map(e => {
        const endLap = e.end_lap != null ? e.end_lap : t.total_laps;
        const left = (e.start_lap / t.total_laps) * 100;
        const width = Math.max(1, ((endLap - e.start_lap) / t.total_laps) * 100);
        return `<span class="tl-seg ${TYPE_TAG_CLASS[e.type] || ""}" style="left:${left}%;width:${width}%"></span>`;
      }).join("");
      const windText = t.wind_speed_avg != null ? `${t.wind_speed_avg} m/s` : "—";
      row.innerHTML = `
        <div class="tl-year">${t.year}</div>
        <div>
          <div class="tl-track">${segs}</div>
          <div class="tl-axis"><span>Lap 1</span><span>Lap ${t.total_laps}</span></div>
        </div>
        <div class="tl-wind">${windText}<br><span style="font-size:9px">wind avg</span></div>`;
      container.appendChild(row);
    }
  }

  function renderIncidentRows(tbody, incidents) {
    for (const inc of incidents) {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="yr">${inc.year}</td>
        <td>${inc.corner_label}</td>
        <td class="note">${inc.who}</td>
        <td class="lap">${inc.lap}</td>
        <td><span class="tag ${TYPE_TAG_CLASS[inc.type] || ""}">${TYPE_LABEL[inc.type] || inc.type}</span></td>`;
      tbody.appendChild(tr);
    }
  }

  async function main() {
    let guide;
    try {
      const res = await fetch(`/api/circuit_guide?circuit=${encodeURIComponent(circuit)}`);
      if (!res.ok) throw new Error(`${res.status}`);
      guide = await res.json();
    } catch (e) {
      $("loading").hidden = true;
      const err = $("error");
      err.hidden = false;
      err.textContent = `No circuit guide for "${circuit}" yet.`;
      return;
    }

    document.title = `${guide.name} — Circuit Guide`;
    const shortName = guide.name.replace(/\s*(Circuit|Street Circuit|International)\s*$/i, "");
    document.querySelector("#page h1").innerHTML =
      `Where <em>${shortName}</em><br>Goes Wrong.`;

    $("meta").innerHTML = `
      ${guide.location}<br>
      ${guide.corners} corners &middot; ${guide.length_km} km<br>
      <b>${guide.incidents.length} incidents on file</b>`;

    $("dek").innerHTML = guide.dek;
    $("map-title").textContent = guide.headline;

    buildMap($("map"), guide);

    renderFavourite($("favourite-rows"), $("favourite-empty"), $("favourite-stage"), guide.favourites);

    renderPitLoss($("pitchart"), guide.pit_loss);
    $("pit-method").innerHTML =
      `Green/SC/VSC figures are circuit- and condition-measured from the live site's own strategy engine. ` +
      `Red flag = 0s is a regulatory fact (free tyre change under red flag), not necessarily something this circuit's own incidents include.`;

    renderTimeline($("timeline-rows"), $("timeline-stage"), guide.timeline);

    renderIncidentRows($("incident-rows"), guide.incidents);

    $("method-note").innerHTML =
      `<b>Sourcing:</b> every incident here is individually verified against public race reporting ` +
      `(not derived from any live feed), for the corner, driver(s), lap and neutralisation type. ` +
      (guide.incidents_note || "");

    $("loading").hidden = true;
    $("page").hidden = false;
  }

  main();
})();
