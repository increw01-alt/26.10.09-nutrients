// 쇼핑 링크 클릭 집계 — 쇼핑몰 키와 제휴 여부만 보내고 검색어는 보내지 않는다
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

function load(gtag = true) {
  const sent = [], on = {};
  const window = { AFFILIATE: { shops: [{ key: "naver", label: "네이버쇼핑", color: "#000", network: null, searchUrl: (q) => "https://x.test/?q=" + encodeURIComponent(q) }] }, Data: { esc: String } };
  if (gtag) window.gtag = (...a) => sent.push(JSON.parse(JSON.stringify(a)));
  vm.runInNewContext(readFileSync(new URL("../assets/js/affiliate.js", import.meta.url), "utf8"), { window, document: { addEventListener: (t, f) => { on[t] = f; } }, console });
  return { window, sent, on };
}
const link = (shop, rel) => { const a = { getAttribute: (k) => ({ "data-shop": shop, rel })[k] ?? null }; a.closest = (s) => (s === "a[data-shop]" && shop ? a : null); return a; };

test("제휴 링크와 일반 링크를 구분해 보낸다", () => {
  const { sent, on } = load();
  on.click({ type: "click", button: 0, target: link("wellife-lacfido", "sponsored nofollow noopener") });
  on.auxclick({ type: "auxclick", button: 1, target: link("naver", "nofollow noopener") });
  assert.deepEqual(sent, [["event", "shop_click", { shop: "wellife-lacfido", affiliate: "yes" }], ["event", "shop_click", { shop: "naver", affiliate: "no" }]]);
});
test("오른쪽 버튼·다른 링크·통계가 꺼진 곳에서는 보내지 않는다", () => {
  const { sent, on } = load();
  on.auxclick({ type: "auxclick", button: 2, target: link("naver", "") });
  on.click({ type: "click", button: 0, target: link(null, "") });
  assert.equal(sent.length, 0);
  assert.doesNotThrow(() => load(false).on.click({ type: "click", button: 0, target: link("naver", "") }));
});
test("쇼핑몰 버튼에 쇼핑몰 키가 붙는다", () => {
  assert.match(load().window.Affiliate.buttonsHtml("아연"), /<a data-shop="naver" href=/);
});
