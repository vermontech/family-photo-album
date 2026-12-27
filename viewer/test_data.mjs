// node --test viewer/test_data.mjs
import test from "node:test";
import assert from "node:assert/strict";
import "./data.js";
const { Library, holiday, easter } = globalThis.FPData;

const steps = (rows) => rows.map((r, k) => r - (k ? rows[k - 1] : 0));
function make(edits, more = {}) {
  const pics = [ // when, flags, folder, name, camera, w, h
    ["20101225090000", 0, "Pictures/Xmas", "a.jpg", 1, 3000, 2000], ["20120704200000", 0, "Pictures/Lake House", "b.jpg", 1, 3000, 2000],
    ["20120704210000", 2, "Pictures/Lake House", "boat.mov", 0, 1920, 1080], ["20120815120000", 1, "Pictures/scans", "c.jpg", 0, 900, 1200],
    ["20131128150000", 0, "Pictures/Turkey", "d.jpg", 1, 3000, 2000], ["20131225080000", 0, "Bin", "gone.jpg", 1, 3000, 2000]];
  const col = (k) => pics.map((p) => p[k]);
  const folders = [...new Set(col(2))];
  return Library({ id: pics.map((_, k) => String(k).padStart(16, "0")).join(""), tone: "22303d".repeat(6), when: col(0), flags: col(1),
    folder: col(2).map((f) => folders.indexOf(f)), folders, name: col(3), camera: col(4), cameras: ["", "PENTAX K10D"], w: col(5), h: col(6),
    shelf: [0, 0, 0, 0, 0, 1], shelves: ["library", "bin"], score: Array(6).fill(60), copies: [1, 3, 1, 1, 1, 1], seconds: [0, 0, 9, 0, 0, 0], kb: Array(6).fill(5), gps: Array(6).fill(0),
    people: [{ id: "p1", rows: steps([0, 1]) }, { id: "p2", rows: steps([1, 4]), near: ["p1"] }, { id: "p3", rows: steps([3, 5]) }],
    subjects: [{ id: "lake", name: "Lake", rows: steps([1, 2]), best: [1] }, { id: "papers", name: "Papers", rows: steps([3]), best: [3] }],
    words: [{ id: "red dress", rows: steps([0, 4]) }, { id: "dog", rows: steps([4]) }], albums: [{ id: "xmas", name: "Xmas", rows: [0] }], ...more }, edits);
}
const names = (items) => items.map((i) => i.name);
const find = (lib, q) => names(lib.search(q).items);

