/* Family Photos, the part with no screen in it: the catalogue in memory, groups, edits, search.
   Runs in the page and in node (test_data.mjs). CONTRACT.md sections 8 and 9 describe what comes in. */
(function (root) {
  "use strict";
  const GUESSED = 1, VIDEO = 2, PLAYS = 4;
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
    "November", "December"];
  const WEEK = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  const SEASONS = ["Winter", "Spring", "Summer", "Fall"];
  const HOLIDAYS = ["New Year's", "Valentine's Day", "Easter", "Mother's Day", "Father's Day", "Fourth of July", "Halloween",
    "Thanksgiving", "Christmas"];
  const LITTLE = new Set(("a an the of in at on with and or for from to my our me show find all any photo photos picture pictures " +
    "pic pics image images").split(" "));

  const year = (it) => +it.when.slice(0, 4);
  const month = (it) => +it.when.slice(4, 6);
  const day = (it) => +it.when.slice(6, 8);
  const sure = (it) => !(it.flags & GUESSED);
  const season = (it) => SEASONS[Math.floor(month(it) % 12 / 3)];
  const weekday = (it) => sure(it) ? WEEK[new Date(year(it), month(it) - 1, day(it)).getDay()] : null;

  function easter(y) {
    const a = y % 19, b = Math.floor(y / 100), c = y % 100, h = (19 * a + b - (b >> 2) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30;
    const l = (32 + 2 * (b % 4) + 2 * (c >> 2) - h - c % 4) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
    return [Math.floor((h + l - 7 * m + 114) / 31), (h + l - 7 * m + 114) % 31 + 1];
  }
  const nth = (y, m, wd, n) => 1 + (wd - new Date(y, m - 1, 1).getDay() + 7) % 7 + 7 * (n - 1);
  function holiday(it) {
    if (!sure(it)) return null;
    const y = year(it), m = month(it), d = day(it);
    if (m === 12 && d >= 24 && d <= 26) return "Christmas";
    if (m === 12 && d === 31 || m === 1 && d === 1) return "New Year's";
    if (m === 2 && d === 14) return "Valentine's Day";
    if (m === 7 && d === 4) return "Fourth of July";
    if (m === 10 && d === 31) return "Halloween";
    if (m === 11 && d === nth(y, 11, 4, 4)) return "Thanksgiving";
    if (m === 5 && d === nth(y, 5, 0, 2)) return "Mother's Day";
    if (m === 6 && d === nth(y, 6, 0, 3)) return "Father's Day";
    const e = m === 3 || m === 4 ? easter(y) : null;
    return e && e[0] === m && e[1] === d ? "Easter" : null;
  }

  const plain = (s) => s.toLowerCase().replace(/['\u2019]/g, "").replace(/[^a-z0-9\u00c0-\uffff]+/g, " ").trim();
  const shapeOf = (it) => { const r = it.w / it.h; return r > 2 ? "Panorama" : r > 1.05 ? "Wide" : r < 0.95 ? "Tall" : "Square"; };
  const sizeOf = (it) => { const m = it.w * it.h / 1e6; return m >= 8 ? "Large, good for printing" : m >= 2 ? "Medium" : "Small"; };
  const blankEdits = () => ({ names: {}, same: {}, hidden: [], loved: [], turned: {}, apart: [],
    asked: [], check: [], later: [], seen: {} });  // the walk: who was asked, whose name is still to be confirmed, not sure, and pictures that find a person again

  function Library(d, saved) {
    const lib = { edits: Object.assign(blankEdits(), saved) };
    const all = lib.all = d.when.map((when, n) => ({
      n, when, id: d.id.substr(16 * n, 16), tone: d.tone.substr(6 * n, 6), flags: d.flags[n], w: d.w[n], h: d.h[n],
      folder: d.folders[d.folder[n]], name: d.name[n], camera: d.cameras[d.camera[n]], shelf: d.shelves[d.shelf[n]],
      copies: d.copies[n], seconds: d.seconds[n], kb: d.kb[n], gps: d.gps[n] || null, score: d.score ? d.score[n] : 0,
      albums: [], people: [], subjects: [], places: [], loved: false }));
    const byId = new Map(all.map((it) => [it.id, it]));
    const unpack = (steps) => { let at = 0; return steps.map((s) => (at += s)); };
    const mine = lib.mine = all.filter((it) => it.shelf === "library");
    // the same picture saved twice (an "ExportedAlbum", a small copy): show the better one, unless the list holds only the other
    mine.forEach((it) => { const t = d.twins && byId.get(d.twins[it.id]); it.twin = t && t.shelf === "library" ? t : null; if (it.twin) t.hasTwin = true; });
    // no date to trust: only the file's or the scanner's. They keep their place in every list, but no year, month or holiday claims them
    // (a second copy follows the better one, or it would bring the wrong year back)
    const NO_DATE = [["old", "Old photos"], ["unknown", "Date not known"]];
    const noDate = new Map(NO_DATE.flatMap(([k]) => ((d.undated || {})[k] || []).map((id) => [id, k])));
    all.forEach((it) => { it.undated = noDate.get((it.twin || it).id) || ""; if (it.undated) it.flags |= GUESSED; });
    const once = (items) => {
      if (!items.some((it) => it.twin)) return items;
      const best = new Map();  // of each family of copies: the best one, or the largest that is here
      for (const it of items) {
        const id = (it.twin || it).id, had = best.get(id);
        if (!had || had.twin && (!it.twin || it.w * it.h > had.w * had.h)) best.set(id, it);
      }
      return items.filter((it) => best.get((it.twin || it).id) === it);
    };

    function readGroups(kind) {
      const out = (d[kind] || []).map((g) => ({ kind, id: g.id, name: g.name || "",
        items: once(unpack(g.rows).map((n) => all[n]).filter((it) => it.shelf === "library")), best: (g.best || []).map((n) => all[n]) }));
      const kept = out.filter((g) => g.items.length);
      kept.forEach((g) => g.items.forEach((it) => it[kind].push(g)));
      return kept;
    }
    lib.albums = readGroups("albums");
    lib.subjects = readGroups("subjects");
    lib.places = readGroups("places");
    const seen = new Map((d.words || []).map((w) => [w.id, w.rows]));
    const visual = (w) => {
      const rows = seen.get(w);
      if (Array.isArray(rows)) seen.set(w, new Set(unpack(rows)));
      return seen.get(w);
    };
    // house listings and paperwork are kept too, but they never stand for a year and stay out of slideshows
    // (someone known standing in a kitchen is family; a flyer with a face on it is still a flyer)
    const inside = (id) => new Set(lib.subjects.filter((g) => g.id === id).flatMap((g) => g.items));
    const papers = inside("papers"), houses = inside("houses");
    lib.isWork = (it) => papers.has(it) || houses.has(it) && !it.people.length;
    // walls, tiles and the first page: never a paper, never a picture nobody has judged yet (a tax form was an album cover once)
    lib.fitForWall = (it) => !papers.has(it) && (it.loved || it.score >= 15);
    lib.isPicture = (it) => !(it.flags & VIDEO) && !lib.isWork(it);

    lib.holidays = HOLIDAYS.map((name) => ({ kind: "holidays", id: plain(name), name, items: [], best: [] }));
    mine.forEach((it) => {
      const h = holiday(it);
      it.holiday = h;
      if (h) lib.holidays[HOLIDAYS.indexOf(h)].items.push(it);
    });
    lib.holidays.forEach((g) => { g.items = once(g.items); });
    lib.holidays = lib.holidays.filter((g) => g.items.length);
    const perYear = new Map();
    mine.filter((it) => !it.undated).forEach((it) => perYear.has(year(it)) ? perYear.get(year(it)).push(it) : perYear.set(year(it), [it]));
    lib.years = [...perYear].map(([y, items]) => ({ kind: "year", id: String(y), name: String(y), items: once(items), best: [] }));

    lib.undated = NO_DATE.map(([id, name]) => ({ kind: "undated", id, name, items: once(mine.filter((it) => it.undated === id)), best: [] })).filter((g) => g.items.length);

    // ---- people: clusters from the computer + what the family said about them ----
    const clusters = new Map((d.people || []).map((p) => [p.id, p]));
    const given = (d.people || []).filter((p) => p.name).map((p) => p.id);
    const rootOf = lib.rootOf = (id) => {
      for (let k = 0; k < 50 && clusters.has(lib.edits.same[id]) && lib.edits.same[id] !== id; k++) id = lib.edits.same[id];
      return id;
    };
    // A new faces run may give a person another number. Every answer remembers a few pictures; they find the person again.
    const pair = (a, b) => [a, b].sort().join(" ");
    const spoken = (e) => new Set([...Object.keys(e.names), ...Object.keys(e.same), ...Object.values(e.same), ...e.hidden, ...e.check, ...e.later, ...e.apart.flatMap((x) => x.split(" "))]);
    const own = (id) => clusters.has(id) ? unpack(clusters.get(id).rows).map((n) => all[n]).filter((it) => it.shelf === "library") : [];
    function remember(e) {
      const busy = new Map();
      clusters.forEach((p, id) => own(id).forEach((it) => busy.set(it.id, (busy.get(it.id) || 0) + 1)));
      spoken(e).forEach((id) => {
        if (e.seen[id] || !clusters.has(id)) return;
        const mineHere = own(id), alone = mineHere.filter((it) => busy.get(it.id) === 1), from = alone.length > 2 ? alone : mineHere;
        const step = Math.max(1, from.length / 24);
        e.seen[id] = Array.from({ length: Math.min(24, from.length) }, (_, k) => from[Math.floor(k * step)].id);
      });
    }
    function adopt(e) {
      if (!clusters.size) return;
      const gone = [...new Set([...spoken(e), ...e.asked])].filter((id) => !clusters.has(id));
      const holds = new Map([...clusters.keys()].map((id) => [id, new Set(own(id).map((it) => it.id))]));
      gone.forEach((id) => {
        const want = e.seen[id] || [], joined = Object.keys(e.same).filter((k) => e.same[k] === id && clusters.has(k));
        const best = [...holds].map(([k, has]) => { const n = want.filter((x) => has.has(x)).length; return [n + n / (has.size + 1), k]; }).sort((a, b) => b[0] - a[0]);  // a tie goes to the one with the fewest other pictures
        const found = want.length && Math.floor(best[0][0]) * 2 > want.length && (!best[1] || best[0][0] > best[1][0]) ? best[0][1] : null;
        const to = found || joined[0];
        if (!to) return;
        e.apart = [...new Set(e.apart.map((x) => pair(...x.split(" ").map((y) => y === id ? to : y))))].filter((x) => new Set(x.split(" ")).size === 2);
        if (e.same[to] === id) delete e.same[to];
        joined.forEach((k) => { if (k !== to) e.same[k] = to; });
        if (e.names[to] || e.same[to] || e.hidden.includes(to)) return;  // it has an answer of its own
        if (e.names[id] !== undefined) e.names[to] = e.names[id];
        if (e.same[id] && e.same[id] !== to) e.same[to] = e.same[id];
        ["hidden", "check", "later"].forEach((k) => { if (e[k].includes(id)) e[k].push(to); });
        if (found) e.seen[to] = want;
        e.asked = e.asked.map((x) => x === id ? to : x);
      });
      e.asked = [...new Set(e.asked)].filter((id) => own(id).length);  // the way back only leads to people who are here
    }
    const guess = (id) => d.turns && d.turns[id] || 0;  // the computer's idea of upright; a person's Rotate wins, also back to 0
    function applyEdits() {
      const e = lib.edits, made = new Map();
      all.forEach((it) => {
        it.people = [];
        it.loved = false;
        it.words = null;
        it.turn = e.turned[it.id] ?? guess(it.id);
        const side = it.turn % 180 !== 0;
        it.w = side ? d.h[it.n] : d.w[it.n];
        it.h = side ? d.w[it.n] : d.h[it.n];
      });
      e.loved.forEach((id) => { const it = byId.get(id); if (it) it.loved = true; });
      clusters.forEach((p, id) => {
        const root = rootOf(id);
        if (!made.has(root)) made.set(root, { kind: "people", id: root, name: e.names[root] ?? e.names[e.same[root]] ?? null, given: "", rank: 0, rows: new Set(), parts: [], near: [], likely: [], best: [] });
        const g = made.get(root);
        g.parts.push(id);
        if (p.name && (id === root || !g.given)) { g.given = p.name; g.rank = given.indexOf(id) + 1; }
        unpack(p.rows).forEach((n) => { if (all[n].shelf === "library") g.rows.add(n); });
        g.near.push(...(p.near || []));
        g.likely.push(...(p.likely || []));
      });
      const groups = [...made.values()];
      groups.forEach((g) => {
        g.name = g.name ?? g.given;  // a typed name wins, also when it was emptied
        g.items = once([...g.rows].sort((a, b) => a - b).map((n) => all[n]));
        g.hidden = e.hidden.includes(g.id);
        g.near = [...new Set(g.near.map(rootOf))].filter((id) => id !== g.id);
        g.likely = [...new Set(g.likely.map(rootOf))].filter((id) => id !== g.id);
        delete g.rows;
      });
      const lead = (g) => g.name && g.rank || 1e9;  // people who were given a rank stand first
      const order = (a, b) => lead(a) - lead(b) || !!b.name - !!a.name || b.items.length - a.items.length;
      lib.people = groups.filter((g) => !g.hidden && g.items.length).sort(order);
      lib.hiddenPeople = groups.filter((g) => g.hidden && g.items.length).sort(order);
      lib.people.forEach((g) => g.items.forEach((it) => it.people.push(g)));
      lib.loved = once(mine.filter((it) => it.loved));
      cache.clear();
    }
    const cache = new Map();
    lib.change = (fn) => {  // every edit goes through here; returns the state before it, for Undo
      const before = JSON.parse(JSON.stringify(lib.edits));
      fn(lib.edits);
      remember(lib.edits);
      applyEdits();
      return before;
    };
    lib.learn = () => {  // names given before answers remembered pictures; true = there is something new to save
      const had = Object.keys(lib.edits.seen).length;
      remember(lib.edits);
      return Object.keys(lib.edits.seen).length > had;
    };
    lib.restore = (edits) => { lib.edits = Object.assign(blankEdits(), edits); applyEdits(); };

    // ---- the "Who is this?" walk: one person at a time ----
    const without = (list, id) => list.filter((x) => x !== id);
    const settled = (id) => { const e = lib.edits; return e.hidden.includes(rootOf(id)) || !!e.same[id] && rootOf(id) !== id || !!e.names[id] && !e.check.includes(id); };
    // Pairs a faces run thinks are one person (CONTRACT 9b). Only a question: what the family said, before or since, always wins.
    let hints = [], hintText = "", held = new Map();
    lib.takePairs = (d) => {  // true = there is something new. Never touches the answers, so it may arrive at any moment
      if (!d || !Array.isArray(d.suggest)) return false;
      const text = JSON.stringify(d);
      if (text === hintText) return false;
      hintText = text;
      held = new Map();
      hints = d.suggest.filter((x) => x && typeof x.id === "string" && typeof x.like === "string");
      return true;
    };
    lib.suggested = (skipped = new Set()) => {  // {id, like, name}: one question per person, best first
      const e = lib.edits, shown = new Map(lib.people.map((g) => [g.id, g])), taken = new Set(), out = [];
      const no = new Set(e.apart.map((x) => pair(...x.split(" ").map(rootOf))));
      const holds = (id, picture) => {
        const key = id + " " + picture;
        if (!held.has(key)) held.set(key, !picture || own(id).some((it) => it.id === picture));
        return held.get(key);
      };
      hints.forEach((x) => {
        let a = shown.get(rootOf(x.id)), b = shown.get(rootOf(x.like)), like = x.like;
        if (!a || !b || a === b || !holds(x.id, x.pics && x.pics[0]) || !holds(x.like, x.pics && x.pics[1])) return;
        if (x.name && x.name.toLowerCase() !== b.name.toLowerCase()) return;  // that name was changed since
        if (a.name && !b.name) { [a, b] = [b, a]; like = x.id; }
        if (a.name || settled(a.id) || b.name && !settled(b.id)) return;
        if (taken.has(a.id) || no.has(pair(a.id, b.id)) || skipped.has(pair(a.id, b.id))) return;
        taken.add(a.id);
        out.push({ id: a.id, like, name: b.name });
      });
      return out;
    };
    lib.pairOf = (a, b) => pair(rootOf(a), rootOf(b));
    lib.notThis = (id, like) => lib.change((e) => {
      const other = rootOf(like);
      if (rootOf(id) === other) delete e.same[id];
      if (rootOf(id) !== other) e.apart = without(e.apart, pair(id, other)).concat(pair(id, other));
      e.asked = without(e.asked, id).concat(id);
    });
    const agree = (e) => { e.apart = e.apart.filter((x) => { const [a, b] = x.split(" "); return rootOf(a) !== rootOf(b); }); };  // joined after all: the older no is gone
    lib.asking = (passed = new Set(), skipped) => {
      const quick = lib.suggested(skipped), has = new Set(quick.map((x) => x.id));
      const open = lib.people.filter((g) => !settled(g.id) && !passed.has(g.id) && !has.has(g.id)), e = lib.edits;
      const ask = (g) => ({ id: g.id, confirm: g.name });
      const now = open.filter((g) => !e.later.includes(g.id)), later = open.filter((g) => e.later.includes(g.id));
      const big = (a, b) => b.items.length - a.items.length;
      return [...now.filter((g) => g.name).map(ask), ...quick.map((x) => ({ id: x.id, confirm: x.name, like: x.like })),
        ...[...now.filter((g) => !g.name).sort(big), ...later.sort(big)].map(ask)];
    };
    lib.offers = (id, text) => {  // names in use that fit what is typed; half = it could be the start of one of them
      const t = text.trim().toLowerCase(), known = lib.people.filter((g) => g.name && g.id !== rootOf(id));
      const fits = (g) => { const w = g.name.toLowerCase().split(/\s+/); return w.some((x, k) => w.slice(k).join(" ").startsWith(t)); };
      const hits = t ? known.filter(fits) : known, exact = t && hits.find((g) => g.name.toLowerCase() === t) || null;
      return { hits: exact ? [exact, ...hits.filter((g) => g !== exact)] : hits, exact, half: !!t && !exact && hits.length > 0 };
    };
    lib.lastAsked = () => lib.edits.asked[lib.edits.asked.length - 1];
    lib.said = (id) => {  // the answer given, for the way back
      const e = lib.edits, g = lib.group("person-" + id);
      return e.hidden.includes(rootOf(id)) ? { hide: true } : settled(id) ? { name: g ? g.name : "" } : e.later.includes(id) ? { later: true } : {};
    };
    lib.one = (id) => { const g = lib.group("person-" + id); return g && g.id === id && g.parts.length === 1 ? g : { kind: "people", id, name: g ? g.name : "", items: once(own(id)), best: [] }; };
    lib.progress = () => {
      const ids = [...clusters.keys()].filter((id) => own(id).length), size = (gs) => gs.reduce((n, g) => n + g.items.length, 0);
      const faces = size(lib.people);
      return { done: ids.filter(settled).length, of: ids.length, faces: faces ? Math.floor(100 * size(lib.people.filter((g) => g.name)) / faces) : 0 };
    };
    lib.answer = (id, a) => lib.change((e) => {
      const was = (lib.people.find((g) => g.id === id) || {}).name || "", unsure = !!was && !settled(id);
      const words = a.yes ? was : (a.name || "").trim(), like = words.toLowerCase();
      const other = !a.yes && words && lib.people.find((g) => g.id !== id && rootOf(g.id) !== id && g.name.toLowerCase() === like);
      const last = a.same && rootOf(a.same);
      delete e.names[id];
      delete e.same[id];
      ["hidden", "check", "later"].forEach((k) => { e[k] = without(e[k], id); });
      if (a.hide) e.hidden.push(id);
      else if (a.later) { e.later.push(id); if (a.no) e.names[id] = ""; }
      else if (last && last !== id) e.same[id] = last;
      else if (other && unsure && !settled(other.id)) {  // the computer had two of them the wrong way round
        e.names[id] = other.name;
        e.names[other.id] = was;
        e.check = without(e.check, other.id).concat(other.id);
      } else if (other) e.same[id] = other.id;
      else if (words) e.names[id] = words;
      agree(e);
      e.asked = without(e.asked, id).concat(id);
    });
    // a few pictures of one person, spread over the years, those with the fewest other people first
    lib.sample = (g, most) => {
      const fit = (it) => it && lib.isPicture(it) && lib.fitForWall(it);
      const chosen = (clusters.get(g.id)?.walk || []).map((id) => byId.get(id)).filter(fit);
      if (chosen.length) return chosen.slice(0, most);
      const pool = g.items.filter(fit), out = [], n = Math.min(most, pool.length);
      const clear = (it) => it.score - 25 * Math.max(0, it.people.length - 1) - (Math.max(it.w, it.h) < 500 ? 30 : 0);
      for (let k = 0; k < n; k++) out.push(pool.slice(Math.floor(k * pool.length / n), Math.floor((k + 1) * pool.length / n)).reduce((a, b) => clear(b) > clear(a) ? b : a));
      return out;
    };
    lib.setName = (id, name) => lib.change((e) => { if (name.trim()) e.names[id] = name.trim(); else if (clusters.has(id) && lib.group("person-" + id)?.given) e.names[id] = ""; else delete e.names[id]; });
    lib.join = (into, others) => lib.change((e) => {
      others.map(rootOf).filter((o) => o !== into).forEach((o) => {
        if (!e.names[into] && e.names[o]) e.names[into] = e.names[o];
        delete e.names[o];
        e.same[o] = into;
      });
      agree(e);
    });
    // the People wall: each face followed by the ones that look like the same person, unless they said no or gave them two names
    lib.lookalikes = () => {
      const done = new Set(), out = [];
      lib.people.forEach((g) => {
        if (done.has(g.id)) return;
        const row = [g];
        g.likely.forEach((id) => {
          const p = lib.people.find((x) => x.id === id), name = (row.find((x) => x.name) || {}).name;
          if (!p || done.has(id) || p.name && name && p.name !== name) return;
          if (!row.some((x) => lib.edits.apart.includes(pair(x.id, id)))) row.push(p);
        });
        row.forEach((x) => done.add(x.id));
        out.push(row);
      });
      return out;
    };
    lib.notSame = (ids) => lib.change((e) => ids.forEach((a, n) => ids.slice(n + 1).forEach((b) => { if (!e.apart.includes(pair(a, b))) e.apart.push(pair(a, b)); })));
    lib.hide = (id, yes) => lib.change((e) => { e.hidden = e.hidden.filter((x) => x !== id).concat(yes ? [id] : []); });
    lib.love = (id, yes) => lib.change((e) => { e.loved = e.loved.filter((x) => x !== id).concat(yes ? [id] : []); });

    lib.turn = (id) => lib.change((e) => { const t = ((e.turned[id] ?? guess(id)) + 90) % 360; if (t !== guess(id)) e.turned[id] = t; else delete e.turned[id]; });
    lib.byId = byId;

    // ---- a page of pictures, by its address ----
    const KINDS = { person: "people", subject: "subjects", place: "places", album: "albums", holiday: "holidays", year: "years", undated: "undated" };
    lib.group = (key) => {
      const cut = key.indexOf("-"), kind = KINDS[key.slice(0, cut)], id = key.slice(cut + 1);
      if (!kind) return null;
      const want = kind === "people" ? rootOf(id) : id;
      return lib[kind].find((g) => g.id === want) || (kind === "people" && lib.hiddenPeople.find((g) => g.id === want)) || null;
    };
    lib.keyOf = (g) => Object.keys(KINDS).find((k) => KINDS[k] === (g.kind === "year" ? "years" : g.kind)) + "-" + g.id;
    lib.pick = (key) => {
      if (cache.has(key)) return cache.get(key);
      const cut = key.indexOf("-"), kind = key.slice(0, cut), rest = key.slice(cut + 1), g = lib.group(key);
      const items = g ? g.items : kind === "day" ? mine.filter((it) => sure(it) && lib.isPicture(it) && it.when.slice(4, 8) === rest)
        : kind === "date" ? mine.filter((it) => !it.undated && it.when.slice(0, 8) === rest)
        : kind === "videos" ? (rest === "all" ? mine : (lib.group("person-" + rest) || { items: [] }).items).filter((it) => it.flags & VIDEO) : kind === "loved" ? lib.loved
        : kind === "other" ? all.filter((it) => it.shelf === rest) : [];
      const shown = once(items);
      cache.set(key, shown);
      return shown;
    };

    // ---- a file name a person can read, for a copy on the Desktop: when, then who, or the album, or where. Never a guess of the computer ----
    lib.deskName = (it) => {
      const who = it.people.map((g) => g.name).filter(Boolean), what = [...it.albums, ...it.places][0];
      const date = it.undated ? (it.undated === "old" ? "Old photo" : "No date") : sure(it) ? `${MONTHS[month(it) - 1]} ${day(it)}, ${year(it)}` : `Around ${MONTHS[month(it) - 1]} ${year(it)}`;
      const tail = who.length > 2 ? `${who[0]}, ${who[1]} and others` : who.length ? who.join(" and ") : what ? what.name : "";
      return (date + (tail ? " - " + tail : "")).replace(/[\u0000-\u001f]+/g, " ").replace(/[\/\\:]/g, "-").slice(0, 120).trim();
    };

    // ---- without a date, who is in it is the order: each picture once, with its most pictured named person; one or two of somebody go together ----
    lib.byPerson = (items, few = 3) => {
      const named = lib.people.filter((g) => g.name).sort((a, b) => b.items.length - a.items.length), rank = new Map(named.map((g, k) => [g, k])), rows = new Map();
      const put = (name, order, it) => { if (!rows.has(order)) rows.set(order, { name, order, items: [] }); rows.get(order).items.push(it); };
      for (const it of items) {
        const k = Math.min(...it.people.map((g) => rank.has(g) ? rank.get(g) : Infinity));
        if (k < Infinity) put(named[k].name, k, it); else if (it.people.length) put("Not named yet", 1e6, it); else put("Everything else", 1e6 + 1, it);
      }
      const out = [...rows.values()].sort((a, b) => a.order - b.order), small = out.filter((g) => g.order < 1e6 && g.items.length < few);
      const rest = small.length > 1 ? out.filter((g) => !small.includes(g)) : out;
      if (small.length > 1) rest.splice(rest.filter((g) => g.order < 1e6).length, 0, { name: "Other people you named", items: small.flatMap((g) => g.items) });
      return rest.map(({ name, items }) => ({ name, items }));
    };

    // ---- which pictures stand for a group: good ones, and family before scenery ----
    // (a camera's name vouches for a middling picture against a logo; one scored 90 needs no one to vouch for it)
    const cutsFace = (it) => { const f = d.focus && d.focus[it.id]; return !!f && !it.turn && (f[1] - f[0]) / 100 > it.w / it.h / 1.6; };  // faces taller than a tile
    const worth = (it) => (cutsFace(it) ? -20 : 0) + it.score + (it.camera || it.score >= 90 ? 25 : 0) - (Math.max(it.w, it.h) < 500 ? 30 : 0) + (it.people.length && it.people.length < 7 ? 35 : 0) + (it.loved ? 60 : 0);
    lib.skim = (g, most) => {
      const fit = g.items.filter(lib.fitForWall), family = fit.filter(lib.isPicture);  // may leave nothing: then the tile stays plain
      let pool = g.best.filter((it) => lib.fitForWall(it) && lib.isPicture(it));
      if (pool.length < Math.min(4, g.items.length)) pool = family;
      if (!pool.length) pool = fit.filter((it) => !(it.flags & VIDEO));
      if (!pool.length) pool = fit;
      if (g.best.length && pool.length <= most) return pool.slice(0, most);
      const out = [];
      for (let k = 0, n = Math.min(most, pool.length); k < n; k++) {  // spread over time, the best of each stretch
        const from = Math.floor(k * pool.length / n), to = Math.max(from + 1, Math.floor((k + 1) * pool.length / n));
        let top = pool[from + ((to - from) >> 1)];
        for (let j = from; j < to; j++) if (worth(pool[j]) > worth(top)) top = pool[j];
        out.push(top);
      }
      return out;
    };
    // where to cut a picture that is taller than its tile: around the faces (focus = top and bottom of them, percent of the height)
    lib.crop = (it, tile) => {
      const f = d.focus && d.focus[it.id], part = it.w / it.h / tile;  // part = how much of the height the tile shows
      if (!f || it.turn || part >= 1) return null;
      const top = f[0] / 100, bottom = f[1] / 100, spare = part - (bottom - top);
      const air = spare > 0 ? Math.min(0.04, spare / 2) : 0.04;  // the margin gives way before a face does
      let from = (top + bottom) / 2 - part * 0.45;
      from = Math.min(Math.max(from, bottom + air - part), top - air);  // every face inside; if they do not fit, start at the top one
      return Math.round(100 * Math.min(Math.max(from, 0), 1 - part) / (1 - part));
    };
    // a folder can be all work: house listings, say, with nobody in them. Faces tell the family folders apart, the word "house" does not
    lib.isFamily = (g) => {
      const n = g.items.filter((it) => it.people.length || d.focus && d.focus[it.id]).length;
      return n >= 8 || n >= 1 && n / g.items.length >= 0.15;
    };
    lib.albumsOnce = () => { const seen = new Set(); return lib.albums.filter((g) => { const k = g.items.map((it) => it.id).join(); return !seen.has(k) && seen.add(k); }); };
    lib.cover = (g) => {
      const s = lib.skim(g, 18);
      if (!s.length) return null;
      if (g.best.length) return s.slice(0, 6).reduce((a, b) => worth(b) > worth(a) ? b : a);  // all six fit the subject: take the one worth looking at
      return s.reduce((a, b) => worth(b) > worth(a) ? b : a, s[s.length >> 1]);
    };

    // ---- today, through the years ----
    lib.today = (now) => {
      for (const reach of [0, 1, 2, 3, 5, 8, 15]) {
        const keys = new Set();
        for (let k = -reach; k <= reach; k++) {
          const t = new Date(now.getFullYear(), now.getMonth(), now.getDate() + k);
          keys.add(String(t.getMonth() + 1).padStart(2, "0") + String(t.getDate()).padStart(2, "0"));
        }
        const items = mine.filter((it) => sure(it) && lib.isPicture(it) && year(it) < now.getFullYear() && keys.has(it.when.slice(4, 8)));
        if (items.some(lib.fitForWall)) {
          const years = new Map();
          items.filter(lib.fitForWall).forEach((it) => years.has(year(it)) ? years.get(year(it)).push(it) : years.set(year(it), [it]));
          const wide = (it) => worth(it) + (it.w > it.h * 1.15 ? 200 : 0) + (it.w >= 1600 ? 100 : 0) - (it.turn ? 400 : 0);
          return { exact: reach === 0, items,
            years: [...years].map(([y, its]) => ({ year: y, n: its.length, item: its.reduce((a, b) => wide(b) > wide(a) ? b : a) })) };
        }
      }
      return null;
    };

    // ---- search ----
    const ids = (kind) => (it) => it[kind].map((g) => g.id);
    const nameIn = (kind) => (v) => { const g = lib[kind].find((x) => x.id === v); return g ? g.name || "Someone without a name" : ""; };
    const group = (id, label, kind) => ({ id, label, get: ids(kind), name: nameIn(kind), big: true });
    const datedYear = (it) => it.undated ? null : year(it);
    lib.facets = [
      group("who", "Anyone", "people"), group("who2", "And also", "people"), group("what", "Anything", "subjects"),
      group("where", "Anywhere", "places"),
      { id: "from", label: "From any year", get: datedYear, low: true, name: (v) => "From " + v },
      { id: "to", label: "To any year", get: datedYear, high: true, name: (v) => "To " + v },
      { id: "month", label: "Any month", get: (it) => it.undated ? null : month(it), name: (v) => MONTHS[v - 1] },
      { id: "season", label: "Any season", get: (it) => it.undated ? null : season(it), order: SEASONS },
      { id: "holiday", label: "Any holiday", get: (it) => it.holiday, order: HOLIDAYS },
      { id: "week", label: "Any day of the week", get: weekday, order: WEEK },
      group("album", "Any album", "albums"),
      { id: "camera", label: "Any camera", get: (it) => it.camera || null, big: true },
      { id: "kind", label: "Photos and videos", get: (it) => it.flags & VIDEO ? "Videos" : "Photos" },
      { id: "shape", label: "Any shape", get: shapeOf },
      { id: "size", label: "Any size", get: sizeOf },
      { id: "loved", label: "Favorites and the rest", get: (it) => it.loved ? "Favorites" : "Not a favorite" },
      { id: "date", label: "Sure or unsure date", get: (it) => sure(it) ? "Date from the camera" : it.undated ? "No date" : "Date is a guess" },
      { id: "copies", label: "Any number of copies", get: (it) => it.copies > 1 ? "Had more than one copy" : "Only one copy" }
    ];
    function wordsOf(it) {
      if (!it.words) {
        it.words = " " + plain([it.folder, it.name, it.camera, ...it.undated ? ["no date", it.undated === "old" ? "old photo scan" : ""] : [MONTHS[month(it) - 1], year(it), season(it), season(it) === "Fall" ? "autumn" : ""],
          weekday(it) || "", it.holiday || "", it.flags & VIDEO ? "video movie" : "", it.loved ? "favorite" : "",
          ...["people", "subjects", "places", "albums"].flatMap((k) => it[k].map((g) => g.name))].join(" "));
      }
      return it.words;
    }
    /* "grandma beach july 4 2012" -> a list of tests, all of which must pass */
    function readText(text) {
      let words = plain(text).split(" ").filter(Boolean);
      const tests = [], useful = words.filter((w) => !LITTLE.has(w));
      if (useful.length) words = useful;
      for (let k = 0; k < words.length; k++) {
        const m = words[k].length > 2 ? MONTHS.findIndex((x) => x.toLowerCase().startsWith(words[k])) : -1;
        const dd = /^(\d{1,2})(st|nd|rd|th)?$/.exec(words[k + 1] || "");
        if (m >= 0 && dd && +dd[1] >= 1 && +dd[1] <= 31) {
          tests.push((it) => sure(it) && month(it) === m + 1 && day(it) === +dd[1]);
          k++;
          continue;
        }
        let took = 1, look = null;
        for (let n = Math.min(3, words.length - k); n >= 1 && !look; n--) {
          const phrase = words.slice(k, k + n).join(" ");
          look = [phrase, phrase.replace(/s$/, ""), phrase.replace(/es$/, ""), phrase.replace(/ies$/, "y"), phrase + "s"]
            .map(visual).find(Boolean) || null;
          if (look) took = n;
        }
        const part = words.slice(k, k + took).map((w) => " " + w);
        tests.push((it) => (look && look.has(it.n)) || part.every((w) => wordsOf(it).includes(w)));
        k += took - 1;
      }
      return tests;
    }
    lib.search = (q) => {
      const tests = readText(q.text || ""), on = lib.facets.filter((f) => q[f.id]), items = [], tally = {}, counted = new Set();
      lib.facets.forEach((f) => { tally[f.id] = {}; });
      const passes = (f, it) => {
        const v = f.get(it), want = q[f.id];
        return f.low || f.high ? v !== null && (f.low ? v >= +want : v <= +want) : Array.isArray(v) ? v.includes(want) : String(v) === want;
      };
      for (const it of mine) {
        if (!tests.every((t) => t(it))) continue;
        let missed = null, misses = 0;
        for (const f of on) if (!passes(f, it)) { missed = f; if (++misses > 1) break; }
        if (misses > 1) continue;
        if (!misses) items.push(it);
        for (const f of missed ? [missed] : lib.facets)
          for (const v of [].concat(f.get(it))) if (v != null) {
            const pair = it.twin || it.hasTwin ? `${f.id}|${v}|${(it.twin || it).id}` : "";
            if (pair && counted.has(pair)) continue;
            if (pair) counted.add(pair);
            tally[f.id][v] = (tally[f.id][v] || 0) + 1;
          }
      }
      return { items: once(items), tally };
    };
    lib.choices = (f, tally) => {
      const vs = Object.keys(tally);
      if (f.order) return f.order.filter((v) => tally[v]);
      if (f.big) return vs.sort((a, b) => tally[b] - tally[a]);
      return vs.sort((a, b) => isNaN(a) ? (a < b ? -1 : 1) : a - b);
    };
    lib.suggest = (text, most) => {
      const t = plain(text);
      if (!t) return [];
      const hits = [];
      [lib.people, lib.holidays, lib.subjects, lib.places, lib.years, lib.albums].forEach((gs, rank) => gs.forEach((g) => {
        const name = " " + plain(g.name);
        if (g.name && name.includes(" " + t)) hits.push({ g, sort: (name.startsWith(" " + t) ? 0 : 10) + rank });
      }));
      return hits.sort((a, b) => a.sort - b.sort || b.g.items.length - a.g.items.length).slice(0, most).map((h) => h.g);
    };
    // "ida 2012" -> Ida in 2012, "ida" -> the videos of Ida: only offered when there is something behind it
    lib.quick = (text) => {
      const words = plain(text).split(" ").filter(Boolean), y = words.find((w) => /^(19|20)\d\d$/.test(w)), t = words.filter((w) => w !== y).join(" ");
      if (!t) return [];
      const called = (part) => lib.people.filter((g) => g.name && (" " + plain(g.name)).includes(" " + part)), known = called(t).slice(0, 3);
      if (!known.length && !y) {
        const w = t.split(" ").filter((x) => x !== "and");
        for (let k = 1; k < w.length; k++) {
          const a = called(w.slice(0, k).join(" "))[0], b = called(w.slice(k).join(" ")).find((g) => g !== a);
          const n = a && b ? once(a.items.filter((it) => it.people.includes(b))).length : 0;
          if (n) return [{ who: a.id, key: lib.writeQuery({ who: a.id, who2: b.id }), name: `${a.name} and ${b.name} together`, n }];
        }
      }
      return known.map((g) => {
        const n = y ? once(g.items.filter((it) => !it.undated && year(it) === +y)).length : lib.pick("videos-" + g.id).length;
        return y ? { who: g.id, key: lib.writeQuery({ who: g.id, from: y, to: y }), name: `${g.name} in ${y}`, n } : { who: g.id, key: "videos-" + g.id, name: "Videos of " + g.name, n };
      }).filter((x) => x.n);
    };
    lib.readQuery = (key) => {
      const q = { text: "" };
      key.slice(5).split("&").forEach((part) => { const eq = part.indexOf("="); if (eq > 0) q[part.slice(0, eq)] = decodeURIComponent(part.slice(eq + 1)); });
      return q;
    };
    lib.writeQuery = (q) => "find-" + Object.keys(q).filter((k) => q[k]).map((k) => k + "=" + encodeURIComponent(q[k])).join("&");
    adopt(lib.edits);
    applyEdits();
    return lib;
  }
  root.FPData = { Library, GUESSED, VIDEO, PLAYS, MONTHS, year, month, day, sure, weekday, holiday, easter };
})(typeof globalThis !== "undefined" ? globalThis : window);
