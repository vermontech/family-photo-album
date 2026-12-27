/* Family Photos, the screens. Runs from disk, no server: data arrives through <script> tags (CONTRACT.md 7 and 8). */
const FP = (function () {
  "use strict";
  const { VIDEO, PLAYS, MONTHS, Library } = FPData;
  const $ = (id) => document.getElementById(id);
  const page = $("page"), viewer = $("viewer"), panel = $("panel"), toast = $("toast"), topBar = $("top");
  const OTHER = {
    bin: ["From the recycle bin", "Pictures that were thrown away on the old computer but were still there."],
    originals: ["Before editing", "The untouched versions Windows kept when a photo was edited."],
    small: ["Very small pictures", "Icons, web pictures and tiny copies."]
  };
  const WALLS = [["years", "Years"], ["people", "People"], ["holidays", "Holidays"], ["subjects", "Things"], ["places", "Places"], ["albums", "Albums"]];
  const SIZES = [150, 230, 340, 480];
  let home = null, lib = null, grid = null, shown = null, scrollAt = {}, heroTimer = 0;

  // -------- small helpers --------
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const num = (n) => n.toLocaleString("en-US");
  const count = (n, one, many) => num(n) + " " + (n === 1 ? one : many || one + "s");
  const pic = (it, size) => `app/${size}/${it.id.slice(0, 2)}/${it.id}.jpg`;
  /* the sharp picture, or the small one while the sharp one is still on its way; null when neither is here */
  function fetchPicture(it) {
    const get = (size) => { const img = new Image(); img.src = pic(it, size); if (it.turn) img.style.rotate = it.turn + "deg"; return img.decode().then(() => img); };
    return get("p").catch(() => get("t")).catch(() => null);
  }
  const turned = (it) => it.turn ? ` class="r${it.turn}"` : "";
  const clock = (s) => Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
  const on = (el, sel, ev, fn) => el.querySelectorAll(sel).forEach((x) => x.addEventListener(ev, (e) => fn(e, x)));
  function originals(it) {
    const tail = [...it.folder.split("/"), it.name].map(encodeURIComponent).join("/");
    return home.originals.map((o) => (o[0] === "/" ? "file://" + encodeURI(o) : o) + "/" + tail);
  }
  function longDate(it) {
    if (it.undated) return it.undated === "old" ? "Old photo, no date" : "Date not known";
    const y = FPData.year(it), m = MONTHS[FPData.month(it) - 1];
    return FPData.sure(it) ? `${m} ${FPData.day(it)}, ${y}` : `Around ${m} ${y}`;
  }
  const stored = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } };

  // -------- the Mac app around this page, when there is one --------
  const host = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.familyPhotos;
  const LOOKING = !!window.FP_VIEW_ONLY;  // the page for relatives: names show, nothing can be answered
  const ask = (what) => host && host.postMessage(what);
  function save() {
    if (host) ask({ do: "save", edits: JSON.stringify(lib.edits, null, 1) });
    else stored("edits", JSON.stringify(lib.edits));
  }
  function readEdits() {
    try { return window.FP_EDITS || JSON.parse(stored("edits") || "null") || {}; } catch (e) { return {}; }
  }
  // -------- copies on the Desktop: the Mac app copies, this page only says which files and under what name --------
  const path = (u) => decodeURIComponent(new URL(u, location.href).pathname);
  const deskItem = (it) => it.flags & VIDEO ? { name: lib.deskName(it), paths: originals(it).map(path), ready: path(`app/v/${it.id.slice(0, 2)}/${it.id}.mp4`) }
    : { name: lib.deskName(it), paths: [...originals(it), pic(it, "p")].map(path) };
  const canDesk = !!(host && window.FP_APP && window.FP_APP.desktop);  // the page can be newer than the app around it
  let saving = 0;
  function toDesktop(its, folder) {
    if (!host || !its.length) return;
    if (!canDesk) {  // an older app copies one file and gives its own answer
      const d = deskItem(its[0]);
      return ask({ do: "copy", paths: [...d.paths, d.ready].filter(Boolean), name: d.name + (/\.[^.]+$/.exec(its[0].name) || [".mp4"])[0].toLowerCase() });
    }
    saving++;
    if ($("deskKey")) footer();
    ask({ do: "desktop", items: its.map(deskItem), ...folder ? { folder } : {} });
  }
  function saved(r) {
    saving = Math.max(0, saving - 1);
    if ($("deskKey")) footer();
    const gone = r.missing ? (r.missing === 1 ? "One is" : `${r.missing} are`) + " still on the way to this computer." : "";
    if (r.trouble) return tell(r.trouble, null, "", 15000);
    if (!r.saved) return tell("That file is still on its way to this computer. Try again in a little while.");
    tell(`Saved to your Desktop: ${r.name}` + (gone ? `. ${gone}` : ""), () => ask({ do: "reveal", paths: [r.path] }), "Show it", 15000);
  }

  let toastTimer = 0;
  function tell(words, undo, button, stay) {
    toast.innerHTML = `<span>${esc(words)}</span>` + (undo ? `<button class="key">${button || "Undo"}</button>` : "");
    toast.hidden = false;
    if (undo) toast.querySelector("button").onclick = () => { toast.hidden = true; undo(); };
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, stay || (undo ? 9000 : 4000));
  }
  function changed(words, before) {
    save();
    drawTop();
    tell(words, () => { lib.restore(before); save(); redraw(); });
  }
  function redraw() { shown = null; drawTop(); go(); }

  // -------- the bar across the top --------
  function drawTop() {
    const links = WALLS.filter(([k]) => lib[k].length).map(([k, w]) => [k, w]);
    if (lib.mine.some((it) => it.flags & VIDEO)) links.push(["videos-all", "Videos"]);
    links.push(["loved-all", "Favorites"]);
    if (!$("askText")) {
      topBar.innerHTML = `<a class="mark" href="#/">Family Photos</a><nav></nav>
        <form id="ask"><input id="askText" type="search" autocomplete="off" spellcheck="false" placeholder="Search your photos" aria-label="Search your photos">
        <div id="hints" hidden></div></form>`;
      const box = $("askText");
      box.oninput = () => { if (isFind()) { const q = lib.readQuery(shown); q.text = box.value; laterFind(q); } hint(); };
      box.onfocus = hint;
      box.onblur = () => setTimeout(() => { $("hints").hidden = true; }, 180);
      box.onkeydown = (e) => {
        const all = [...$("hints").querySelectorAll("a")], at = all.findIndex((a) => a.classList.contains("on"));
        if ((e.key === "ArrowDown" || e.key === "ArrowUp") && all.length) {
          e.preventDefault();
          all.forEach((a) => a.classList.remove("on"));
          const to = at + (e.key === "ArrowDown" ? 1 : -1);
          if (all[to]) all[to].classList.add("on");
        } else if (e.key === "Escape") box.blur();
        e.stopPropagation();
      };
      $("ask").onsubmit = (e) => {
        e.preventDefault();
        const picked = $("hints").querySelector("a.on");
        location.hash = picked ? picked.getAttribute("href") : "#/" + lib.writeQuery(Object.assign(isFind() ? lib.readQuery(shown) : {}, { text: box.value.trim() }));
        box.blur();
      };
    }
    topBar.querySelector("nav").innerHTML = links.map(([k, w]) => `<a href="#/${k}" data-k="${k}">${w}</a>`).join("") +
      (home.newer ? '<button class="key" id="newKey">Show what is new</button>' : '<a href="#/find-" data-k="find-">More ways to search</a>');  // one place for both: a narrow window has no room for two
    if ($("newKey")) $("newKey").onclick = () => location.reload();
    topBar.hidden = false;
    markTop();
  }
  const isFind = () => !!shown && shown.startsWith("find-");
  function markTop() {
    const key = shown || "", kind = { person: "people", subject: "subjects", place: "places", album: "albums", holiday: "holidays", year: "years", undated: "years" }[key.split("-")[0]];
    topBar.querySelectorAll("nav a").forEach((a) => {
      const k = a.dataset.k;
      a.classList.toggle("on", k === key || k === kind || k === "find-" && isFind());
    });
    if (document.activeElement !== $("askText")) $("askText").value = isFind() ? lib.readQuery(shown).text : "";
  }
  function hint() {
    const text = $("askText").value, hits = lib.suggest(text, 7), quick = lib.quick(text), el = $("hints");
    const what = { people: "Person", subjects: "Thing", places: "Place", albums: "Album", holidays: "Holiday", year: "Year" };
    el.innerHTML = hits.map((g) => `<a href="#/${lib.keyOf(g)}">${face(g, "tiny")}<span>${esc(g.name)}<small>${what[g.kind]}, ${count(g.items.length, "picture")}</small></span></a>`).join("") + quick.map((x) => `<a href="#/${esc(x.key)}">${face(lib.group("person-" + x.who), "tiny")}<span>${esc(x.name)}<small>${count(x.n, x.key.startsWith("videos-") ? "video" : "picture")}</small></span></a>`).join("");
    el.hidden = !hits.length && !quick.length;
  }

  // -------- tiles --------
  function face(g, cls) {
    const c = lib.cover(g) || { id: "", tone: "2b3c49" };
    if (!c.id && g.kind !== "people") return `<span class="square plain ${cls || ""}">${plainMark(g)}</span>`;
    if (g.kind === "people") return `<span class="face ${cls || ""}"><img src="app/f/${g.id}.jpg" data-face alt="" decoding="async"></span>`;
    return `<span class="square ${cls || ""}" style="background:#${c.tone}"><img src="${pic(c, "t")}"${turned(c)}${cutStyle(c, 1)} alt="" decoding="async"></span>`;
  }
  // no face file yet: a plain head, never the whole group photo, which would not say who it is
  document.addEventListener("error", (e) => {
    const t = e.target;
    if (t.tagName === "IMG" && "face" in t.dataset) { t.parentNode.classList.add("plain"); t.outerHTML = HEAD; }
  }, true);
  const SHEET = '<svg viewBox="0 0 60 76" aria-hidden="true"><path d="M8 4h30l14 14v54H8zM38 4v14h14M18 34h24M18 46h24M18 58h15" fill="none" stroke="currentColor" stroke-width="3"/></svg>';
  const HEAD = '<svg viewBox="0 0 60 60" aria-hidden="true"><circle cx="30" cy="22" r="11" fill="currentColor"/><path d="M8 58c2-15 11-21 22-21s20 6 22 21z" fill="currentColor"/></svg>';
  const FOLDER = '<svg viewBox="0 0 76 60" aria-hidden="true"><path d="M4 54V8h24l7 8h37v38z" fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"/></svg>';
  const plainMark = (g) => g.id === "papers" ? SHEET : FOLDER;
  const cut = (it, shape) => { const y = lib.crop(it, shape); return y === null ? "" : `50% ${y}%`; };
  const cutStyle = (it, shape) => cut(it, shape) && ` style="object-position:${cut(it, shape)}"`;
  function tile(g, big) {
    const s = lib.skim(g, 18), c = lib.cover(g);
    return `<a class="tile" href="#/${lib.keyOf(g)}" data-skim="${s.map((it) => it.id).join(" ")}">
      ${c ? `<span class="frame" style="background:#${c.tone}"><img src="${pic(c, "t")}"${turned(c)}${cutStyle(c, 1.6)} alt="" decoding="async"><i></i></span>` : `<span class="frame plain">${plainMark(g)}</span>`}
      <span class="${big ? "year-name" : "tile-name"}">${esc(g.name)}</span><span class="quiet">${count(g.items.length, "picture")}</span></a>`;
  }
  const person = (g) => `<a class="person" href="#/person-${g.id}">${face(g)}<span class="${g.name ? "tile-name" : "tile-name quiet"}">${esc(g.name || "Who is this?")}</span><span class="quiet">${count(g.items.length, "picture")}</span></a>`;
  const wallHtml = (kind, gs) => kind === "people" ? `<div class="faces">${gs.map(person).join("")}</div>`
    : `<div class="wall ${kind}">${gs.map((g) => tile(g, kind === "years")).join("")}</div>`;
  const albumParts = () => { const all = lib.albumsOnce().reverse(), family = all.filter(lib.isFamily); return [family, all.filter((g) => !family.includes(g))]; };
  const ordered = (kind) => kind === "albums" ? albumParts().flat() : kind === "years" ? lib[kind].slice().reverse()
    : kind === "holidays" ? lib[kind] : kind === "people" ? lib[kind] : lib[kind].slice().sort((a, b) => b.items.length - a.items.length);
  const covers = (gs) => gs.filter((g) => g.kind !== "subjects" || g.id !== "papers" && g.items.length > 2);  // first page only
  function skimming(el) {  // run the mouse across a tile to flip through it
    on(el, ".tile", "mousemove", (e, t) => {
      const ids = t.dataset.skim.split(" "), f = t.querySelector(".frame"), box = f.getBoundingClientRect();
      if (e.clientY > box.bottom || ids.length < 2) return;
      const k = Math.max(0, Math.min(ids.length - 1, Math.floor((e.clientX - box.left) / box.width * ids.length)));
      if (t.dataset.at === String(k)) return;
      t.dataset.at = k;
      const img = f.querySelector("img"), it = lib.byId.get(ids[k]);
      img.src = pic(it, "t");
      img.className = it.turn ? "r" + it.turn : "";
      img.style.objectPosition = cut(it, 1.6);
      const bar = f.querySelector("i");
      bar.style.width = 100 / ids.length + "%";
      bar.style.left = 100 * k / ids.length + "%";
    });
    on(el, ".tile", "mouseenter", (e, t) => t.dataset.skim.split(" ").filter(Boolean).forEach((id) => { new Image().src = pic({ id }, "t"); }));
  }

  // -------- first page --------
  const noDateHtml = () => lib.undated.length ? `<section><div class="head"><h2>No date on these</h2><p class="quiet">Scans of old prints, and pictures that came without a date. Sorted by who is in them, not by year.</p></div>
    <div class="wall">${lib.undated.map((g) => tile(g)).join("")}</div></section>` : "";
  function drawHome() {
    const now = new Date(), today = lib.today(now), per = Math.max(3, Math.floor((innerWidth - 80) / 400));
    const part = (kind, title, words, most) => {
      const gs = covers(ordered(kind)), few = gs.slice(0, most);
      return gs.length ? `<section><div class="head"><h2>${title}</h2>${gs.length > few.length ? `<a class="more" href="#/${kind}">See all ${num(gs.length)}</a>` : ""}
        <p class="quiet">${words}</p></div>${wallHtml(kind, few)}</section>` : "";
    };
    const extra = ["bin", "originals", "small"].map((s) => ({ kind: "other", id: s, name: OTHER[s][0], best: [], items: lib.pick("other-" + s) })).filter((g) => g.items.length);
    const years = part("years", "Every year", `${num(home.photos)} photos${home.videos ? " and " + count(home.videos, "video") : ""}. Run the mouse across a year to flip through it.`, 99);
    const faces = part("people", "People", LOOKING ? "Click a face to see every picture of that person." : "Click a face to see every picture of that person. Type a name once and you can search for it.", Math.max(8, Math.floor((innerWidth - 80) / 216) * 2));
    const loose = noDateHtml();
    page.innerHTML = `<div class="home">${today ? hero(today, now) : whoLeft() ? `<section class="first"><p>${whoKeyHtml()}</p></section>` : ""}
      ${home.first === "people" ? faces + years + loose : years + loose + faces}
      ${part("holidays", "Holidays", "The same day, year after year.", per * 2)}
      ${part("subjects", "Things", "Sorted by the computer, so expect a few odd ones.", per * 2)}
      ${part("places", "Places", "Phones save where a picture was taken. Most older cameras did not.", per)}
      ${part("albums", "Your albums", "The folders you named on the old computer.", per * 2)}
      ${extra.length ? `<section><div class="head"><h2>Also in your photo folder</h2><p class="quiet">Kept apart so they do not crowd your photos.</p></div>
        <div class="wall">${extra.map((g) => tile(g).replace("#/undefined-", "#/other-")).join("")}</div></section>` : ""}
      ${home.note ? `<p class="quiet foot">${esc(home.note)}</p>` : ""}</div>`;
    skimming(page);
    if (today) playHero(today);
  }
  function hero(t, now) {
    const title = t.exact ? `${MONTHS[now.getMonth()]} ${now.getDate()}` : "Around this day";
    return `<div class="hero"><div class="screen"></div><div class="shade"></div><div class="words"><h1>${title}<span id="heroYear"></span></h1><p><a class="key" href="#/${t.exact ? "day-" + now2(now) : "year-" + t.years[0].year}${t.exact ? "/" + t.items[0].id + "/play" : ""}" id="heroPlay">Play slideshow</a>
      ${t.exact ? `<a class="key plain" href="#/day-${now2(now)}">See all ${count(t.items.length, "photo")}</a>` : ""}${whoKeyHtml(true)}</p><div class="ticks">${t.years.map((y, k) => `<button data-k="${k}">${y.year}</button>`).join("")}</div></div></div>`;
  }
  const now2 = (d) => String(d.getMonth() + 1).padStart(2, "0") + String(d.getDate()).padStart(2, "0");
  function playHero(t) {
    const el = page.querySelector(".hero"), screen = el.querySelector(".screen");
    let at = -1;
    if (!t.exact) el.querySelector("#heroPlay").textContent = "Open that year";
    function show(k) {
      if (!el.isConnected) return;
      at = k;
      const y = t.years[k];
      fetchPicture(y.item).then((img) => {
        if (at !== k || !el.isConnected || !img) return;
        img.onclick = () => { location.hash = `#/year-${y.year}/${y.item.id}`; };
        const box = document.createElement("div");  // a tall picture is shown whole, over a soft copy of itself
        if (y.item.w < y.item.h * 1.2) { const back = new Image(); back.src = pic(y.item, "t"); box.className = "tall"; box.append(back); }
        box.append(img);
        screen.append(box);
        setTimeout(() => { while (screen.children.length > 1) screen.firstChild.remove(); }, 1600);
        $("heroYear").textContent = ", " + y.year;
        if (!t.exact) el.querySelector("#heroPlay").href = "#/year-" + y.year;
        el.querySelectorAll(".ticks button").forEach((b, n) => b.classList.toggle("on", n === k));
        new Image().src = pic(t.years[(k + 1) % t.years.length].item, "p");
      });
      clearTimeout(heroTimer);
      heroTimer = setTimeout(() => { if (viewer.hidden) show((k + 1) % t.years.length); else show(k); }, 8000);
    }
    on(el, ".ticks button", "click", (e, b) => show(+b.dataset.k));
    show(t.years.length - 1);
  }

  // faces that look like one person stand together, with one click to say so
  const peopleHtml = (across = Math.max(1, Math.floor((innerWidth - 80 + 26) / 214))) => `<div class="faces">${(LOOKING ? lib.people.map((g) => [g]) : lib.lookalikes()).map((row) => row.length === 1 ? person(row[0])
    : `<div class="alike" style="--n:${Math.min(row.length, across)}"><div class="faces">${row.map(person).join("")}</div><p><button class="key" data-same="${row.map((g) => g.id).join(" ")}">Same person</button><button class="key plain" data-apart="${row.map((g) => g.id).join(" ")}">Not the same</button></p></div>`).join("")}</div>`;
  function peopleTools() {
    const after = (words, before) => { const y = scrollY; drawWall("people"); scrollTo(0, y); changed(words, before); };
    on(page, "[data-same]", "click", (e, b) => { const ids = b.dataset.same.split(" "); after(`${ids.length} faces put together.`, lib.join(ids[0], ids.slice(1))); });
    on(page, "[data-apart]", "click", (e, b) => after("Kept apart.", lib.notSame(b.dataset.apart.split(" "))));
  }

  // -------- a whole wall: all people, all things ... --------
  function drawWall(kind) {
    const words = { years: "Every year", people: "People", holidays: "Holidays", subjects: "Things", places: "Places", albums: "Your albums" }[kind];
    const [family, rest] = kind === "albums" ? albumParts() : [[], []], split = family.length && rest.length;
    const gs = split ? family : ordered(kind);
    page.innerHTML = `<div class="home"><section class="first"><div class="head"><h1>${words}</h1>
      ${kind === "people" ? `<p class="quiet">${LOOKING ? "" : "Click a face to give it a name."}${!LOOKING && lib.lookalikes().some((row) => row.length > 1) ? ` Faces that look like one person stand together: click "Same person" if they are.` : ""}${LOOKING ? "Click a face to see every picture of that person." : ' Someone here twice? Open one of them and click "Same person".'}</p>${whoKeyHtml()}` : ""}</div>
      ${gs.length ? kind === "people" ? peopleHtml() : wallHtml(kind, gs) : '<p class="nothing">Nothing here yet. The computer is still sorting.</p>'}
      ${kind === "people" && !LOOKING && lib.hiddenPeople.length ? `<div class="head later"><h2>Hidden</h2><p class="quiet">Open one to bring it back.</p></div>${wallHtml(kind, lib.hiddenPeople)}` : ""}
      ${kind === "years" ? noDateHtml() : ""}
      ${split ? `<div class="head later"><h2>Houses, scenery and everything else</h2><p class="quiet">Folders with few or no faces in them.</p></div>${wallHtml(kind, rest)}` : ""}
      </section></div>`;
    skimming(page);
    if (kind === "people") peopleTools();
  }

  // -------- one page of pictures --------
  function titleOf(key) {
    const cut = key.indexOf("-"), kind = key.slice(0, cut), rest = key.slice(cut + 1), g = lib.group(key);
    if (g) return g.name || "Who is this?";
    if (kind === "day") return MONTHS[+rest.slice(0, 2) - 1] + " " + +rest.slice(2) + ", through the years";
    if (kind === "date") return MONTHS[+rest.slice(4, 6) - 1] + " " + +rest.slice(6) + ", " + rest.slice(0, 4);
    return kind === "videos" ? (lib.group("person-" + rest) ? "Videos of " + (lib.group("person-" + rest).name || "one person") : "Videos") : kind === "loved" ? "Favorites" : OTHER[rest] ? OTHER[rest][0] : "Pictures";
  }
  function groupsOf(key, items) {
    const months = key.startsWith("year-"), out = [];
    if (key.startsWith("undated-")) return lib.byPerson(items).map((g) => ({ ...g, name: esc(g.name) }));
    if (items.some((it) => it.undated)) {  // on a person's page or in an album: after the years, under their own heading
      const dated = items.filter((it) => !it.undated), first = dated.length ? groupsOf(key, dated) : [];
      if (first.length === 1 && !first[0].name) first[0].name = "With a date";
      return [...first, ...lib.undated.map((g) => ({ name: g.name, items: items.filter((it) => it.undated === g.id) })).filter((g) => g.items.length)];
    }
    if (key.startsWith("date-")) return [{ name: "", items }];
    for (const it of items) {
      const k = months ? it.when.slice(4, 6) : it.when.slice(0, 4);
      if (!out.length || out[out.length - 1].k !== k) out.push({ k, name: months ? MONTHS[+k - 1] : k, items: [] });
      out[out.length - 1].items.push(it);
    }
    if (!months && out.length > 1 && items.length < out.length * 7) return [{ name: "", items, label: (it) => it.when.slice(0, 4) }];
    return out;
  }
  function drawSet(key) {
    const every = lib.pick(key), g = lib.group(key), people = g && g.kind === "people";
    const work = g && !["papers", "houses"].includes(g.id) && !people ? every.filter(lib.isWork).length : 0, without = work && stored("work") === "out";
    const items = without ? every.filter((it) => !lib.isWork(it)) : every;
    const photos = items.filter((it) => !(it.flags & VIDEO)).length, videos = items.length - photos;
    const words = [photos ? count(photos, "photo") : "", videos ? (people && photos ? `<a class="in" href="#/videos-${g.id}">${count(videos, "video")}</a>` : count(videos, "video")) : ""].filter(Boolean).join(" and ");
    page.innerHTML = `<div class="set"><div class="title ${people ? "who" : ""}">
      ${people ? face(g, "mid") + (LOOKING ? `<div class="grow"><h1>${esc(titleOf(key))}</h1><p class="quiet">${words}</p></div>` : `<div class="grow"><input id="name" type="text" autocomplete="off" spellcheck="false" value="${esc(g.name)}" placeholder="Who is this?" aria-label="Name"><p class="quiet">${words}</p></div>`)
        : `${g && g.kind === "year" ? neighbour(g, -1) : ""}<div class="${g && g.kind === "year" ? "year" : "grow"}"><h1>${esc(titleOf(key))}</h1><p class="quiet">${words}${key.startsWith("other-") ? ". " + esc(OTHER[key.slice(6)][1]) : ""}</p></div>${g && g.kind === "year" ? neighbour(g, 1) + '<div class="grow"></div>' : ""}`}
      ${work ? `<button class="key plain" id="work">${without ? `Show ${num(work)} houses and papers` : "Leave out houses and papers"}</button>` : ""}
      ${people && !LOOKING ? `<button class="key plain" id="same">Same person</button><button class="key plain" id="hide">${g.hidden ? "Bring back" : "Hide"}</button>` : ""}
      ${canDesk && key.startsWith("videos-") && items.length > 1 ? '<button class="key plain" id="several">Save several to Desktop</button>' : ""}
      ${sizeKeys()}${items.some(lib.isPicture) ? '<button class="key" id="play">Play slideshow</button>' : ""}</div>
      <div class="rail" id="rail"></div><div class="grid" id="grid"></div></div>`;
    if (!items.length) $("grid").innerHTML = `<p class="nothing">${key === "loved-all" ? "Open a photo and click the heart. It will show up here." : "There is nothing here."}</p>`;
    if (people && !LOOKING) personTools(g);
    if ($("several")) $("several").onclick = () => pickSome(true);
    if (work) $("work").onclick = () => { stored("work", without ? "in" : "out"); redraw(); };
    startGrid(key, items);
  }
  /* a wall of videos: click the ones to save, then one button puts them in one folder on the Desktop */
  function pickSome(yes) {
    grid.picked = yes ? new Set() : null;
    $("several").hidden = yes;
    page.querySelector(".set").classList.toggle("picking", yes);
    if ($("picked")) $("picked").remove();
    if (yes) {
      toast.hidden = true;
      page.insertAdjacentHTML("beforeend", '<div id="picked"><p></p><button class="key" id="savePicked">Save to Desktop</button><button class="key plain" id="noPick">Cancel</button></div>');
      $("noPick").onclick = () => pickSome(false);
      $("savePicked").onclick = () => {
        const its = grid.items.filter((it) => grid.picked.has(it)), name = titleOf(shown);
        tell(its.length > 1 ? `Saving ${num(its.length)} videos` : "Saving");
        toDesktop(its, its.length > 1 ? (name === "Videos" ? "Family videos" : name) : "");
        pickSome(false);
      };
      countPicked();
    }
    grid.live.forEach((a) => a.classList.remove("chosen"));
  }
  function countPicked() {
    const n = grid.picked.size;
    $("picked").querySelector("p").textContent = n ? `${count(n, "video")} picked` : "Click the videos you want.";
    $("savePicked").disabled = !n;
  }
  function neighbour(g, d) {
    const n = lib.years[lib.years.indexOf(g) + d];
    return n ? `<a class="step" href="#/year-${n.id}" aria-label="${n.id}" title="${n.id}">${ARROW(d < 0 ? "M15 5l-7 7 7 7" : "M9 5l7 7-7 7")}</a>` : '<span class="step"></span>';
  }
  const sizeKeys = () => `<span class="sizes"><button data-d="-1" aria-label="Smaller pictures" title="Smaller pictures">-</button><button data-d="1" aria-label="Bigger pictures" title="Bigger pictures">+</button></span>`;
  function startGrid(key, items) {
    grid = { key, items, groups: groupsOf(key, items), el: $("grid"), live: new Map(), boxes: [], heads: [] };
    if ($("play")) $("play").onclick = play;
    on(page, ".sizes button", "click", (e, b) => {
      const at = Math.max(0, Math.min(SIZES.length - 1, +(stored("size") || 1) + +b.dataset.d)), keep = grid.items[firstVisible()];
      stored("size", at);
      layout();
      const box = keep && grid.boxes.find((x) => x.it === keep);
      if (box && scrollY > 200) scrollTo(0, box.y + grid.top - 160);
      paint();
    });
    layout();
  }

  // -------- "Who is this?": one person at a time, for two people at one keyboard --------
  const mayAsk = !LOOKING && (host || location.protocol === "file:");
  let walk = null;
  function drawWho() {
    walk = walk || { back: 0, passed: new Set(), skipped: new Set(), by: new Map() };  // by: the yes-or-no questions of this sitting, for going back
    walk.ended = "";
    const line = lib.asking(walk.passed, walk.skipped), asked = lib.edits.asked, far = lib.progress();
    const old = walk.back ? asked[asked.length - walk.back] : "", next = old ? null : line[0];
    const quick = line.filter((x) => x.like).length;
    const top = `<div class="who-top"><p><strong>${num(far.done)} of ${num(far.of)} people,</strong> ${far.faces}% of the faces named${quick ? `, ${count(quick, "yes or no question")} waiting` : ""}</p>
      <span class="who-line"><i style="width:${far.faces}%"></i></span><button class="key plain" id="whoStop">Stop for now</button></div>`;
    if (!old && !next) return whoEnd(top);
    const id = old || next.id, g = lib.one(id), said = old ? lib.said(id) : {}, like = old ? walk.by.get(id) : next.like;
    if (like) return drawPair(top, id, like, line, old);
    const confirm = !old && !walk.no && next.confirm;
    const last = asked.filter((x) => x !== id && !lib.edits.hidden.includes(x)).slice(walk.back ? -walk.back : -1)[0], lastGroup = last && lib.group("person-" + last);
    const same = lastGroup && lastGroup.id !== lib.group("person-" + id).id ? lastGroup : null;
    const years = g.items.filter((it) => !it.undated).map(FPData.year), from = Math.min(...years), to = Math.max(...years);
    const others = confirm ? lib.asking().filter((x) => x.confirm && !x.like && x.id !== id).map((x) => x.confirm) : [];
    const before = said.hide ? "You hid this one." : said.later ? "You were not sure about this one." : said.name ? `You said: ${esc(said.name)}.` : "";
    page.innerHTML = `<div class="walk">${top}<div class="who-main">${face(g, "who-face")}<div class="who-ask">
      <h1>${confirm ? `Is this ${esc(confirm)}?` : "Who is this?"}</h1>
      <p class="quiet">${before ? before + " " : ""}In ${count(g.items.length, "picture")}${!years.length ? "" : from === to ? ", " + from : `, ${from} to ${to}`}.</p>
      ${confirm ? `<div class="who-keys"><button class="key" data-say="yes">Yes, this is ${esc(confirm)}</button>${others.map((n) => `<button class="key plain" data-name="${esc(n)}">No, this is ${esc(n)}</button>`).join("")}<button class="key plain" data-say="no">No, somebody else</button></div>`
        : `<form id="whoForm"><input id="whoName" type="text" autocomplete="off" autocorrect="off" spellcheck="false" placeholder="Type a name, then press Enter" aria-label="Name" value="${esc(said.name || "")}"><button class="key">Save</button></form><div id="whoOffers"></div>`}
      <div class="who-keys">${same && !confirm ? `<button class="key plain" data-say="same">${face(same, "tiny")}Same as the last one${same.name ? `: ${esc(same.name)}` : ""}</button>` : ""}
        <button class="key plain" data-say="later">Not sure, skip</button><button class="key plain" data-say="hide">Nobody we know, hide</button></div>
      ${wayHtml(asked)}</div></div>
      <div class="who-more">${lib.sample(g, 6).map(sampleHtml).join("")}</div></div>`;
    const again = lib.edits.later.includes(id);
    const answer = (a) => {
      lib.answer(id, walk.no ? { no: true, ...a } : a);
      save();  // at once: nothing is lost when they stop here
      if (a.later && again) walk.passed.add(id);  // skipped a second time: not again today
      walk.by.delete(id);
      nextWho();
    };
    const say = {
      yes: () => answer({ yes: true }), hide: () => answer({ hide: true }), same: () => answer({ same: last }),
      later: () => { answer({ later: true }); }, no: () => { walk.no = true; drawWho(); },
      ...steps(asked)
    };
    walk.confirm = confirm;
    walk.pair = false;
    wireWho(say);
    on(page, "[data-name]", "click", (e, b) => answer({ name: b.dataset.name }));
    const box = $("whoName");
    if (box) {
      const offers = $("whoOffers"), given = box.value;
      let hits = [], at = -1, half = false, asking = false;  // asking: Enter was pressed on the start of a known name
      const show = () => {
        const typed = box.value.trim() && box.value !== given, o = lib.offers(id, typed ? box.value : "");
        hits = o.hits.slice(0, 7).map((x) => ({ name: x.name, who: x }));
        half = o.half;
        if (half) hits.push({ name: box.value.trim(), fresh: true });
        at = o.exact ? 0 : -1;
        asking = false;
        paintOffers();
      };
      const paintOffers = () => {
        offers.innerHTML = hits.map((x, k) => `<button type="button" data-k="${k}" class="${k === at ? "on" : ""}">${x.who ? face(x.who, "tiny") + esc(x.name) : `<span class="fresh">Somebody new: ${esc(x.name)}</span>`}</button>`).join("")
          + (asking ? `<p>Press Enter again for ${esc(hits[at].name)}, or click another.</p>` : "");
        on(offers, "button", "click", (e, b) => answer({ name: hits[+b.dataset.k].name }));
      };
      box.oninput = show;
      box.onkeydown = (e) => {
        if (e.key !== "ArrowDown" && e.key !== "ArrowUp" || !hits.length) return;
        e.preventDefault();
        at = (at + (e.key === "ArrowDown" ? 1 : hits.length - (at < 0 ? 0 : 1))) % hits.length;
        asking = asking && at >= 0;
        paintOffers();
      };
      $("whoForm").onsubmit = (e) => {
        e.preventDefault();
        if (half && at < 0) { at = 0; asking = true; return paintOffers(); }
        const name = at >= 0 ? hits[at].name : box.value.trim();
        if (name) { answer({ name }); walk.typed = Date.now(); } else tell("Type a name first, or click \"Not sure, skip\".");
      };
      walk.typing = () => box.value !== given;
      show();
      box.focus();
      box.select();
    } else walk.typing = () => false;
    fetchNext(!old && line[1]);
  }
  /* "Is this Ned?": two faces side by side, one key. The question comes from the faces run, the answer only from a person. */
  function drawPair(top, id, like, line, old) {
    const g = lib.one(id), other = lib.one(like), name = (lib.group("person-" + like) || other).name, asked = lib.edits.asked;
    const joined = lib.rootOf(id) === lib.rootOf(like), no = lib.edits.apart.includes(lib.pairOf(id, like));
    const span = (x) => { const y = x.items.filter((it) => !it.undated).map(FPData.year), a = Math.min(...y), b = Math.max(...y); return count(x.items.length, "picture") + (!y.length ? "" : a === b ? `, ${a}` : `, ${a} to ${b}`); };
    const side = (x, words) => `<figure>${face(x, "who-face")}<figcaption>${words}<small>${span(x)}</small></figcaption></figure>`;
    const mid = FPData.year(g.items[g.items.length >> 1]), off = (it) => Math.abs(FPData.year(it) - mid);  // the same age is the best comparison
    const near = lib.sample(other, 6).sort((a, b) => off(a) - off(b)).slice(0, 3).sort((a, b) => a.n - b.n);
    page.innerHTML = `<div class="walk">${top}<div class="who-main pair"><div class="who-pair">${side(g, "This one")}${side(other, name ? esc(name) : "And this one")}</div><div class="who-ask">
      <h1>${name ? `Is this ${esc(name)}?` : "Are these the same person?"}</h1>
      <p class="quiet">${old ? (joined ? "You said yes. " : no ? "You said no. " : "") : ""}Press Y for yes, N for no.</p>
      <div class="who-keys"><button class="key" data-say="yes"><kbd>Y</kbd>Yes${name ? `, this is ${esc(name)}` : ", the same"}</button><button class="key" data-say="no"><kbd>N</kbd>No, somebody else</button></div>
      <div class="who-keys"><button class="key plain" data-say="later">Not sure, skip</button><button class="key plain" data-say="hide">Nobody we know, hide</button></div>
      ${wayHtml(asked)}</div></div>
      <div class="who-more">${lib.sample(g, 3).map(sampleHtml).join("")}<i></i>${near.map(sampleHtml).join("")}</div></div>`;
    const done = (fn, keep) => () => {
      fn();
      save();
      if (keep) walk.by.set(id, like); else walk.by.delete(id);
      nextWho();
    };
    walk.confirm = "";
    walk.pair = true;
    walk.typing = () => false;
    wireWho({
      yes: done(() => lib.answer(id, { same: like }), true), no: done(() => lib.notThis(id, like), true), hide: done(() => lib.answer(id, { hide: true })),
      later: done(() => { lib.answer(id, { later: true }); walk.skipped.add(lib.pairOf(id, like)); }), ...steps(asked)
    });
    fetchNext(!old && line[1]);
  }
  const sampleHtml = (it) => `<button data-big="${it.id}" style="background:#${it.tone}"><img src="${pic(it, "t")}"${turned(it)}${cutStyle(it, 1.3)} alt="">${it.undated ? "" : `<small>${FPData.year(it)}</small>`}</button>`;
  const wayHtml = (asked) => `<p class="who-way">${asked.length > walk.back ? '<button data-say="back">Go back one</button>' : ""}${walk.back ? '<button data-say="on">Carry on where we were</button>' : ""}</p>`;
  const steps = (asked) => ({
    back: () => { if (asked.length > walk.back) { walk.back++; walk.no = false; drawWho(); } }, on: () => { walk.back = 0; walk.no = false; drawWho(); }
  });
  function nextWho() {
    walk.back = 0;
    walk.no = false;
    drawWho();
    askPairs();
  }
  function fetchNext(x) {
    if (!x) return;
    [x.id, x.like].filter(Boolean).forEach((id) => { new Image().src = `app/f/${id}.jpg`; lib.sample(lib.one(id), 6).forEach((it) => { new Image().src = pic(it, "t"); }); });
  }
  function wireWho(say) {
    walk.say = say;
    walk.since = Date.now();
    on(page, "[data-say]", "click", (e, b) => say[b.dataset.say]());
    on(page, "[data-big]", "click", (e, b) => {
      const it = lib.byId.get(b.dataset.big), img = document.createElement("img");
      fetchPicture(it).then((big) => { if (big && img.isConnected) { big.alt = ""; img.replaceWith(big); } });
      img.src = pic(it, "t");
      openPanel("");
      panel.firstChild.className = "who-big";
      panel.firstChild.append(img);
      panel.onclick = () => { closePanel(); if ($("whoName")) $("whoName").focus(); };
    });
    $("whoStop").onclick = whoStop;
  }
  // New questions arrive in a small file of their own while the walk is open. Nothing on the screen moves: the next slide uses them.
  let pairsAt = 0;
  function askPairs() {
    if (!mayAsk || Date.now() - pairsAt < 15000) return;
    pairsAt = Date.now();
    load("app/data/suggest.js?" + pairsAt, () => {});
  }
  function gotPairs(d) {
    if (lib && lib.takePairs(d) && walk && walk.ended) whoEnd(walk.ended);  // the end screen offers them, it does not jump
  }
  function whoEnd(top) {
    const far = lib.progress(), left = lib.asking().length, quick = lib.suggested(walk.skipped).length;
    walk.ended = top;
    walk.pair = false;
    page.innerHTML = `<div class="walk">${top}<div class="who-end"><h1>${left ? "That was everyone for now." : "Everyone has an answer."}</h1>
      <p>${far.faces}% of the faces have a name.${left ? ` You were not sure about ${count(left, "person", "people")}.` : ""} Everything is saved.</p>
      <div class="faces">${lib.people.filter((g) => g.name).slice(0, 14).map(person).join("")}</div>
      <p class="who-keys">${quick ? `<button class="key" id="whoQuick">${count(quick, "yes or no question")}</button>` : ""}<a class="key${quick ? " plain" : ""}" href="#/people">See everybody</a>${left ? '<button class="key plain" id="whoAgain">Try those again</button>' : ""}${lib.edits.asked.length ? '<button class="key plain" id="whoBack">Go back one</button>' : ""}</p></div></div>`;
    walk.say = { back: () => { walk.back = 1; drawWho(); } };
    walk.typing = () => false;
    walk.confirm = "";
    $("whoStop").onclick = whoStop;
    if ($("whoQuick")) $("whoQuick").onclick = drawWho;
    if ($("whoAgain")) $("whoAgain").onclick = () => { walk = null; drawWho(); };
    if ($("whoBack")) $("whoBack").onclick = walk.say.back;
  }
  function whoStop() {
    if (!lib.edits.asked.length) { lib.change((e) => { e.walked = true; }); save(); }  // it opened by itself once; not again
    drawTop();
    lookForNew();
    location.hash = "#/people";
  }
  function whoKey(e) {
    if (!panel.hidden) { if (["Escape", "Enter", " "].includes(e.key)) { e.preventDefault(); panel.onclick({ target: panel }); } return; }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "Escape") { e.preventDefault(); whoStop(); }
    else if (e.key === "ArrowLeft" && !walk.typing() && walk.say.back) { e.preventDefault(); walk.say.back(); }
    else if (e.key === "ArrowRight" && !walk.typing() && walk.back) { e.preventDefault(); walk.say.on(); }
    else if (walk.pair && /^[yn]$/i.test(e.key)) {
      e.preventDefault();  // a held key, or the first letter of the next name typed too fast, is no answer
      if (!e.repeat && Date.now() - walk.since > 250 && Date.now() - (walk.typed || 0) > 1200) walk.say[e.key.toLowerCase() === "y" ? "yes" : "no"]();
    }
    else if (e.key === "Enter" && walk.confirm && !(e.target.tagName === "BUTTON")) { e.preventDefault(); walk.say.yes(); }
  }
  const whoLeft = () => mayAsk ? lib.asking().length : 0;
  const whoKeyHtml = (plain) => whoLeft() ? `<a class="key${plain ? " plain" : ""}" href="#/who">${plain ? "Who is this?" : lib.edits.asked.length ? "Who is this? Carry on" : "Who is this? Name everybody"}</a>` : "";

  // -------- names and faces --------
  function fitName(box) {  // a long name gets smaller letters, never a cut-off end
    if (!box) return;
    const title = box.closest(".title"), shrink = (least) => {
      let size = 48;
      box.style.fontSize = "";
      while (box.scrollWidth > box.clientWidth && size > least) box.style.fontSize = (size -= 2) + "px";
      return box.scrollWidth <= box.clientWidth;
    };
    title.classList.remove("long");
    if (!shrink(30)) { title.classList.add("long"); shrink(16); }  // then it gets the whole row, the buttons go below
  }
  addEventListener("resize", () => fitName($("name")));
  function personTools(g) {
    const box = $("name");
    fitName(box);
    document.fonts.ready.then(() => fitName(box));
    box.oninput = () => fitName(box);
    box.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") box.blur(); if (e.key === "Escape") { box.value = g.name; box.blur(); } };
    box.onblur = () => {
      const name = box.value.trim();
      if (name === g.name) return;
      const twin = name && lib.people.find((p) => p.id !== g.id && p.name.toLowerCase() === name.toLowerCase());
      const before = lib.setName(g.id, name);
      if (twin) return sameName(g, twin, before);
      changed(name ? `Saved. You can search for ${name} now.` : "Name removed.", before);
      g.name = name;
    };
    $("same").onclick = () => chooseSame(g);
    $("hide").onclick = () => {
      const before = lib.hide(g.id, !g.hidden);
      location.hash = "#/people";
      changed(g.hidden ? "Back on the People page." : "Hidden. It is at the bottom of the People page.", before);
    };
  }
  function openPanel(html) {
    toast.hidden = true;
    panel.innerHTML = `<div class="sheet">${html}</div>`;
    panel.hidden = false;
    document.body.classList.add("viewing");
    panel.onclick = (e) => { if (e.target === panel) closePanel(); };
    on(panel, "[data-close]", "click", closePanel);
  }
  function closePanel() { panel.hidden = true; if (viewer.hidden) document.body.classList.remove("viewing"); }
  function sameName(g, twin, before) {
    openPanel(`<h2>You already have ${esc(twin.name)}</h2><div class="pair">${face(twin, "big")}${face(g, "big")}</div>
      <p>Is this the same person?</p><p><button class="key" id="yes">Yes, put them together</button><button class="key plain" id="no">No, two different people</button></p>`);
    $("no").onclick = () => { closePanel(); changed("Saved as another " + twin.name + ".", before); };
    $("yes").onclick = () => {
      lib.join(twin.id, [g.id]);
      closePanel();
      changed(`Put together as ${twin.name}.`, before);
      if (location.hash === "#/person-" + twin.id) redraw(); else location.hash = "#/person-" + twin.id;
    };
  }
  function chooseSame(g) {
    const near = g.near.map((id) => lib.people.find((p) => p.id === id)).filter((p) => p && p.id !== g.id);
    const rest = lib.people.filter((p) => p.id !== g.id && !near.includes(p))  /* by id: naming rebuilds every person */, picked = new Set();
    const cell = (p) => `<button class="person" data-id="${p.id}">${face(p)}<span class="tile-name">${esc(p.name || "")}</span><span class="quiet">${num(p.items.length)}</span></button>`;
    openPanel(`<div class="sheet-head">${face(g, "mid")}<div class="grow"><h2>Which of these are also ${esc(g.name || "this person")}?</h2>
      <p class="quiet">Click every face that is the same person. Children often show up once for each age.</p></div>
      <button class="key" id="join" disabled>Put together</button><button class="key plain" data-close>Cancel</button></div>
      <div class="scroll">${near.length ? `<h3>Most alike</h3><div class="faces">${near.map(cell).join("")}</div><h3>Everyone else</h3>` : ""}<div class="faces">${rest.map(cell).join("")}</div></div>`);
    on(panel, ".person", "click", (e, b) => {
      const id = b.dataset.id;
      if (picked.has(id)) picked.delete(id); else picked.add(id);
      b.classList.toggle("picked", picked.has(id));
      $("join").disabled = !picked.size;
      $("join").textContent = picked.size ? `Put ${picked.size + 1} together` : "Put together";
    });
    $("join").onclick = () => {
      const n = picked.size + 1, before = lib.join(g.id, [...picked]);
      closePanel();
      changed(`${n} faces put together.`, before);
      shown = null;
      go();
    };
  }

  // -------- search page --------
  let findTimer = 0;
  const laterFind = (q) => { clearTimeout(findTimer); findTimer = setTimeout(() => { if (isFind()) runFind(q); }, 160); };
  function drawFind(key) {
    page.innerHTML = `<div class="set find"><div class="title"><div class="grow"><h1 id="found"></h1></div>${sizeKeys()}<button class="key" id="play">Play slideshow</button></div>
      <div class="filters" id="filters"></div><div class="grid" id="grid"></div></div>`;
    runFind(lib.readQuery(key));
    if (key === "find-") $("askText").focus();
  }
  function runFind(q) {
    const r = lib.search(q), key = lib.writeQuery(q);
    if (key !== shown) {
      shown = key;
      history.replaceState(null, "", "#/" + key);
      scrollTo(0, 0);
    }
    $("found").textContent = key === "find-" ? "Search everything" : r.items.length ? count(r.items.length, "picture") : "Nothing matches all of that";
    $("filters").innerHTML = (key === "find-" ? "" : '<button class="key plain" id="clear">Start over</button>') + lib.facets.map((f) => {
      let vs = lib.choices(f, r.tally[f.id]);
      if (f.id === "who2") vs = q.who ? vs.filter((v) => v !== q.who) : [];
      if (["who", "who2"].includes(f.id)) vs = vs.filter((v) => lib.group("person-" + v).name || v === q[f.id]);
      if (!q[f.id] && vs.length < (Array.isArray(f.get(lib.mine[0])) ? 1 : 2)) return "";
      if (q[f.id] && !vs.includes(q[f.id])) vs.unshift(q[f.id]);
      return `<select data-f="${f.id}" class="${q[f.id] ? "on" : ""}" aria-label="${f.label}"><option value="">${f.label}</option>` +
        vs.map((v) => `<option value="${esc(v)}"${q[f.id] === v ? " selected" : ""}>${esc(f.name ? f.name(v) : v)}${f.low || f.high ? "" : ` (${num(r.tally[f.id][v] || 0)})`}</option>`).join("") + "</select>";
    }).join("");
    on($("filters"), "select", "change", (e, s) => {
      q[s.dataset.f] = s.value;
      if (!q.who) q.who2 = "";
      runFind(q);
    });
    if ($("clear")) $("clear").onclick = () => { $("askText").value = ""; runFind({ text: "" }); };
    $("grid").innerHTML = r.items.length ? "" : '<p class="nothing">Take away a word or a filter.</p>';
    $("play").hidden = !r.items.some(lib.isPicture);
    startGrid(key, r.items);
    markTop();
  }

  // -------- the grid: only the rows near the screen exist --------
  function layout() {
    const el = grid.el, W = el.clientWidth, want = SIZES[+(stored("size") || 1)] * (innerWidth < 1500 ? 0.85 : 1), gap = 6;
    grid.live.forEach((x) => x.remove());
    grid.live.clear();
    grid.boxes = [];
    grid.heads = [];
    el.querySelectorAll("h2").forEach((h) => h.remove());
    let y = 0;
    for (const g of grid.groups) {
      grid.heads.push({ y, name: g.name });
      if (g.name) {
        el.insertAdjacentHTML("beforeend", `<h2 style="top:${y}px">${g.name}<small>${num(g.items.length)}</small></h2>`);
        y += 66;
      }
      let row = [], sum = 0;
      const flush = (h) => {
        let x = 0;
        row.forEach((b, k) => {
          const w = k === row.length - 1 && h < want * 1.0001 && sum * want + gap * (row.length - 1) >= W ? W - x : Math.round(b.r * h);
          grid.boxes.push({ it: b.it, label: g.label, x, y, w, h: Math.round(h) });
          x += w + gap;
        });
        y += Math.round(h) + gap;
        row = [];
        sum = 0;
      };
      for (const it of g.items) {
        const r = Math.max(0.5, Math.min(2.8, it.w / it.h || 1));
        row.push({ it, r });
        sum += r;
        if (sum * want + gap * (row.length - 1) >= W) flush((W - gap * (row.length - 1)) / sum);
      }
      if (row.length) flush(want);
      y += 44;
    }
    grid.items = grid.boxes.map((b) => b.it);
    grid.items.forEach((x) => { x.lay = x.w >= x.h; });
    if (grid.boxes.length) el.style.height = y + "px"; else el.style.height = "";
    grid.top = el.getBoundingClientRect().top + scrollY;
    const rail = $("rail");
    if (rail) {
      rail.innerHTML = grid.heads.length > 1 ? grid.heads.map((h, k) => `<button data-k="${k}">${h.name}</button>`).join("") : "";
      page.querySelector(".set").classList.toggle("no-rail", grid.heads.length < 2);
      if (el.clientWidth !== W) return layout();
      on(rail, "button", "click", (e, b) => scrollTo(0, grid.heads[+b.dataset.k].y + grid.top - 96));
    }
    paint();
  }
  function firstAt(y) {  // first box whose bottom is below y
    let a = 0, b = grid.boxes.length;
    while (a < b) { const m = (a + b) >> 1; if (grid.boxes[m].y + grid.boxes[m].h < y) a = m + 1; else b = m; }
    return a;
  }
  const firstVisible = () => Math.min(grid.items.length - 1, firstAt(scrollY - grid.top + 90));
  function paint() {
    if (!grid || !grid.boxes.length) return;
    const from = firstAt(scrollY - grid.top - 900), end = scrollY - grid.top + innerHeight + 1200;
    const want = new Set();
    for (let k = from; k < grid.boxes.length && grid.boxes[k].y < end; k++) {
      want.add(k);
      if (grid.live.has(k)) continue;
      const b = grid.boxes[k], it = b.it, a = document.createElement("a");
      a.className = "shot";
      a.href = `#/${grid.key}/${it.id}`;
      a.setAttribute("aria-label", longDate(it));
      a.style.cssText = `left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px;background:#${it.tone}`;
      a.innerHTML = `<img src="${pic(it, "t")}"${turned(it)} alt="" decoding="async">` + (it.flags & VIDEO ? `<b>${clock(it.seconds)}</b>` : b.label ? `<b>${b.label(it)}</b>` : "") + (it.loved ? `<em>${HEART}</em>` : "");
      if (grid.picked && grid.picked.has(it)) a.classList.add("chosen");
      a.onclick = (e) => {
        if (!grid.picked) return;
        e.preventDefault();
        if (!grid.picked.delete(it)) grid.picked.add(it);
        a.classList.toggle("chosen", grid.picked.has(it));
        countPicked();
      };
      grid.el.append(a);
      grid.live.set(k, a);
    }
    grid.live.forEach((a, k) => { if (!want.has(k)) { a.remove(); grid.live.delete(k); } });
    if ($("rail")) {
      let now = 0;
      grid.heads.forEach((h, k) => { if (h.y + grid.top - 200 <= scrollY) now = k; });
      if (innerHeight + scrollY >= document.body.scrollHeight - 4 && scrollY > 0) now = grid.heads.length - 1;
      $("rail").querySelectorAll("button").forEach((b, k) => b.classList.toggle("on", k === now));
    }
  }

  // -------- one photo, full screen --------
  const HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.5 4 12.6a5 5 0 0 1 7.1-7.1l.9.9.9-.9A5 5 0 0 1 20 12.6z"/></svg>';
  const ARROW = (d) => `<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"/></svg>`;
  let at = 0, items = [], from = "", timer = 0, awake = 0, zoom = null;
  function openPhoto(id, start) {
    items = grid ? grid.items : [];
    at = items.findIndex((it) => it.id === id);
    if (at < 0) return closePhoto();
    from = shown;
    document.body.classList.add("viewing");
    viewer.innerHTML = `<div id="stage"></div><button class="turn" id="prev" aria-label="Photo before">${ARROW("M15 5l-7 7 7 7")}</button>
      <button class="turn" id="next" aria-label="Next photo">${ARROW("M9 5l7 7-7 7")}</button><div id="about" hidden></div>
      <div id="foot"><div id="when"></div><button class="key" id="deskKey" hidden></button><button class="key plain" id="turnKey">Turn</button><button class="key plain" id="love"></button><button class="key plain" id="aboutKey">About this photo</button>
      <button class="key plain" id="playKey"></button><button class="key" id="closeKey">Close</button></div>`;
    viewer.hidden = false;
    $("prev").onclick = () => turn(-1);
    $("next").onclick = () => turn(1);
    $("closeKey").onclick = leave;
    $("playKey").onclick = () => setPlaying(!timer);
    $("aboutKey").onclick = () => { $("about").hidden = !$("about").hidden; about(); };
    $("love").onclick = love;
    $("deskKey").onclick = () => toDesktop([items[at]]);
    $("turnKey").onclick = () => { lib.turn(items[at].id); save(); showPhoto(); };
    viewer.onmousemove = wake;
    zoomTools($("stage"));
    showPhoto();
    setPlaying(!!start);
  }
  function love() {
    const it = items[at];
    lib.love(it.id, !it.loved);
    save();
    footer();
  }
  function footer() {
    const it = items[at], where = [...it.places, ...it.albums].map((g) => g.name).slice(0, 2).join(", ");
    $("when").innerHTML = `<div><strong>${longDate(it)}</strong><span class="quiet">${esc(where)}</span></div>` +
      it.people.slice(0, 8).map((g) => `<a href="#/person-${g.id}" title="${esc(g.name || "Who is this?")}">${face(g, "tiny")}${g.name ? `<span>${esc(g.name)}</span>` : ""}</a>`).join("");
    $("love").innerHTML = HEART + (it.loved ? "Favorite" : "Add to favorites");
    $("love").classList.toggle("loved", it.loved);
    $("turnKey").hidden = !!(it.flags & VIDEO);
    $("deskKey").hidden = !host || !(it.flags & VIDEO);
    $("deskKey").disabled = saving > 0;
    $("deskKey").textContent = saving ? "Saving" : "Save to Desktop";
    $("aboutKey").textContent = it.flags & VIDEO ? "About this video" : "About this photo";
  }
  function showPhoto() {
    const it = items[at], stage = $("stage"), old = [...stage.children];
    zoom = null;
    stage.classList.remove("zoomed");
    if (it.flags & VIDEO) {
      const v = document.createElement("video");
      v.controls = true;
      v.autoplay = true;
      v.poster = pic(it, "p");
      const places = [`app/v/${it.id.slice(0, 2)}/${it.id}.mp4`, ...originals(it)];  // always tried: it may have arrived after this page was opened
      const next = () => {
        if (places.length) v.src = places.shift();
        else if (v.isConnected) v.outerHTML = `<div class="note">${it.flags & PLAYS ? "<h2>This video is almost here</h2><p>It is still on its way to this computer. Try again in a little while.</p>"
          : "<h2>This video cannot play yet</h2><p>It is not ready for this computer. A few very old or damaged ones may never play.</p>"}</div>`;
      };
      v.onerror = () => { if (v.error) next(); };  // Safari also says "error" when only the poster picture is missing
      next();
      stage.append(v);
      old.forEach((x) => x.remove());
    } else {
      const quick = new Image();
      quick.className = "photo";
      quick.src = pic(it, "t");
      if (it.turn) quick.style.rotate = it.turn + "deg";
      quick.style.background = "#" + it.tone;
      fit(quick, it);
      if (!timer) { stage.append(quick); old.forEach((x) => x.remove()); }
      fetchPicture(it).then((img) => {
        if (items[at] !== it || viewer.hidden) return;
        if (!img || zoom && stage.lastChild.naturalWidth > img.naturalWidth) return;  // the full-size file was faster
        img.className = "photo" + (timer ? " drift " + (at % 2 ? "left" : "right") : "");
        img.alt = longDate(it);
        img.style.translate = img.style.scale = "";
        delete img.dataset.full;
        fit(img, it);
        stage.append(img);
        drawZoom();
        if (zoom && zoom.s > 1.15) sharpen(img);  // they were quicker than the picture
        setTimeout(() => { if (img.isConnected) [...stage.children].forEach((x) => { if (x !== stage.lastChild) x.remove(); }); }, timer ? 1300 : 60);
      });
    }
    footer();
    about();
    [1, 2, -1].forEach((d) => { const n = items[at + d]; if (n) new Image().src = pic(n, "p"); });
    $("prev").hidden = at === 0;
    $("next").hidden = at === items.length - 1;
  }
  function fit(img, it) {
    const W = $("stage").clientWidth, H = $("stage").clientHeight;
    const most = 1.6;  // a small old photo may grow a little, not into mush
    const s = Math.min(W / it.w, H / it.h, most), w = Math.round(it.w * s), h = Math.round(it.h * s);
    const [bw, bh] = it.turn % 180 ? [h, w] : [w, h];  // a turned picture lies in its box sideways
    img.style.cssText += `;width:${bw}px;height:${bh}px;left:${Math.round((W - bw) / 2)}px;top:${Math.round((H - bh) / 2)}px`;
  }
  function about() {
    const el = $("about"), it = items[at];
    if (el.hidden) return;
    const paths = originals(it).map(path), links = (gs) => gs.map((g) => `<a href="#/${lib.keyOf(g)}">${esc(g.name)}</a>`).join(", ");
    const line = (k, v) => v ? `<dt>${k}</dt><dd>${v}</dd>` : "";
    el.innerHTML = `<dl>${line("Taken", it.undated ? `<a href="#/undated-${it.undated}">${longDate(it)}</a>. ${it.undated === "old" ? "It looks like an old print or a scan, and nothing says when it was taken." : "The file does not say when it was taken."}` : `<a href="#/date-${it.when.slice(0, 8)}">${longDate(it)}</a>` + (FPData.sure(it) ? "" : ". The file has no date of its own, so this is a guess."))}
      ${line("Who", links(it.people.filter((g) => g.name)))}${line("In it", links(it.subjects))}${line("Where", links(it.places))}${line("Album", links(it.albums))}
      ${line("Camera", esc(it.camera))}${line("Size", `${num(it.w)} by ${num(it.h)}, ${it.kb > 999 ? (it.kb / 1000).toFixed(1) + " MB" : it.kb + " KB"}`)}
      ${line("File", esc(it.name))}${line("Folder", esc(it.folder.split("/").join(" / ")))}${line("Copies", it.copies > 1 ? `${it.copies} on the old computer, shown once` : "")}</dl>
      <p>${host ? (it.flags & VIDEO ? "" : '<button class="key plain" id="copy">Put a copy on the Desktop</button>') + '<button class="key plain" id="reveal">Show in Finder</button>'
        : `<a class="key plain" target="_blank" href="${esc(originals(it)[0])}">Open the full-size file</a>`}</p>`;
    if (host) {
      const small = path(it.flags & VIDEO ? `app/v/${it.id.slice(0, 2)}/${it.id}.mp4` : pic(it, "p"));
      if ($("copy")) $("copy").onclick = () => toDesktop([it]);
      $("reveal").onclick = () => ask({ do: "reveal", paths: [...paths, small] });
    }
  }
  function drawZoom() {  // translate and scale are set apart from "rotate", so a turned picture moves the way their hand does
    const stage = $("stage"), img = stage.querySelector(".photo:last-child");
    if (img) { img.style.translate = zoom ? `${zoom.x}px ${zoom.y}px` : ""; img.style.scale = zoom ? zoom.s : ""; }
    stage.classList.toggle("zoomed", !!zoom);
  }
  function sharpen(img) {  // the full-size file, when this computer has it; the picture on screen stays until it is ready
    if (img.dataset.full || img.naturalWidth >= Math.max(items[at].w, items[at].h)) return;
    img.dataset.full = 1;
    const it = items[at], tries = originals(it), big = new Image();
    big.onload = () => big.decode().then(() => {
      const now = $("stage") && $("stage").querySelector(".photo:last-child");
      if (items[at] !== it || viewer.hidden || !now || !zoom || big.naturalWidth <= now.naturalWidth) return;
      big.className = "photo";
      big.alt = now.alt;
      big.dataset.full = 1;
      fit(big, it);
      $("stage").append(big);
      drawZoom();
      setTimeout(() => { if (big.isConnected) [...$("stage").children].forEach((x) => { if (x !== big) x.remove(); }); }, 60);
    }, () => {});
    big.onerror = () => { if (tries.length) big.src = tries.shift(); };
    big.style.rotate = it.turn ? it.turn + "deg" : "";
    big.src = tries.shift();
  }
  function zoomTools(stage) {  // double-click, pinch or scroll to look closer, toward the pointer; drag to move around
    const photo = () => stage.querySelector(".photo:last-child");
    const move = (img, s, x, y) => {  // never more empty edge than the whole picture had: it cannot get lost, and the spot under the pointer stays put
      const side = items[at].turn % 180, w = side ? img.offsetHeight : img.offsetWidth, h = side ? img.offsetWidth : img.offsetHeight;
      const hold = (v, size) => { const much = size * (s - 1) / 2; return Math.max(-much, Math.min(much, v)); };
      zoom = { s, x: hold(x, w), y: hold(y, h) };
      drawZoom();
    };
    const to = (s, cx, cy) => {
      const img = photo();
      if (!img || timer) return;
      const it = items[at], most = Math.max(3, Math.min(10, 2 * Math.max(it.w, it.h) / Math.max(img.offsetWidth, img.offsetHeight)));  // closer than this is only mush
      s = Math.min(most, s);
      if (s <= 1.02) { zoom = null; return drawZoom(); }
      const old = zoom || { s: 1, x: 0, y: 0 }, mx = img.offsetLeft + img.offsetWidth / 2, my = img.offsetTop + img.offsetHeight / 2;
      move(img, s, cx - mx - (cx - mx - old.x) * s / old.s, cy - my - (cy - my - old.y) * s / old.s);
      if (s > 1.15) sharpen(img);
    };
    const glide = () => { stage.classList.add("glide"); setTimeout(() => stage.classList.remove("glide"), 220); };
    let drag = null, base = 1;
    stage.ondblclick = (e) => { if (e.target.tagName !== "VIDEO") { glide(); to(zoom ? 1 : 2.5, e.clientX, e.clientY); } };
    stage.addEventListener("wheel", (e) => {
      e.preventDefault();
      const d = Math.max(-80, Math.min(80, e.deltaY * (e.deltaMode ? 30 : 1)));  // one hard flick is not one huge jump
      if (d) to((zoom ? zoom.s : 1) * Math.exp(-d * (e.ctrlKey ? 0.01 : 0.0025)), e.clientX, e.clientY);
    }, { passive: false });
    stage.addEventListener("gesturestart", (e) => { e.preventDefault(); base = zoom ? zoom.s : 1; });
    stage.addEventListener("gesturechange", (e) => { e.preventDefault(); to(base * e.scale, e.clientX, e.clientY); });
    stage.ondragstart = (e) => e.preventDefault();
    stage.onpointerdown = (e) => { if (zoom && !e.button) { drag = { x: e.clientX - zoom.x, y: e.clientY - zoom.y }; stage.setPointerCapture(e.pointerId); e.preventDefault(); } };
    stage.onpointermove = (e) => { if (drag && zoom && photo()) move(photo(), zoom.s, e.clientX - drag.x, e.clientY - drag.y); };
    stage.onpointerup = stage.onpointercancel = () => { drag = null; };
  }
  function turn(d) {
    let to = at + d;
    if (timer) {
      while (items[to] && !lib.isPicture(items[to])) to += d;
      if (!items[to]) to = items.findIndex(lib.isPicture);
    }
    if (!items[to]) return;
    at = to;
    showPhoto();
    if (timer) setPlaying(true);
  }
  function setPlaying(yes) {
    clearTimeout(timer);
    const was = !!timer;
    timer = yes ? setTimeout(() => turn(1), 6000) : 0;
    viewer.classList.toggle("playing", yes);
    $("playKey").textContent = yes ? "Pause" : "Play slideshow";
    if (yes !== was) {
      if (yes) $("about").hidden = true;
      stageFit();
      wake();
    }
  }
  const stageFit = () => $("stage").querySelectorAll(".photo").forEach((img) => fit(img, items[at]));
  function wake() {
    viewer.classList.add("awake");
    clearTimeout(awake);
    awake = setTimeout(() => viewer.classList.remove("awake"), 2200);
  }
  function play() {
    let k = firstVisible();
    while (!lib.isPicture(grid.items[k])) k = (k + 1) % grid.items.length;
    location.hash = `#/${grid.key}/${grid.items[k].id}/play`;
  }
  function leave() {
    const it = items[at];
    location.hash = "#/" + from;
    closePhoto();
    if (grid && it && !grid.items.every((x) => (x.w >= x.h) === x.lay)) layout();
    if (grid && it) {  // come back to where they ended up, not where they started
      const b = grid.boxes.find((x) => x.it === it);
      if (b && (b.y + grid.top < scrollY + 90 || b.y + b.h + grid.top > scrollY + innerHeight)) scrollTo(0, b.y + grid.top - innerHeight / 3);
      grid.live.forEach((a) => a.remove());
      grid.live.clear();
      paint();
    }
  }
  function closePhoto() {
    clearTimeout(timer);
    timer = 0;
    viewer.hidden = true;
    viewer.innerHTML = "";
    viewer.className = "";
    if (panel.hidden) document.body.classList.remove("viewing");
  }

  // -------- addresses, keys --------
  function go() {
    if (!lib) return;
    const [key = "", id, start] = location.hash.replace(/^#\/?/, "").split("/");
    if (shown !== key) {
      if (shown !== null) scrollAt[shown] = scrollY;
      closePhoto();
      clearTimeout(heroTimer);
      grid = null;
      shown = key;
      document.body.classList.toggle("asking", key === "who");
      if (key !== "who") walk = null;
      if (!key) drawHome();
      else if (key === "who") { if (mayAsk) drawWho(); else location.replace("#/people"); }
      else if (WALLS.some(([k]) => k === key)) drawWall(key);
      else if (key.startsWith("find-")) drawFind(key);
      else drawSet(key);
      markTop();
      scrollTo(0, scrollAt[key] || 0);
      paint();
      document.title = !key ? "Family Photos" : (key.startsWith("find-") ? "Search" : (key === "who" ? [0, "Who is this?"] : WALLS.find(([k]) => k === key) || [0, titleOf(key)])[1]) + ", Family Photos";
    }
    if (id) openPhoto(id, start === "play");
    else if (!viewer.hidden) closePhoto();
  }
  addEventListener("hashchange", go);
  addEventListener("scroll", () => { requestAnimationFrame(paint); topBar.classList.toggle("over", scrollY < innerHeight * 0.5 && shown === ""); }, { passive: true });
  let resizeTimer = 0, wide = innerWidth;
  addEventListener("resize", () => {
    if (!viewer.hidden) stageFit();
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (!grid || innerWidth === wide) return paint();
      wide = innerWidth;
      const keep = grid.items[firstVisible()];
      layout();
      const b = grid.boxes.find((x) => x.it === keep);
      if (b && scrollY > 200) scrollTo(0, b.y + grid.top - 100);
    }, 150);
  });
  addEventListener("keydown", (e) => {
    if (shown === "who") return whoKey(e);
    if (!panel.hidden) { if (e.key === "Escape") closePanel(); return; }
    if (!viewer.hidden) {
      const act = { ArrowRight: () => turn(1), ArrowLeft: () => turn(-1), Escape: leave, " ": () => setPlaying(!timer), f: love }[e.key];
      if (act && !e.metaKey) { e.preventDefault(); act(); }
    } else if (e.key === "/" && e.target.tagName !== "INPUT" && $("askText")) { e.preventDefault(); $("askText").focus(); }
  });

  // -------- starting up --------
  function load(src, bad) {
    const s = document.createElement("script");
    s.src = src;
    s.onerror = () => { s.remove(); bad(); };
    s.onload = () => s.remove();
    document.head.append(s);
  }
  function problem(what) {
    page.innerHTML = `<div class="home"><section class="first"><h1>Your photos did not open</h1><p class="quiet">A piece is missing: ${esc(what)}. Close Family Photos and open it again. If this comes back, ask whoever set it up.</p></section></div>`;
  }
  const lookForNew = () => load("app/data/home.js?" + Date.now(), () => {});
  function gotHome(d) {
    if (home) {  // the check below found a newer set
      if (d.version !== home.version && !home.newer) {  // the button stays until it is used; a note alone is easily missed
        home.newer = true;
        if (lib) drawTop();
      }
      return;
    }
    home = d;
    load("app/data/" + d.catalog, () => problem(d.catalog));
    setInterval(() => { if (viewer.hidden && shown !== "who" && !document.hidden) lookForNew(); }, 300000);
  }
  function gotCatalog(d) {
    lib = Library(d, readEdits());
    if (!LOOKING && lib.learn()) save();
    askPairs();
    setInterval(() => { if (shown === "who" && !document.hidden) askPairs(); }, 30000);
    drawTop();
    if (mayAsk && host && !location.hash.replace(/^#\/?/, "") && !lib.edits.asked.length && !lib.edits.walked && whoLeft()) return location.replace("#/who");  // the first time, straight in
    go();
  }
  return { home: gotHome, catalog: gotCatalog, suggest: gotPairs, problem, tell, saved };
})();