test("holidays that move", () => {
  assert.deepEqual([easter(2010), easter(2024), easter(2008)], [[4, 4], [3, 31], [3, 23]]);
  assert.equal(holiday({ when: "20131128120000", flags: 0 }), "Thanksgiving");
  assert.equal(holiday({ when: "20131121120000", flags: 0 }), null);
  assert.equal(holiday({ when: "20240512120000", flags: 0 }), "Mother's Day");
  assert.equal(holiday({ when: "20101225120000", flags: 1 }), null); // a guessed date is no Christmas
});
test("words, dates, visual words and filters combine", () => {
  const lib = make();
  assert.deepEqual(find(lib, { text: "lake house 2012" }), ["b.jpg", "boat.mov"]);
  assert.deepEqual(find(lib, { text: "July 4th" }), ["b.jpg", "boat.mov"]);
  assert.deepEqual(find(lib, { text: "fourth of july" }), ["b.jpg", "boat.mov"]);
  assert.deepEqual(find(lib, { text: "red dresses" }), ["a.jpg", "d.jpg"]);
  assert.deepEqual(find(lib, { text: "red dress thanksgiving" }), ["d.jpg"]);
  assert.deepEqual(find(lib, { text: "photos of dogs" }), ["d.jpg"]);
  assert.deepEqual(find(lib, { text: "lake", kind: "Photos" }), ["b.jpg"]);
  assert.deepEqual(find(lib, { text: "", from: "2012", to: "2012", who: "p1" }), ["b.jpg"]);
  assert.deepEqual(find(lib, { text: "", who: "p1", who2: "p2" }), ["b.jpg"]);
  assert.equal(find(lib, { text: "" }).length, 5); // the bin stays out of search
});
test("a filter offers only choices that find something", () => {
  const r = make().search({ text: "", month: "7" });
  assert.deepEqual(r.tally.kind, { Photos: 1, Videos: 1 });
  assert.deepEqual(Object.keys(r.tally.month).sort(), ["11", "12", "7", "8"]); // its own list stays complete
});
test("name, join, hide, undo", () => {
  const lib = make();
  lib.setName("p2", " Ida ");
  assert.deepEqual(find(lib, { text: "ida" }), ["b.jpg", "d.jpg"]);
  const before = lib.join("p1", ["p2"]);
  assert.equal(lib.group("person-p1").name, "Ida");
  assert.equal(lib.group("person-p2").id, "p1"); // an old address still opens
  assert.deepEqual(names(lib.pick("person-p1")), ["a.jpg", "b.jpg", "d.jpg"]); // b.jpg once
  assert.deepEqual(lib.group("person-p1").near, []);
  lib.join("p3", ["p1"]); // a chain: p2 -> p1 -> p3
  assert.equal(lib.rootOf("p2"), "p3");
  assert.equal(lib.group("person-p3").name, "Ida");
  lib.restore(before);
  assert.equal(lib.people.length, 3);
  assert.equal(lib.people[0].name, "Ida");
  lib.hide("p3", true);
  assert.equal(lib.people.length, 2);
  assert.equal(lib.hiddenPeople[0].id, "p3");
  assert.equal(lib.all[3].people.length, 0);
});
test("joining in a circle does not hang", () => {
  const lib = make({ same: { p1: "p2", p2: "p1" } });
  assert.ok(lib.people.length >= 1);
});
test("edits for people the computer no longer has are kept and harmless", () => {
  const lib = make({ names: { p9: "Zed" }, same: { p1: "p9" }, loved: ["ffffffffffffffff"] });
  assert.equal(lib.group("person-p1").items.length, 2);
  assert.equal(lib.group("person-p1").name, "Zed"); // joined into a person who is gone: their name survives
});
test("favorites", () => {
  const lib = make();
  lib.love(lib.all[1].id, true);
  assert.deepEqual(names(lib.pick("loved-all")), ["b.jpg"]);
  assert.deepEqual(find(lib, { text: "", loved: "Favorites" }), ["b.jpg"]);
  lib.love(lib.all[1].id, false);
  assert.equal(lib.pick("loved-all").length, 0);
});
test("today reaches for the nearest days when the day itself is empty", () => {
  const lib = make();
  assert.equal(lib.today(new Date(2026, 11, 25)).exact, true);
  assert.deepEqual(lib.today(new Date(2026, 11, 25)).years.map((y) => y.year), [2010]);
  assert.equal(lib.today(new Date(2026, 6, 6)).exact, false);
  assert.equal(lib.today(new Date(2026, 1, 20)), null);
});
test("papers never stand for a group, and a missing wall is empty", () => {
  const lib = make();
  assert.equal(lib.cover(lib.years[1]).name, "b.jpg");
  assert.deepEqual(lib.places, []);
  assert.deepEqual(lib.suggest("la", 5).map((g) => g.name), ["Lake"]);
});
test("no people, subjects or words yet", () => {
  const lib = make(undefined, { people: undefined, subjects: undefined, words: undefined });
  assert.deepEqual(find(lib, { text: "lake" }), ["b.jpg", "boat.mov"]);
});
test("turning a picture swaps its sides and is undone by three more turns", () => {
  const lib = make(), it = lib.all[1];
  const before = lib.turn(it.id);
  assert.deepEqual([it.w, it.h, it.turn], [2000, 3000, 90]);
  lib.restore(before);
  assert.deepEqual([it.w, it.h, it.turn], [3000, 2000, 0]);
  for (let k = 0; k < 4; k++) lib.turn(it.id);
  assert.deepEqual(lib.edits.turned, {});
});
test("edits saved by an older version still open", () => {
  const lib = make({ names: { p1: "Ida" } });
  lib.love(lib.all[0].id, true);
  assert.equal(lib.loved.length, 1);
});
test("a listing photo is work unless someone known is in it", () => {
  const lib = make(undefined, { subjects: [{ id: "houses", name: "Houses", rows: steps([0, 1, 4]) }], people: [{ id: "p1", rows: [0] }] });
  assert.deepEqual(names(lib.mine.filter(lib.isWork)), ["b.jpg", "d.jpg"]);
  assert.equal(lib.cover(lib.years[1]).name, "c.jpg");
});
test("a photo from a camera stands for a year before a slightly prettier logo; a favorite beats both", () => {
  const more = { people: [], subjects: [], camera: [1, 1, 0, 0, 0, 1], score: [50, 50, 0, 50, 65, 50] };
  const lib = make(undefined, { ...more, when: ["20130101090000", "20120704200000", "20120704210000", "20120815120000", "20131128150000", "20131225080000"] });
  assert.equal(lib.cover(lib.years.find((y) => y.id === "2013")).name, "a.jpg");
  lib.love(lib.all.find((i) => i.name === "d.jpg").id, true);
  assert.equal(lib.cover(lib.years.find((y) => y.id === "2013")).name, "d.jpg");
});
test("no wall ever shows a paper or a picture nobody has judged: cover, hover and first page", () => {
  const lib = make(undefined, { people: [], score: [8, 90, 0, 60, 0, 90] });
  const album = lib.albums[0], every = [...lib.years, ...lib.albums, ...lib.subjects, ...lib.holidays];
  assert.deepEqual(names(album.items), ["a.jpg"]);
  assert.equal(lib.cover(album), null);  // the tax form: alone in its album, scored 8
  assert.deepEqual(lib.skim(album, 18), []);
  assert.equal(lib.cover(lib.subjects.find((g) => g.id === "papers")), null);
  const seen = every.flatMap((g) => [...names(lib.skim(g, 18)), (lib.cover(g) || {}).name]);
  assert.deepEqual(seen.filter((n) => ["a.jpg", "c.jpg", "d.jpg"].includes(n)), []);
  assert.equal(lib.today(new Date(2026, 11, 20)), null);
  assert.deepEqual(names(lib.pick("album-xmas")), ["a.jpg"]);  // can still be opened
});
test("the computer turns a sideways photo; a person's Rotate wins, also back to not turned", () => {
  const id = "0".repeat(15) + "1", lib = make(undefined, { turns: { [id]: 270 } }), it = lib.byId.get(id);
  assert.deepEqual([it.turn, it.w, it.h], [270, 2000, 3000]);
  lib.turn(id);
  assert.deepEqual([it.turn, lib.edits.turned[id]], [0, 0]);
  for (let k = 0; k < 3; k++) lib.turn(id);
  assert.deepEqual([it.turn, lib.edits.turned], [270, {}]);
});
test("lookalikes stand together until somebody joins them, says no, or names them apart", () => {
  const people = [{ id: "p1", rows: [0, 1], likely: ["p3", "p4"] }, { id: "p2", rows: [1, 3] }, { id: "p3", rows: [4], likely: ["p1"] }, { id: "p4", rows: [3], likely: ["p1"] }];
  const ids = (lib) => lib.lookalikes().map((row) => row.map((g) => g.id).join("+"));
  const lib = make(undefined, { people });
  assert.deepEqual(ids(lib), ["p1+p3+p4", "p2"]);
  let before = lib.join("p1", ["p3"]);
  assert.deepEqual(ids(lib), ["p1+p4", "p2"]);
  lib.restore(before);
  before = lib.notSame(["p1", "p3", "p4"]);
  assert.deepEqual(ids(lib).sort(), ["p1", "p2", "p3", "p4"]);
  lib.restore(before);
  lib.setName("p1", "Ida"); lib.setName("p3", "Bea");
  assert.deepEqual(ids(lib).filter((r) => r.includes("p3")), ["p3"]);
  lib.hide("p4", true);
  assert.ok(!ids(lib).join(" ").includes("p4"));
});
test("edits from before 'Not the same' existed still open", () => {
  const lib = make({ names: {}, same: {}, hidden: [], loved: [], turned: {} });
  lib.notSame(["p1", "p2"]);
  assert.deepEqual(lib.edits.apart, ["p1 p2"]);
});

