// TyranoScript を Chromium で動かし、選べる道を全部たどる。画面に出ている物だけを読む。
const fs = require("fs");
const { chromium } = require("playwright");

const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const paths = {}, trouble = [];

/* 頁の中で動く。1つの台本を、道ごとに頭から遊ぶ。 */
async function walk({ name, limit, depth }) {
  const kag = TYRANO.kag, $ = window.$, out = {};
  let shown = [], reach = null, fresh = false;
  const LINK = "[data-event-tag=link]";
  const text = (j) => {
    const c = j.clone();
    c.find(`rt, .img_next, .glyph_image, ${LINK}`).remove();
    c.find("br").replaceWith("\n");
    return c.text();
  };
  const look = () => {
    const j = kag.getMessageInnerLayer(), words = text(j);
    if (!fresh || !words) return;
    if (j.find(".char").toArray().some((e) => getComputedStyle(e).opacity === "0")) throw new Error("見えない字がある");
    shown.push([text($(".chara_name_area").first()), words]);
    fresh = false;
  };
  kag.off(".walk");
  kag.on("tag-text.walk", () => { fresh = true; });
  kag.on("tag-p.walk tag-cm.walk tag-er.walk tag-ct.walk", look);
  kag.on("tag-s.walk", () => { look(); setTimeout(reach, 0); });
  const rest = (act) => new Promise((ok, no) => {
    const late = setTimeout(() => no(new Error(`${name}：止まらない（${kag.stat.current_line}行）`)), 8000);
    reach = () => { clearTimeout(late); ok([...document.querySelectorAll(`.glink_button, ${LINK}`)]); };
    kag.stat.skip_link = "true";
    kag.setSkip(true);
    act();
  });
  const queue = [[]];
  while (queue.length && Object.keys(out).length < limit) {
    const path = queue.pop();
    shown = [];
    let ways = await rest(() => {
      kag.stat.f = {};
      kag.stat.stack = { if: [], call: [], macro: [] };
      kag.layer.getFreeLayer().html("").hide();
      kag.layer.clearMessageInnerLayerAll();
      kag.stat.flag_ref_page = false;
      kag.ftag.startTag("jump", { storage: `${name}.ks` });
    });
    for (const n of path) {
      shown = [];
      ways = await rest(() => ways[n].click());
    }
    if (kag.stat.stack.if.length) throw new Error("[if] の控えが溜まっている");
    for (const w of ways) if (getComputedStyle(w).visibility !== "visible") throw new Error("見えない選択肢がある");
    out[path.join(",")] = [shown, ways.map((w) => { const c = $(w).clone(); c.find("rt").remove(); return c.text(); }), { ...kag.stat.f }];
    if (path.length < depth) for (let n = ways.length - 1; n >= 0; n--) queue.push([...path, n]);
  }
  return out;
}

(async () => {
  const browser = await chromium.launch();
  const names = [...job.names];
  const open = async (at) => {
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
    page.on("pageerror", (e) => trouble.push(`${at.name}：${e.message}`));
    page.on("dialog", (d) => { trouble.push(`${at.name}：${d.message()}`); d.dismiss(); });
    await page.goto(`${job.base}/index.html`);
    await page.waitForFunction(() => window.TYRANO && TYRANO.kag && TYRANO.kag.stat && TYRANO.kag.stat.is_strong_stop && TYRANO.kag.stat.current_scenario === "first.ks", null, { polling: 20 });
    await page.exposeFunction("tell", (m) => { trouble.push(`${at.name}：${m}`); });
    await page.evaluate(() => { $.error_message = (m) => window.tell(m); TYRANO.kag.log = () => {}; });
    return page;
  };
  await Promise.all([0, 1, 2, 3].map(async () => {
    const at = {};
    let page = null;
    while (names.length) {
      at.name = names.shift();
      page = page || await open(at);
      try {
        paths[at.name] = await page.evaluate(walk, { name: at.name, limit: job.limit, depth: job.depth });
        if (job.shots) {
          await page.evaluate(walk, { name: at.name, limit: 1, depth: 0 });
          await page.screenshot({ path: `${job.shots}/${at.name}.png` });
        }
      } catch (e) {
        trouble.push(`${at.name}：${e.message}`);
        paths[at.name] = {};
        await page.close();
        page = null;
      }
    }
  }));
  await browser.close();
  fs.writeFileSync(process.argv[3], JSON.stringify({ paths, trouble }));
})().catch((e) => { console.error(e); process.exit(1); });
