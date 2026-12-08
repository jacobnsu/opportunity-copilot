/* Opportunity Copilot — public internship index (client).
   Everything a visitor tells us stays in their own browser (localStorage). Nothing is sent anywhere.
   All posting text is inserted with textContent; nothing from the data is ever parsed as HTML. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const PAGE = 40;
  const KEY = "oc.profile.v1";
  const reduce = matchMedia("(prefers-reduced-motion: reduce)");
  const num = new Intl.NumberFormat("en-US");
  const plural = new Intl.PluralRules("en-US");
  const say = (n, one, many) => num.format(n) + " " + (plural.select(n) === "one" ? one : many);
  const SEASONS = { Spring: 1, Summer: 2, Fall: 3, Winter: 4 };

  const store = {
    get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch { /* private mode: fine */ } },
  };

  let roles = [], meta = null, byId = new Map(), shown = PAGE, lastOpener = null, filtered = [];
  const PRESET = "oc.venture.v1";
  let active = store.get("oc.venture.active") === true;
  const saved = store.get(active ? PRESET : KEY) || {};
  const profile = {
    grad: String(saved.grad || "2030"), term: saved.term || "", where: saved.where || "us",
    visa: saved.visa || "no", fields: Array.isArray(saved.fields) ? saved.fields : [], show: saved.show || "fit", q: "",
  };
  if (!store.get("oc.seen")) document.documentElement.classList.add("first");

  /* ---------------- Eligibility: what the employer's own words say about this visitor ---------------- */
  const STANDING = { yes: 0, maybe: 1, unstated: 2, no: 3 };
  const LABEL = { yes: "Your year", maybe: "Maybe", unstated: "Not stated", no: "Not for you" };

  function verdict(r, p) {
    const G = Number(p.grad), gradMonth = G + "-05";
    const out = { v: "unstated", why: "The posting doesn’t say which class years can apply.", quote: null, notes: [] };
    let listed = [];
    const worse = (v) => { if (STANDING[v] > STANDING[out.v] || out.v === "yes") out.v = v; };

    // Year
    if (r.ay) {
      Object.assign(out, { v: "yes", why: "The employer says every class year can apply.", quote: r.ayq });
    } else if (r.w && (r.w.from || r.w.to)) {
      const inside = (!r.w.from || gradMonth >= r.w.from) && (!r.w.to || gradMonth <= r.w.to);
      const span = describeWindow(r.w);
      if (inside) Object.assign(out, { v: "yes", why: "You graduate in " + G + ", and the employer asks for graduates " + span + ".", quote: r.wq });
      else Object.assign(out, { v: r.wp ? "maybe" : "no", quote: r.wq,
        why: (r.wp ? "The employer prefers graduates " : "The employer asks for graduates ") + span + "; you graduate in " + G + "." });
    } else if (Array.isArray(r.g) && r.g.length) {
      const orList = (a) => a.length < 3 ? a.join(" or ") : a.slice(0, -1).join(", ") + " or " + a[a.length - 1];
      const years = orList(r.g);
      if (r.g.includes(G)) Object.assign(out, { v: "yes", quote: r.gq, why: "Read against the term, this is for the Class of " + years + ", which includes you." });
      else if (Array.isArray(r.ga) && r.ga.includes(G)) Object.assign(out, { v: "maybe", quote: r.gq,
        why: "This could mean the Class of " + years + " or the Class of " + orList(r.ga) + " (it depends on whether the year is current or rising). You could fit." });
      else Object.assign(out, { v: r.gp ? "maybe" : "no", quote: r.gq,
        why: (r.gp ? "The employer prefers the Class of " : "Read against the term, this is for the Class of ") + years + "; you graduate in " + G + "." });
    } else if (r.ln) {
      const m = r.ln.match(/Class(?:es)?(?: of)?\s+((?:20\d\d\s*[\/,&–-]?\s*(?:and\s+)?)+)/i);
      listed = m ? (m[1].match(/20\d\d/g) || []).map(Number) : [];
      if (listed.includes(G)) Object.assign(out, { v: "maybe", why: "A community list says this is for the Class of " + listed.join(" or ") + ". That’s a lead, not proof. Check the posting." });
      else if (listed.length) Object.assign(out, { v: "unstated", why: "A community list says this is for the Class of " + listed.join(" or ") + ". Check the posting." });
    }

    // A possible accelerated graduation never relaxes separate degree or visa rules.
    if (G === 2030 && !r.ay && out.v !== "yes") {
      const windowKnown = r.w && (r.w.from || r.w.to);
      const fitsEarly = windowKnown ? (!r.w.from || r.w.from <= "2029-05") && (!r.w.to || r.w.to >= "2029-05")
        : r.g?.includes(2029) && !r.ga?.includes(2030);
      if (fitsEarly) {
        out.v = "maybe";
        out.special = "Maybe, early-grad play";
        out.why = "May 2029 fits this requirement. Your planned May 2030 graduation falls outside it.";
      } else if (!windowKnown && !r.g?.length && listed.includes(2029) && !listed.includes(2030)) {
        out.v = "maybe";
        out.special = "Maybe, unconfirmed lead";
        out.why = "Only a community list mentions the Class of 2029. Confirm eligibility with the employer.";
      }
    }

    // Degree
    if (r.d === "phd" || r.d === "masters") { worse("no"); out.notes.push({ t: r.d === "phd" ? "This is for PhD students." : "This is for graduate students (master’s or MBA).", q: r.dq }); }
    else if (r.d === "high_school") { worse("no"); out.notes.push({ t: "This is for high school students.", q: r.dq }); }
    else if (r.d === "grad_hint") { worse("maybe"); out.notes.push({ t: "A community list tags this for graduate students. Check the posting.", q: null }); }

    // Sponsorship and citizenship
    if (p.visa === "yes") {
      if (r.v === "none") { worse("no"); out.notes.push({ t: "The employer won’t sponsor a visa.", q: r.vq }); }
      else if (r.v === "citizen") { worse("no"); out.notes.push({ t: "Requires U.S. citizenship or a clearance.", q: r.vq }); }
      else if (r.v === "none_hint" || r.v === "citizen_hint") { worse("maybe"); out.notes.push({ t: "A community list says no sponsorship. Check the posting.", q: null }); }
      else if (r.v === "offered") out.notes.push({ t: "The employer mentions sponsorship.", q: r.vq });
    } else if (r.v === "citizen") {
      out.notes.push({ t: "Requires U.S. citizenship or a clearance.", q: r.vq });
    }
    if (out.v === "no" && out.notes.length && out.why.startsWith("The posting doesn’t")) out.why = out.notes[0].t;
    out.label = (out.v === "maybe" && out.special) || LABEL[out.v];
    return out;
  }

  function describeWindow(w) {
    const f = (s) => { const [y, m] = s.split("-"); return new Date(Number(y), Number(m) - 1, 1).toLocaleString("en-US", { month: "short", year: "numeric" }); };
    if (w.from && w.to) return w.from === w.to ? "in " + f(w.from) : "between " + f(w.from) + " and " + f(w.to);
    return w.from ? "in " + f(w.from) + " or later" : "by " + f(w.to);
  }

  /* ---------------- Filters ---------------- */
  const BAY = /\b(san francisco|sf bay|bay area|silicon valley|san jose|mountain view|palo alto|menlo park|redwood city|san mateo|south san francisco|san bruno|burlingame|san carlos|san rafael|cupertino|santa clara|sunnyvale|milpitas|fremont|berkeley|oakland|emeryville|hayward|pleasanton|walnut creek|foster city|los gatos|campbell|sf,? ca)\b/i;
  const JAPAN = /\b(japan|tokyo|osaka|kyoto|yokohama|nagoya|fukuoka|sapporo|kobe|jp)\b|日本|東京|大阪|京都/iu;
  function bayOrRemote(r) {
    if (r.l.some((l) => BAY.test(l) && !/costa rica|philippines|new zealand|tampa bay|green bay|\b(except|excludes?|excluding|outside|not in)\b/i.test(l))) return true;
    if (!r.r) return false;
    // A remote flag alone doesn't override a named jurisdiction.
    if (!r.l.length) return r.co === "US" || r.co === "?";
    return r.l.some((l) => {
      if (/\b(except|excluding|outside|excludes|not in|non[- ]?us)\b/i.test(l)) return false;
      const area = l.replace(/\b(fully remote|remote|anywhere|worldwide|global|us only|united states(?: of america)?|usa|u\.?s\.?a?|california|north america|only|based|in|within)\b/gi, "")
        .replace(/[\s,.()|/–—-]/g, "");
      return (!area || (area === "CA" && r.co === "US")) &&
        (r.co === "US" || r.co === "?" || /\b(worldwide|global|anywhere|united states|usa|us)\b/i.test(l));
    });
  }
  function inPlace(r, where) {
    if (where === "bay") return bayOrRemote(r);
    if (where === "jp") return r.l.some((l) => JAPAN.test(l));
    if (where === "any") return true;
    if (where === "remote") return !!r.r;
    if (where === "ca") return r.co === "CA";
    return r.co === "US" || r.co === "?"; // unknown locations stay in; the row says where it is
  }
  function inTerm(r, term) {
    if (term === "winter") return /\b(win(?:ter|tern)ships?|winter)\b/i.test(r.t) || r.s.some((t) => t.startsWith("Winter "));
    return !term || !r.s.length || r.s.includes(term);
  }
  function matches(r, q) {
    if (!q) return true;
    return (r._hay || (r._hay = (r.c + " " + r.t + " " + r.l.join(" ")).toLowerCase())).includes(q);
  }

  function compute() {
    const q = profile.q.trim().toLowerCase();
    const base = [], counts = { yes: 0, maybe: 0, unstated: 0, no: 0 }, byField = {};
    for (const r of roles) {
      if (!inTerm(r, profile.term) || !inPlace(r, profile.where) || !matches(r, q)) continue;
      r._v = verdict(r, profile);
      if (profile.show === "fit" && r._v.v === "no") { counts.no++; continue; }
      byField[r.k] = (byField[r.k] || 0) + 1;
      if (profile.fields.length && !profile.fields.includes(r.k)) continue;
      counts[r._v.v]++;
      base.push(r);
    }
    const priority = (r) => r.k === "vc" ? 0 : r.k === "consulting" ||
      /^(?:mckinsey\b|bain (?:&|and) company|bain$|boston consulting group\b|bcg\b)/i.test(r.c) ? 1 : 2;
    base.sort((a, b) => (active ? priority(a) - priority(b) : 0) || STANDING[a._v.v] - STANDING[b._v.v] || (b.p || b.f).localeCompare(a.p || a.f) || a.c.localeCompare(b.c));
    return { list: base, counts, byField };
  }

  /* ---------------- Rendering ---------------- */
  function render(animateList) {
    const { list, counts, byField } = compute();
    filtered = list;
    const paint = () => {
      drawList(list.slice(0, shown), false);
      drawBreakdown(counts, list.length);
      drawChips(byField);
    };
    const vt = animateList && document.startViewTransition && !reduce.matches && !document.hidden;
    if (vt) document.startViewTransition(paint); else paint();
    setCount(list.length);
    $("#hero-line").textContent = profile.show === "fit" ? "internships for you" : (list.length === 1 ? "internship" : "internships") + " in total";
  }

  function drawList(items, append) {
    const ol = $("#list"), tpl = $("#row-template");
    if (!append) ol.replaceChildren();
    const start = ol.children.length;
    const frag = document.createDocumentFragment();
    items.slice(append ? start : 0).forEach((r, i) => {
      const li = tpl.content.firstElementChild.cloneNode(true);
      li.dataset.id = r.id;
      $(".row-title", li).textContent = r.t;
      $(".row-company", li).textContent = r.c;
      $(".row-where", li).textContent = whereText(r);
      const when = $(".row-when", li);
      when.textContent = whenText(r.p || r.f.slice(0, 10));
      if (isNew(r)) when.classList.add("new");
      $(".row-verdict", li).append(pill(r._v));
      if (r._v.quote) {
        const q = document.createElement("span");
        q.className = "row-quote";
        const m = document.createElement("span"); m.className = "mark"; m.textContent = r._v.quote;
        q.append(m);
        $(".row-hit", li).append(q);
      }
      $(".row-hit", li).setAttribute("aria-label", r.t + ", " + r.c + ". " + r._v.label);
      if (append) { li.classList.add("enter"); li.style.setProperty("--i", String(Math.min(i, 12))); }
      frag.append(li);
    });
    ol.append(frag);
    ol.setAttribute("aria-busy", "false");
    $("#more").hidden = filtered.length <= ol.children.length;
    $("#more").textContent = "Show more (" + num.format(filtered.length - ol.children.length) + " left)";
    const empty = $("#empty");
    empty.hidden = filtered.length > 0;
    if (!filtered.length) empty.textContent = profile.q ? "Nothing matches “" + profile.q + "”. Try a company name or a broader word." :
      "Nothing matches every choice yet. Try another term, more fields, or “Everything”.";
  }

  function pill({ v, label }) {
    const s = document.createElement("span");
    s.className = "pill " + v;
    const i = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    i.setAttribute("viewBox", "0 0 12 12"); i.setAttribute("class", "icon"); i.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", { yes: "M2.5 6.3l2.3 2.2 4.7-5", maybe: "M3 6h6", unstated: "M6 3.2v.1M6 5.4v3.4", no: "M3.3 3.3l5.4 5.4M8.7 3.3l-5.4 5.4" }[v]);
    path.setAttribute("fill", "none"); path.setAttribute("stroke", "currentColor"); path.setAttribute("stroke-width", "1.7"); path.setAttribute("stroke-linecap", "round"); path.setAttribute("stroke-linejoin", "round");
    i.append(path); s.append(i, document.createTextNode(label));
    return s;
  }

  function whereText(r) {
    const first = r.l[0] || (r.r ? "Remote" : "Location not listed");
    const more = r.l.length > 1 ? " +" + (r.l.length - 1) : "";
    return (r.r && !/remote/i.test(first) ? first + " · Remote" : first) + more;
  }
  function daysAgo(dateStr) {
    const [y, m, d] = dateStr.slice(0, 10).split("-").map(Number);
    const then = new Date(y, m - 1, d), now = new Date();
    return Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()) - then) / 864e5);
  }
  function whenText(dateStr) {
    if (!dateStr) return "";
    const n = daysAgo(dateStr);
    if (n <= 0) return "Posted today";
    if (n === 1) return "Posted yesterday";
    if (n < 7) return "Posted " + n + " days ago";
    const [y, m, d] = dateStr.split("-").map(Number);
    const sameYear = y === new Date().getFullYear();
    return "Posted " + new Date(y, m - 1, d).toLocaleDateString("en-US", sameYear ? { month: "short", day: "numeric" } : { month: "short", day: "numeric", year: "numeric" });
  }
  function isNew(r) { return r.p ? daysAgo(r.p) <= 2 : false; }

  function drawBreakdown(c, total) {
    const el = $("#breakdown");
    el.replaceChildren();
    const part = (cls, n, text) => {
      if (!n) return;
      const s = document.createElement("span");
      const dot = document.createElement("span"); dot.className = "dot " + cls;
      const b = document.createElement("b"); b.textContent = num.format(n);
      s.append(dot, b, document.createTextNode(" " + text));
      el.append(s);
    };
    part("yes", c.yes, "name your year");
    part("maybe", c.maybe, "might include you");
    part("unstated", c.unstated, "don’t say who can apply");
    if (profile.show === "fit" && c.no) {
      const s = document.createElement("span"); s.className = "hint";
      s.textContent = say(c.no, "role", "roles") + " hidden that rule you out";
      el.append(s);
    }
    if (!total && !c.no) el.textContent = "";
  }

  function drawChips(byField) {
    const box = $("#chips");
    if (!meta) return;
    const names = meta.categories;
    const keys = Object.keys(names).filter((k) => byField[k] || profile.fields.includes(k));
    const existing = new Map([...box.children].map((b) => [b.dataset.k, b]));
    box.replaceChildren(...keys.map((k) => {
      const b = existing.get(k) || Object.assign(document.createElement("button"), { type: "button", className: "chip" });
      b.dataset.k = k;
      b.setAttribute("aria-pressed", String(profile.fields.includes(k)));
      b.replaceChildren(document.createTextNode(names[k]));
      const n = document.createElement("span"); n.className = "n"; n.textContent = num.format(byField[k] || 0);
      b.append(n);
      return b;
    }));
  }

  /* ---------------- Odometer: the number rolls to its new value ---------------- */
  let currentCount = null;
  function setCount(n) {
    const box = $("#count-digits");
    $("#count-sr").textContent = say(n, "internship", "internships");
    const text = num.format(n);
    if (currentCount === null || box.dataset.len !== text) {
      const prev = box.dataset.len || "";
      if (prev.length !== text.length || currentCount === null) {
        box.replaceChildren(...[...text].map((ch) => {
          if (ch === ",") { const s = document.createElement("span"); s.className = "sep"; s.textContent = ","; return s; }
          const d = document.createElement("span"); d.className = "digit";
          const strip = document.createElement("span"); strip.className = "digit-strip";
          for (let i = 0; i < 10; i++) { const x = document.createElement("span"); x.textContent = String(i); strip.append(x); }
          strip.style.setProperty("--n", "0");
          d.append(strip); return d;
        }));
        box.offsetWidth; // commit the starting position so the roll animates
      }
      const strips = box.querySelectorAll(".digit-strip");
      const digits = text.replace(/,/g, "");
      requestAnimationFrame(() => strips.forEach((s, i) => s.style.setProperty("--n", digits[i])));
      box.dataset.len = text;
    }
    currentCount = n;
  }

  /* ---------------- Detail sheet ---------------- */
  function openSheet(id, opener) {
    const r = byId.get(Number(id));
    if (!r) return;
    r._v = verdict(r, profile);
    lastOpener = opener || document.activeElement;
    const body = $("#sheet-body");
    body.replaceChildren(...detail(r));
    const sheet = $("#sheet");
    sheet.hidden = false;
    sheet.removeAttribute("aria-hidden");
    sheet.dataset.state = "open";
    document.documentElement.style.overflow = "hidden";
    $(".sheet-panel").scrollTop = 0;
    $(".sheet-panel").focus({ preventScroll: true });
    if (location.hash !== "#r-" + r.id) history.replaceState(null, "", "#r-" + r.id);
  }
  function closeSheet() {
    const sheet = $("#sheet");
    if (sheet.hidden || sheet.dataset.state === "closed") return;
    sheet.dataset.state = "closed";
    document.documentElement.style.overflow = "";
    history.replaceState(null, "", location.pathname + location.search);
    const done = () => { if (sheet.dataset.state === "closed") { sheet.hidden = true; sheet.setAttribute("aria-hidden", "true"); } };
    setTimeout(done, reduce.matches ? 170 : 260);
    if (lastOpener && document.contains(lastOpener)) lastOpener.focus({ preventScroll: true });
  }

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function quoteEl(text, cls) {
    const p = el("p", cls); const q = el("q"); const m = el("span", "mark", text); q.append(m); p.append(q); return p;
  }

  function detail(r) {
    const v = r._v, nodes = [];
    nodes.push(el("p", "d-company", r.c));
    const h = el("h2", "d-title", r.t); h.id = "sheet-title"; nodes.push(h);
    const m = el("p", "d-meta");
    m.append(el("span", null, r.l.length ? r.l.join(" · ") : (r.r ? "Remote" : "Location not listed")));
    if (r.r && !r.l.some((x) => /remote/i.test(x))) m.append(el("span", null, "Remote"));
    if (r.s.length) m.append(el("span", null, r.s.join(", ")));
    if (r.$) m.append(el("span", null, r.$));
    nodes.push(m);

    const box = el("section", "d-verdict"); box.setAttribute("aria-label", "Who can apply");
    box.append(pill(v));
    if (v.quote) box.append(quoteEl(v.quote, "d-quote"));
    box.append(el("p", "d-why", v.why));
    v.notes.forEach((n) => { if (n.q) box.append(quoteEl(n.q, "d-quote")); box.append(el("p", "d-why", n.t)); });
    nodes.push(box);

    const cta = el("p", "d-cta");
    const a = el("a", "button"); a.href = r.u; a.target = "_blank"; a.rel = "noopener noreferrer";
    let host = ""; try { host = new URL(r.u).hostname.replace(/^www\./, ""); } catch { /* keep blank */ }
    a.append(document.createTextNode("Open the posting"));
    a.insertAdjacentHTML("beforeend", '<svg class="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M5 11l6-6M6 4.6h5.4V10" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>');
    cta.append(a); nodes.push(cta);
    if (host) nodes.push(el("p", "d-host", "Opens " + host + " in a new tab. Apply there; we never apply for you."));

    const dl = el("dl", "d-facts");
    const fact = (k, val) => { if (!val) return; const d = el("div"); d.append(el("dt", null, k)); const dd = el("dd"); if (typeof val === "string") dd.textContent = val; else dd.append(val); d.append(dd); dl.append(d); };
    if (r.stale) fact("Availability", "Last seen on an earlier crawl. This board did not respond.");
    if (r.vc_firm) fact("Source type", "VC firm board");
    fact("Term", r.s.length ? r.s.join(", ") + (r.sb === "hint" ? " (from a community list)" : "") : "Not stated");
    fact("Posted", r.p ? whenText(r.p).replace(/^Posted /, "") : null);
    fact("First seen here", new Date(r.f.replace("Z", ":00Z")).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" }));
    fact("Field", meta && meta.categories[r.k]);
    fact("Pay", r.$ || null);
    fact("Found on", r.src.map((s) => s === "employer" ? "the employer’s own job board" : s).join(", "));
    if (r.ln) fact("Community list note", r.ln);
    nodes.push(dl);
    nodes.push(el("p", "d-note", "We read the posting automatically and quote the employer’s words. We can be wrong, and postings change. Always confirm on the employer’s page."));
    return nodes;
  }

  /* ---------------- Status line ---------------- */
  function drawStatus() {
    if (!meta) return;
    const stamp = new Date(meta.updated);
    const when = Number.isFinite(stamp.getTime()) ? stamp.toISOString().slice(0, 16).replace("T", " ") + " UTC" : "unavailable";
    const boards = meta.boards;
    const failed = Object.entries(meta.lists).filter(([, v]) => !v.ok).map(([name]) => name);
    $("#status-line").textContent = "Last crawl " + when + ". " + num.format(boards.ok) + " boards checked, " +
      num.format(boards.polled - boards.ok) + " failed. " +
      (meta.descriptions ? num.format(meta.descriptions.failed || 0) + " descriptions unavailable. " : "") +
      (meta.disabled?.SmartRecruiters ? "SmartRecruiters excluded by robots rules. " : "") +
      (failed.length ? "Unavailable sources include " + failed.join(", ") + "." : "");
  }

  /* ---------------- Profile controls ---------------- */
  function buildTerms() {
    const counts = {};
    roles.forEach((r) => r.s.forEach((t) => { counts[t] = (counts[t] || 0) + 1; }));
    const now = new Date();
    const over = (t) => { const [season, y] = t.split(" "); const end = { Spring: [+y, 5], Summer: [+y, 8], Fall: [+y, 12], Winter: [+y + 1, 3] }[season];
      return new Date(end[0], end[1], 1) <= now; };
    const terms = Object.keys(counts).filter((t) => counts[t] >= 5 && !over(t))
      .sort((a, b) => a.split(" ")[1] - b.split(" ")[1] || SEASONS[a.split(" ")[0]] - SEASONS[b.split(" ")[0]]);
    const sel = $("#term");
    sel.replaceChildren(new Option("any term", ""), new Option("winter & winterships", "winter"), ...terms.map((t) => new Option(t, t)));
    if (profile.term !== "winter" && (!profile.term || !terms.includes(profile.term))) {
      const busiest = terms.slice().sort((a, b) => counts[b] - counts[a])[0] || "";
      profile.term = saved.term === "" ? "" : busiest;
    }
    sel.value = profile.term;
  }

  function save() { const { q, ...rest } = profile; store.set(active ? PRESET : KEY, rest); }
  function update(animate = true) { shown = PAGE; save(); render(animate); }

  function syncProfile() {
    $("#preset").setAttribute("aria-pressed", String(active));
    $("#preset-note").textContent = active ? "VC first, then consulting. Select again to restore your choices." : "Bay Area or remote · saved on this device";
    for (const id of ["grad", "where", "term", "visa"]) $("#" + id).value = profile[id];
    document.querySelectorAll(".seg").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.show === profile.show)));
  }
  function wire() {
    $("#preset").addEventListener("click", () => {
      if (!meta) return;
      save();
      active = !active;
      store.set("oc.venture.active", active);
      const target = store.get(active ? PRESET : KEY);
      Object.assign(profile, target || { grad: "2030", where: "bay", fields: [], term: "", show: "fit" });
      syncProfile();
      update();
    });
    $("#grad").value = profile.grad;
    $("#where").value = profile.where;
    $("#visa").value = profile.visa;
    for (const id of ["grad", "term", "where", "visa"]) {
      $("#" + id).addEventListener("change", (e) => { profile[id] = e.target.value; update(true); });
    }
    $("#profile").addEventListener("submit", (e) => e.preventDefault());
    $("#chips").addEventListener("click", (e) => {
      const b = e.target.closest(".chip"); if (!b) return;
      const k = b.dataset.k;
      profile.fields = profile.fields.includes(k) ? profile.fields.filter((x) => x !== k) : [...profile.fields, k];
      update(true);
    });
    let t;
    $("#q").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { profile.q = e.target.value; update(false); }, 120); });
    document.querySelectorAll(".seg").forEach((b) => {
      b.setAttribute("aria-pressed", String(b.dataset.show === profile.show));
      b.addEventListener("click", () => {
        profile.show = b.dataset.show;
        document.querySelectorAll(".seg").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
        update(true);
      });
    });
    $("#more").addEventListener("click", more);
    if ("IntersectionObserver" in window) {
      new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting) && !$("#more").hidden && shown < 400) more(); }, { rootMargin: "600px" }).observe($("#more"));
    }
    $("#list").addEventListener("click", (e) => {
      const hit = e.target.closest(".row-hit"); if (!hit) return;
      openSheet(hit.closest(".row").dataset.id, hit);
    });
    $("#sheet").addEventListener("click", (e) => { if (e.target.closest("[data-close]")) closeSheet(); });
    document.addEventListener("keydown", (e) => {
      const sheet = $("#sheet");
      if (sheet.hidden || sheet.dataset.state === "closed") return;
      if (e.key === "Escape") { e.preventDefault(); closeSheet(); }
      if (e.key === "Tab") trap(e);
    });
    addEventListener("hashchange", fromHash);
  }
  function more() { shown += PAGE; drawList(filtered.slice(0, shown), true); }
  function trap(e) {
    const panel = $(".sheet-panel");
    const f = [...panel.querySelectorAll("a[href], button, [tabindex]:not([tabindex='-1'])")];
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && (document.activeElement === first || document.activeElement === panel)) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
  function fromHash() {
    const m = location.hash.match(/^#r-(\d+)$/);
    if (m) openSheet(m[1]); else closeSheet();
  }

  /* ---------------- Load ---------------- */
  async function load() {
    wire();
    try {
      const [mr, rr] = await Promise.all([fetch("data/meta.json", { cache: "no-cache" }), fetch("data/roles.json", { cache: "no-cache" })]);
      if (!mr.ok || !rr.ok) throw new Error("HTTP " + (mr.ok ? rr.status : mr.status));
      meta = await mr.json();
      roles = await rr.json();
    } catch (err) {
      $("#list").replaceChildren();
      $("#list").setAttribute("aria-busy", "false");
      const empty = $("#empty"); empty.hidden = false;
      empty.textContent = "The list didn’t load. Check your connection and refresh the page.";
      $("#status-line").textContent = "Couldn’t load the data.";
      return;
    }
    roles.forEach((r) => { r.l = r.l || []; r.s = r.s || []; r.src = r.src || []; byId.set(r.id, r); (r.aliases || []).forEach((id) => byId.set(id, r)); });
    buildTerms();
    syncProfile();
    drawStatus();
    render(false);
    fromHash();
    store.set("oc.seen", 1);
    setInterval(drawStatus, 60000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load); else load();
})();