test("a video obeys the same privacy line, and a build with no scores shows nothing on a wall", () => {
  const walls = (lib) => [...lib.years, ...lib.albums, ...lib.subjects, ...lib.holidays]
    .flatMap((g) => [...names(lib.skim(g, 18)), (lib.cover(g) || {}).name]).filter(Boolean);
  assert.ok(!walls(make(undefined, { score: [90, 0, 8, 0, 90, 90] })).includes("boat.mov"));  // a filmed form, scored 8
  assert.ok(walls(make(undefined, { score: [90, 0, 80, 0, 90, 90] })).includes("boat.mov"));
  assert.deepEqual(walls(make(undefined, { score: undefined })), []);
});

test("a family picture that lost its camera tag beats horses that kept theirs; a tiny file does not beat a full one from a camera", () => {
  const year = (more) => { const lib = make(undefined, { people: [], subjects: [], ...more }); return lib.cover(lib.years.find((g) => String(g.name) === "2012")).name; };
  assert.equal(year({ camera: [1, 1, 0, 0, 1, 1], score: [60, 93, 0, 100, 60, 60] }), "c.jpg");
  assert.equal(year({ camera: [1, 1, 0, 1, 1, 1], score: [60, 82, 0, 65, 60, 60], w: [3000, 350, 1920, 640, 3000, 3000], h: [2000, 233, 1080, 480, 2000, 2000] }), "c.jpg");
});

test("a tile is cropped around the faces: high, low, too tall a group, turned, and no faces known", () => {
  const id = (n) => String(n).padStart(16, "0");
  const w = [600, 600, 1920, 600, 3000, 3000], h = [900, 900, 1080, 900, 2000, 2000];
  const lib = make(undefined, { w, h, focus: { [id(0)]: [5, 25], [id(1)]: [55, 95], [id(3)]: [10, 90], [id(4)]: [40, 50] } });
  const it = (n) => lib.all.find((i) => i.id === id(n)), tile = 8 / 5;
  const shown = (n) => { const f = it(n).h ? it(n).w / it(n).h / tile : 1, top = lib.crop(it(n), tile) / 100 * (1 - f); return [top * 100, (top + f) * 100]; };
  assert.ok(shown(0)[0] <= 5 && shown(0)[1] >= 25);   // the wedding couple keep their heads
  assert.ok(shown(1)[0] <= 55.5 && shown(1)[1] >= 94.5);  // the person in front keeps the same face
  assert.ok(shown(3)[0] <= 10 && shown(3)[0] >= 0);   // more faces than fit: from the top one down
  assert.equal(lib.crop(it(2), tile), null);          // no faces known: the style sheet decides
  assert.equal(lib.crop({ ...it(0), turn: 90 }, tile), null);
  assert.equal(make().crop(it(0), tile), null);       // an older build has no focus at all
});

test("an album with known people in it is a family album; one face in a house listing is not", () => {
  const id = (n) => String(n).padStart(16, "0"), g = (n, known, faces) => ({ items: Array.from({ length: n }, (_, k) => ({ id: id(k), people: k < known ? [{}] : [] })), faces });
  const lib = make(undefined, { focus: { [id(0)]: [10, 30], [id(1)]: [10, 30] } });
  assert.equal(lib.isFamily(g(20, 5)), true);
  assert.equal(lib.isFamily(g(500, 9)), true);    // a big trip: a small share, but plenty of them
  assert.equal(lib.isFamily(g(8, 0)), true);      // faces nobody has sorted yet count too
  assert.equal(lib.isFamily(g(58, 0)), false);
  assert.equal(make().isFamily(g(3, 0)), false);
  assert.equal(lib.isFamily({ items: [] }), false);
});

test("a cover whose faces fit the tile beats one that must cut a face", () => {
  const id = (n) => String(n).padStart(16, "0");
  const base = { people: [], subjects: [], camera: [1, 1, 0, 1, 1, 1], score: [60, 95, 0, 90, 60, 60], w: [3000, 960, 1920, 960, 3000, 3000], h: [2000, 1280, 1080, 1280, 2000, 2000] };
  const cover = (focus) => { const lib = make(undefined, { ...base, focus }); return lib.cover(lib.years.find((g) => String(g.name) === "2012")).name; };
  assert.equal(cover({ [id(1)]: [25, 93], [id(3)]: [30, 60] }), "c.jpg");
  assert.equal(cover({ [id(1)]: [30, 60], [id(3)]: [25, 93] }), "b.jpg");
});

test("two folders with exactly the same pictures are one album on the wall", () => {
  const lib = make(undefined, { albums: [{ id: "a", name: "Garden club", rows: [0, 1] }, { id: "b", name: "Garden Club Photos", rows: [0, 1] }, { id: "c", name: "Lake", rows: [1] }] });
  assert.deepEqual(lib.albumsOnce().map((g) => g.name), ["Garden club", "Lake"]);
  assert.equal(lib.albums.length, 3);  // both can still be opened and found
});

test("the same picture saved twice shows once, but no list loses its only copy", () => {
  const id = (n) => String(n).padStart(16, "0");
  const lib = make({ loved: [id(1)] }, { twins: { [id(1)]: id(0), [id(3)]: "gone" }, when: ["20120704200000", "20120704200000", "20120704210000", "20120815120000", "20131128150000", "20131225080000"],
    people: [{ id: "p1", rows: steps([0, 1]) }, { id: "p2", rows: steps([1, 4]) }],
    albums: [{ id: "both", name: "Both", rows: steps([0, 1]) }, { id: "copy", name: "Copy", rows: [1] }] });
  assert.deepEqual(names(lib.pick("person-p1")), ["a.jpg"]);           // both copies there: the better one
  assert.deepEqual(names(lib.pick("person-p2")), ["b.jpg", "d.jpg"]);  // only the copy there: it stays
  assert.deepEqual(lib.albums.map((g) => names(g.items)), [["a.jpg"], ["b.jpg"]]);
  assert.deepEqual(names(lib.pick("loved-all")), ["b.jpg"]);               // the one somebody picked stays picked
  assert.deepEqual(names(lib.years.find((g) => g.name === "2012").items), ["a.jpg", "boat.mov", "c.jpg"]);
  assert.deepEqual(names(lib.pick("date-20120704")), ["a.jpg", "boat.mov"]);
  const all = lib.search({});
  assert.deepEqual(names(all.items), ["a.jpg", "boat.mov", "c.jpg", "d.jpg"]);
  assert.equal(all.tally.from[2012], 3);                               // the number beside a choice is what comes up
  assert.deepEqual(names(lib.search({ album: "copy" }).items), ["b.jpg"]);
});

test("names given in the catalogue show and lead; what the family types always wins", () => {
  const people = [{ id: "p1", name: "Gwen", rows: steps([0]) }, { id: "p2", name: "Frank", rows: steps([1]) }, { id: "p3", rows: steps([0, 1, 2]) }, { id: "p4", rows: steps([0, 1]) }];
  const wall = (lib) => lib.people.map((g) => g.name || g.id);
  assert.deepEqual(wall(make(undefined, { people })), ["Gwen", "Frank", "p3", "p4"]);
  assert.deepEqual(find(make(undefined, { people }), { text: "frank" }), ["b.jpg"]);
  const lib = make({ names: { p1: "Ida", p3: "Ned" } }, { people });
  assert.deepEqual(wall(lib), ["Ida", "Frank", "Ned", "p4"]);
  const before = lib.setName("p2", "");                 // emptied by hand: it stays empty
  assert.equal(lib.group("person-p2").name, "");
  lib.restore(before); assert.equal(lib.group("person-p2").name, "Frank");
  lib.join("p4", ["p2"]);                               // a nameless pile takes the given name along
  assert.equal(lib.group("person-p4").name, "Frank");
  lib.join("p1", ["p4"]); assert.equal(lib.group("person-p1").name, "Ida");
});

test("two lesser copies without the best one in the list: still only one shows", () => {
  const id = (n) => String(n).padStart(16, "0");
  const lib = make(undefined, { twins: { [id(1)]: id(0), [id(3)]: id(0) }, people: [{ id: "p1", rows: steps([1, 3, 4]) }, { id: "p2", rows: steps([0, 1, 3]) }] });
  assert.deepEqual(names(lib.pick("person-p1")), ["b.jpg", "d.jpg"]);  // b (3000 wide) over c (900 wide)
  assert.deepEqual(names(lib.pick("person-p2")), ["a.jpg"]);
});

// ---- the "Who is this?" walk ----
const crowd = (over = {}) => ({ people: [
  { id: "p1", name: "Gwen", rows: steps([0, 1, 3, 4]) }, { id: "p2", name: "Frank", rows: steps([1, 3]) }, { id: "p3", name: "Hugo", rows: steps([4]) },
  { id: "p4", rows: steps([0, 1, 4]) }, { id: "p5", rows: steps([3, 4]) }, { id: "p6", rows: steps([0]) }], ...over });
const line = (lib) => lib.asking().map((x) => x.id + (x.confirm ? "?" + x.confirm : ""));
const again = (lib, over) => make(JSON.parse(JSON.stringify(lib.edits)), crowd(over));  // quit, and open again from the file

test("walk: the three given names are asked first, then the biggest; every answer survives a restart", () => {
  let lib = make(undefined, crowd());
  assert.deepEqual(line(lib), ["p1?Gwen", "p2?Frank", "p3?Hugo", "p4", "p5", "p6"]);
  lib.answer("p1", { yes: true });
  lib = again(lib);
  assert.deepEqual(line(lib), ["p2?Frank", "p3?Hugo", "p4", "p5", "p6"]);
  assert.equal(lib.edits.names.p1, "Gwen");  // a person's word now, whatever the computer thinks later
  assert.equal(again(lib, { people: crowd().people.map((p) => ({ ...p, name: "" })) }).group("person-p1").name, "Gwen");
  lib.answer("p4", { name: " Ned " });
  assert.equal(again(lib).group("person-p4").name, "Ned");
  assert.deepEqual(find(again(lib), { text: "ned" }), ["a.jpg", "b.jpg", "d.jpg"]);
  assert.deepEqual([lib.progress().done, lib.progress().of], [2, 6]);
});

test("walk: Frank and Hugo the wrong way round is one answer, and the other one is asked again", () => {
  const lib = make(undefined, crowd());
  lib.answer("p1", { yes: true });
  lib.answer("p2", { name: "hugo" });
  assert.deepEqual([lib.group("person-p2").name, lib.group("person-p3").name], ["Hugo", "Frank"]);
  assert.deepEqual(line(again(lib)), ["p3?Frank", "p4", "p5", "p6"]);
  lib.answer("p3", { yes: true });
  assert.deepEqual(line(lib), ["p4", "p5", "p6"]);
  lib.answer("p4", { name: "Hugo" });  // confirmed by now: this is Hugo once more, no swap
  assert.equal(lib.group("person-p4").id, "p2");
});

test("walk: a name already used joins; same as the last one joins; hide hides", () => {
  let lib = make(undefined, crowd());
  lib.answer("p4", { name: "Ned" });
  lib.answer("p5", { name: "ned" });
  assert.equal(lib.group("person-p5").id, "p4");
  assert.deepEqual(names(lib.group("person-p4").items), ["a.jpg", "b.jpg", "c.jpg", "d.jpg"]);
  assert.equal(lib.lastAsked(), "p5");
  lib.answer("p6", { same: "p5" });
  lib = again(lib);
  assert.equal(lib.group("person-p6").name, "Ned");
  lib.answer("p6", { hide: true });     // changed their mind: out of Ned, and hidden
  lib = again(lib);
  assert.deepEqual([lib.edits.same.p6, lib.hiddenPeople.map((g) => g.id).join()], [undefined, "p6"]);
  assert.equal(lib.group("person-p4").items.length, 4);
});

test("walk: not sure comes back at the end; back changes one answer and leaves the others", () => {
  let lib = make(undefined, crowd());
  lib.answer("p1", { yes: true }); lib.answer("p2", { yes: true }); lib.answer("p3", { yes: true });
  lib.answer("p4", { later: true });
  lib = again(lib);
  assert.deepEqual(line(lib), ["p5", "p6", "p4"]);
  lib.answer("p5", { name: "Quinn" }); lib.answer("p6", { name: "Ida" });
  assert.deepEqual(lib.edits.asked, ["p1", "p2", "p3", "p4", "p5", "p6"]);
  assert.deepEqual(lib.said("p5"), { name: "Quinn" });
  lib.answer("p5", { name: "Ned" });
  assert.deepEqual([lib.group("person-p5").name, lib.group("person-p6").name], ["Ned", "Ida"]);
  assert.deepEqual(line(lib), ["p4"]);
  assert.deepEqual(line({ asking: () => lib.asking(new Set(["p4"])) }), []);
  lib.answer("p2", { no: true, later: true });  // "no, somebody else", then not sure: the wrong name goes
  assert.equal(again(lib).group("person-p2").name, "");
});

test("walk: answers find their person again when a new faces run changed the numbers", () => {
  let lib = make(undefined, crowd());
  lib.answer("p4", { name: "Ned" }); lib.answer("p5", { name: "ned" }); lib.answer("p6", { hide: true });
  const moved = [{ id: "p1", name: "Gwen", rows: steps([3]) }, { id: "p90", rows: steps([0, 1, 4]) }, { id: "p5", rows: steps([3, 4]) }];
  lib = again(lib, { people: moved });
  assert.equal(lib.group("person-p90").name, "Ned");
  assert.equal(lib.group("person-p5").id, "p90");           // still joined
  lib = again(lib, { people: [{ id: "p5", rows: steps([3]) }] });  // Ned's own number is gone and nobody looks like it
  assert.equal(lib.group("person-p5").name, "Ned");
  const none = again(lib, { people: [] });                  // a catalogue without people loses nothing
  assert.equal(again(none).edits.names.p4, "Ned");
});

test("walk: going back still works after a new faces run took a number away", () => {
  let lib = make(undefined, crowd());
  lib.answer("p4", { name: "Ned" }); lib.answer("p6", { name: "Quinn" });
  lib = again(lib, { people: [{ id: "p90", rows: steps([0, 1]) }, { id: "p6", rows: steps([5]) }] });
  assert.ok(lib.edits.asked.length && lib.edits.asked.every((id) => lib.group("person-" + id)), lib.edits.asked.join());
});

test("walk: a name typed before the walk existed is made findable at the first start", () => {
  const lib = make({ names: { p4: "Ned" } }, crowd());
  assert.equal(lib.learn(), true);
  assert.ok(lib.edits.seen.p4.length);
  assert.equal(lib.learn(), false);
});

test("walk: the pictures chosen by the faces run are used, private papers never", () => {
  const d = crowd(), lib0 = make(undefined, d), g0 = lib0.one("p4"), ids = g0.items.map((it) => it.id);
  d.people.find((p) => p.id === "p4").walk = [ids[ids.length - 1]];
  const lib = make(undefined, d);
  assert.equal(lib.sample(lib.one("p4"), 6)[0].id, ids[ids.length - 1]);
  lib.fitForWall = () => false;
  assert.deepEqual(lib.sample(lib.one("p4"), 6), []);
});

test("walk: two people always in the same pictures: a new number still finds the right one", () => {
  const pair = (a, b) => ({ people: [{ id: a, rows: steps([0, 1, 3, 4]) }, { id: b, rows: steps([0, 1, 3]) }] });
  let lib = make(undefined, pair("p1", "p2"));
  lib.answer("p2", { name: "Quinn" });
  lib = make(JSON.parse(JSON.stringify(lib.edits)), pair("q1", "q2"));
  assert.deepEqual([lib.group("person-q2").name, lib.group("person-q1").name], ["Quinn", ""]);
});

test("walk: suggestions as they type; a half-typed known name is never saved by accident", () => {
  const lib = make(undefined, crowd());
  lib.answer("p1", { yes: true });
  lib.answer("p4", { name: "Olga Ida Pia" });
  const said = (text) => { const o = lib.offers("p5", text); return [o.hits.map((g) => g.name).join(), o.exact ? o.exact.name : "", o.half]; };
  assert.deepEqual(said("olg"), ["Olga Ida Pia", "", true]);      // Enter must ask once more
  assert.deepEqual(said("ida p"), ["Olga Ida Pia", "", true]);    // any word starts it
  assert.deepEqual(said(" olga ida PIA "), ["Olga Ida Pia", "Olga Ida Pia", false]);
  assert.deepEqual(said("Zoe"), ["", "", false]);                   // a new name saves at once
  assert.equal(lib.offers("p5", "").half, false);
  assert.ok(lib.offers("p5", "").hits.length >= 2);                 // nothing typed: the names in use
  assert.ok(!lib.offers("p4", "olg").hits.length);                  // never offers the person on the screen
});

// ---- suggestions: "Is this Ned?", from the names already given ----
const at = (n) => String(n).padStart(16, "0");
const hint = (id, like, name = "", pics) => ({ id, like, name, score: 0.6, ...(pics ? { pics } : {}) });
const quick = (lib, skipped) => lib.suggested(skipped).map((x) => `${x.id}=${x.like}`);
function named() {  // Gwen, Frank and Hugo settled, p4 = Ned; p5 and p6 open
  const lib = make(undefined, crowd());
  ["p1", "p2", "p3"].forEach((id) => lib.answer(id, { yes: true }));
  lib.answer("p4", { name: "Ned" });
  return lib;
}

test("suggest: strongest first, ahead of the type-a-name people, and nobody is counted twice", () => {
  const lib = named();
  lib.takePairs({ round: 1, suggest: [hint("p6", "p4", "Ned"), hint("p5", "p1", "Gwen"), hint("p6", "p1", "Gwen")] });
  assert.deepEqual(quick(lib), ["p6=p4", "p5=p1"]);
  assert.deepEqual(line(lib), ["p6?Ned", "p5?Gwen"]);
  assert.equal(lib.progress().done, 4);                    // nothing is named by a suggestion
  assert.equal(lib.group("person-p6").name, "");
});

test("suggest: the names from the catalogue are still confirmed first", () => {
  const lib = make(undefined, crowd());
  lib.answer("p4", { name: "Ned" });
  lib.takePairs({ round: 1, suggest: [hint("p6", "p4", "Ned"), hint("p5", "p1", "Gwen")] });
  assert.deepEqual(line(lib), ["p1?Gwen", "p2?Frank", "p3?Hugo", "p6?Ned", "p5"]);  // Gwen is not confirmed: no question about Gwen yet
});

test("suggest: yes joins, no is never asked again, both survive a restart", () => {
  let lib = named();
  const round = { round: 1, suggest: [hint("p6", "p4", "Ned"), hint("p5", "p4", "Ned")] };
  lib.takePairs(round);
  lib.answer("p6", { same: "p4" });
  assert.equal(lib.group("person-p6").id, "p4");
  lib.notThis("p5", "p4");
  assert.deepEqual(lib.edits.apart, ["p4 p5"]);
  assert.equal(lib.lastAsked(), "p5");
  lib = again(lib);
  lib.takePairs(round);
  assert.deepEqual(quick(lib), []);
  assert.deepEqual(line(lib), ["p5"]);                     // still nameless: comes back as "Who is this?"
  lib.takePairs({ round: 2, suggest: [hint("p5", "p6", "Ned"), hint("p5", "p1", "Gwen")] });  // p6 is Ned too: the no counts for all of Ned
  assert.deepEqual(quick(lib), ["p5=p1"]);
});

test("suggest: a changed mind, both ways", () => {
  const lib = named();
  lib.takePairs({ round: 1, suggest: [hint("p5", "p4", "Ned")] });
  lib.notThis("p5", "p4");
  lib.answer("p5", { name: "ned" });                       // typed the name after all: the no is gone
  assert.deepEqual([lib.group("person-p5").id, lib.edits.apart.length], ["p4", 0]);
  lib.notThis("p5", "p4");
  assert.deepEqual([lib.group("person-p5").id, lib.group("person-p5").name, lib.edits.apart], ["p5", "", ["p4 p5"]]);
  assert.equal(lib.group("person-p4").name, "Ned");
});

test("suggest: two piles without a name can be joined, and are then asked for one name", () => {
  const lib = named();
  lib.takePairs({ round: 1, suggest: [hint("p5", "p6")] });
  assert.deepEqual(line(lib), ["p5", "p6"]);
  lib.answer("p5", { same: "p6" });
  assert.deepEqual(line(lib), ["p6"]);
  lib.answer("p6", { name: "Quinn" });
  assert.equal(lib.group("person-p5").name, "Quinn");
});

test("suggest: whatever a person said wins over the file", () => {
  const lib = named();
  lib.answer("p6", { hide: true });
  lib.takePairs({ round: 1, suggest: [hint("p6", "p4", "Ned"), hint("p5", "p6"), hint("p4", "p1", "Gwen"), hint("p5", "p4", "Bill"), hint("p5", "p5"), hint("zz", "p4", "Ned"), hint("p5", "zz")] });
  assert.deepEqual(quick(lib), []);                        // hidden, already named, a name since changed, itself, unknown
  assert.deepEqual(line(lib), ["p5"]);
  lib.takePairs({ round: 2, suggest: [hint("p4", "p5", "")] });
  assert.deepEqual(quick(lib), ["p5=p4"]);                 // the named one is always the one compared with
});

test("suggest: a file made for other person numbers is not believed", () => {
  const lib = named();
  lib.takePairs({ round: 1, suggest: [hint("p6", "p4", "Ned", [at(3), at(1)]), hint("p5", "p4", "Ned", [at(3), at(1)])] });
  assert.deepEqual(quick(lib), ["p5=p4"]);                 // p6 does not hold picture 3
});

test("suggest: skipped waits for the next sitting; someone marked not sure is asked with the suggestion", () => {
  const lib = named();
  lib.answer("p5", { later: true });
  lib.takePairs({ round: 1, suggest: [hint("p5", "p4", "Ned")] });
  assert.deepEqual(line(lib), ["p5?Ned", "p6"]);
  assert.deepEqual(quick(lib, new Set(["p4 p5"])), []);
  assert.deepEqual(lib.asking(new Set(), new Set(["p4 p5"])).map((x) => x.id), ["p6", "p5"]);
  assert.deepEqual(lib.asking(new Set(["p5"])).map((x) => x.id), ["p5", "p6"]);  // skipped twice by name, but a yes or no is a new question
});

test("suggest: a new round or a broken file changes no answer", () => {
  const lib = named(), before = JSON.stringify(lib.edits);
  assert.equal(lib.takePairs({ round: 1, suggest: [hint("p5", "p4", "Ned")] }), true);
  assert.equal(lib.takePairs({ round: 1, suggest: [hint("p5", "p4", "Ned")] }), false);  // the same again: nothing new
  for (const bad of [undefined, null, {}, { round: 2 }, { round: 2, suggest: "x" }, { round: 2, suggest: [null, 5, {}] }]) lib.takePairs(bad);
  assert.equal(JSON.stringify(lib.edits), before);
  assert.deepEqual(line(lib), ["p5", "p6"]);
  assert.equal(lib.takePairs({ round: 1, suggest: [hint("p6", "p4", "Ned")] }), true);  // a counter that started over still counts as new
});

test("suggest: a no still holds after a faces run changed the number", () => {
  let lib = named();
  lib.notThis("p5", "p4");
  lib = again(lib, { people: [...crowd().people.filter((p) => p.id !== "p5"), { id: "p77", rows: steps([3, 4]) }] });
  assert.deepEqual(lib.edits.apart, ["p4 p77"]);
});

// -------- a copy on the Desktop, and what names make possible --------
const crew = (edits, more = {}) => make(edits, { people: [{ id: "p1", rows: steps([0, 1, 2]) }, { id: "p2", rows: steps([1, 2, 4]) }, { id: "p3", rows: steps([2, 3]) }], ...more });

test("desktop name: the date and who is in it, in words", () => {
  const at2 = (lib, n) => lib.deskName(lib.all[n]);
  assert.equal(at2(make(), 2), "July 4, 2012");                                           // nobody named, no album: no guess of the computer in a file name
  assert.equal(at2(crew({ names: { p1: "Ida" } }), 2), "July 4, 2012 - Ida");
  assert.equal(at2(crew({ names: { p1: "Ida", p2: "Ned" } }), 2), "July 4, 2012 - Ida and Ned");
  assert.equal(at2(crew({ names: { p1: "Ida", p2: "Ned", p3: "Quinn" } }), 2), "July 4, 2012 - Ida, Ned and others");
  assert.equal(at2(crew({ names: { p3: "Quinn" } }), 3), "Around August 2012 - Quinn");       // a guessed date is not claimed
  assert.equal(at2(make(), 0), "December 25, 2010 - Xmas");                               // the album
  assert.equal(at2(make(), 4), "November 28, 2013");
});
test("desktop name: a hidden person is not named, and no name can leave the Desktop folder", () => {
  assert.equal(crew({ names: { p1: "Ida" }, hidden: ["p1"] }).deskName(crew().all[2]), "July 4, 2012");
  const lib = crew({ names: { p1: "../../A/B:C\\D\n" } });
  assert.doesNotMatch(lib.deskName(lib.all[2]), /[\/\\:\n]/);
  assert.ok(crew({ names: { p1: "x".repeat(400) } }).deskName(lib.all[2]).length <= 120);
});
test("videos of one person", () => {
  const lib = crew({ names: { p1: "Ida" } });
  assert.deepEqual(names(lib.pick("videos-p1")), ["boat.mov"]);
  assert.deepEqual(names(lib.pick("videos-all")), ["boat.mov"]);
  assert.deepEqual(names(make().pick("videos-p1")), []);
  assert.deepEqual(names(crew({ same: { p3: "p1" } }).pick("videos-p3")), ["boat.mov"]);  // joined: the address of either works
});
test("typing a name and a year offers exactly that, and the videos of that person", () => {
  const lib = crew({ names: { p1: "Ida", p2: "Ned" } });
  assert.deepEqual(lib.quick("ida 2012"), [{ who: "p1", key: "find-who=p1&from=2012&to=2012", name: "Ida in 2012", n: 2 }]);
  assert.deepEqual(lib.quick("2012 id"), lib.quick("ida 2012"));
  assert.deepEqual(names(lib.search(lib.readQuery(lib.quick("ida 2012")[0].key)).items), ["b.jpg", "boat.mov"]);  // the offer keeps its promise
  assert.deepEqual(lib.quick("ida"), [{ who: "p1", key: "videos-p1", name: "Videos of Ida", n: 1 }]);
  assert.deepEqual(lib.quick("ida 1999"), []);
  assert.deepEqual(lib.quick("2012"), []);
  assert.deepEqual(lib.quick(""), []);
  assert.deepEqual(crew({ names: { p1: "Ida" }, hidden: ["p1"] }).quick("ida 2012"), []);
});
test("typing two names offers the pictures of both together", () => {
  const lib = crew({ names: { p1: "Ida", p2: "Ned" } });
  const both = [{ who: "p1", key: "find-who=p1&who2=p2", name: "Ida and Ned together", n: 2 }];
  assert.deepEqual(lib.quick("ida ned"), both);
  assert.deepEqual(lib.quick("ida and ne"), both);
  assert.deepEqual(names(lib.search(lib.readQuery(both[0].key)).items), ["b.jpg", "boat.mov"]);
  assert.deepEqual(lib.quick("ida ida"), []);
  assert.deepEqual(lib.quick("ida quinn"), []);
  assert.deepEqual(crew({ names: { p1: "Olga Ida", p2: "Ned" } }).quick("olga ida").map((x) => x.name), ["Videos of Olga Ida"]);  // one name of two words
});

// -------- pictures whose date is only the file's or the scanner's --------
const at16 = (n) => String(n).padStart(16, "0");
const loose = (edits, more = {}) => crew(edits, { undated: { old: [at16(3)], unknown: [at16(4)] }, ...more });
test("undated: out of the years, into their own two doors, nothing lost", () => {
  const lib = loose({ names: { p1: "Ida" } });
  assert.deepEqual(lib.years.map((g) => g.id), ["2010", "2012"]);
  assert.deepEqual(lib.years.flatMap((g) => names(g.items)).sort(), ["a.jpg", "b.jpg", "boat.mov"]);
  assert.deepEqual(names(lib.pick("undated-old")), ["c.jpg"]);
  assert.deepEqual(names(lib.pick("undated-unknown")), ["d.jpg"]);
  assert.equal(lib.group("undated-old").name, "Old photos");
  assert.equal(lib.keyOf(lib.undated[0]), "undated-old");
  assert.equal(find(lib, { text: "" }).length, 5);
  assert.deepEqual(make().undated, []);  // an older catalogue: nothing changes
  assert.equal(make().years.length, 3);
});
test("undated: no made-up year, month, holiday or file name anywhere", () => {
  const lib = loose({ names: { p2: "Ned", p3: "Quinn" } }), d = lib.all[4];
  assert.equal(d.holiday, null);  // the 28th of November 2013 was Thanksgiving
  assert.deepEqual(find(lib, { text: "2013" }), []);
  assert.deepEqual(find(lib, { text: "november" }), []);
  assert.deepEqual(find(lib, { text: "", from: "2013" }), []);
  assert.deepEqual(find(lib, { text: "", to: "2013" }).includes("d.jpg"), false);
  assert.deepEqual(lib.quick("ned 2013"), []);
  assert.deepEqual(names(lib.pick("date-20131128")), []);
  assert.equal(lib.deskName(d), "No date - Ned");
  assert.equal(lib.deskName(lib.all[3]), "Old photo - Quinn");
  assert.deepEqual(names(lib.pick("person-p2")), ["b.jpg", "boat.mov", "d.jpg"]);  // still on the person's page
});
test("undated: a second copy follows the better one, so it does not bring the year back", () => {
  const lib = loose({}, { undated: { old: [at16(3)], unknown: [] }, twins: { [at16(1)]: at16(3) } });
  assert.deepEqual(names(lib.group("year-2012").items), ["boat.mov"]);
  assert.deepEqual(names(lib.pick("undated-old")), ["c.jpg"]);
});
test("undated: sorted by person, each picture once, the rest after them", () => {
  const all = { people: [{ id: "p1", rows: steps([0, 1, 3]) }, { id: "p2", rows: steps([1, 2, 3]) }, { id: "p3", rows: steps([4]) }], undated: { old: [0, 1, 2, 3, 4].map(at16), unknown: [] } };
  const parts = (e) => { const lib = make(e, all); return lib.byPerson(lib.pick("undated-old"), 1).map((g) => [g.name, names(g.items).join(" ")]); };
  assert.deepEqual(parts({ names: { p1: "Ida", p2: "Ned" } }), [["Ida", "a.jpg b.jpg c.jpg"], ["Ned", "boat.mov"], ["Not named yet", "d.jpg"]]);
  assert.deepEqual(parts({ names: { p1: "Ida" }, hidden: ["p2", "p3"] }), [["Ida", "a.jpg b.jpg c.jpg"], ["Everything else", "boat.mov d.jpg"]]);
  const lib = make({ names: { p1: "Ida", p3: "Quinn" } }, all);
  assert.deepEqual(lib.byPerson(lib.pick("undated-old"), 2).map((g) => g.name), ["Ida", "Quinn", "Not named yet"]);  // one alone keeps the name
  assert.deepEqual(lib.byPerson(lib.pick("undated-old"), 4).map((g) => g.name), ["Other people you named", "Not named yet"]);
});
