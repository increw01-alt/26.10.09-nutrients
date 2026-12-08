/* 하루 표시 함량 합계 — 저장한 제품들의 신고 표시 함량(amounts)을 성분별로 더한다.
 * 더하는 것은 '하루 섭취량 기준'으로 확인된 줄(daily: true)이면서 성분 사전 id 가 붙은 줄뿐이다. 나머지는 추정하지 않고 '확인 못 함'으로 돌려준다.
 * 질량(mg·g·㎍)끼리만 더하고 IU 는 IU 끼리만 더한다(환산하지 않음). 부족 판정은 하지 않는다 — 화면이 기준 문구를 나란히 보여 주고, 합계가 성인 상한섭취량을 넘을 때만 상의 안내를 붙인다.
 * 순수 함수라 Node 에서 테스트한다(tests/intake.test.mjs). 화면은 pages/my.js(합계)·pages/product-compare.js(제품 비교).
 *   total(products)   products: [{ id, name, ings: [성분 id], amounts: [...] }]
 *     → { rows: [{ id, unit, total, parts: [{ product, amount, unit }], missing: [제품명] }], unknown: [표시 함량을 하나도 못 읽은 제품명] }
 *   format(value, unit) → "1,200mg" · "25㎍" · "1.5g"
 *   compare(row, limit) → "over" | "within" | null   limit: 성분 사전 dosage.limit { mg, label } (2025 섭취기준 성인 상한섭취량, 원문 대조한 성분만)
 */
(function () {
  "use strict";
  var TO_MG = { mg: 1, g: 1000, kg: 1000000, "㎍": 0.001 };

  function usable(a) { return !!(a && a.daily === true && a.id && a.amount > 0 && (TO_MG[a.unit] || a.unit === "IU")); }

  function total(products) {
    var rows = {}, order = [], unknown = [];
    (products || []).forEach(function (p) {
      if (!p) return;
      var good = (p.amounts || []).filter(usable), seen = {};
      if (!good.length) unknown.push(p.name);
      good.forEach(function (a) {
        var kind = a.unit === "IU" ? "IU" : "mass", key = a.id + "|" + kind;
        if (seen[key]) return;                      // 한 제품에서 같은 성분은 한 번만(첫 줄)
        seen[key] = true; seen[a.id] = true;
        var r = rows[key];
        if (!r) { r = rows[key] = { id: a.id, unit: kind === "IU" ? "IU" : "mg", total: 0, parts: [], missing: [] }; order.push(key); }
        r.total += kind === "IU" ? a.amount : a.amount * TO_MG[a.unit];
        r.parts.push({ product: p.name, amount: a.amount, unit: a.unit });
      });
      p._seen = seen;
    });
    // 성분은 들어 있는데 그 성분의 하루 함량을 읽지 못한 제품 — 합계가 실제보다 적을 수 있음을 알린다
    (products || []).forEach(function (p) {
      if (!p) return;
      (p.ings || []).forEach(function (iid) {
        order.forEach(function (key) { if (rows[key].id === iid && !(p._seen || {})[iid] && rows[key].missing.indexOf(p.name) < 0) rows[key].missing.push(p.name); });
      });
      delete p._seen;
    });
    return { rows: order.map(function (k) { var r = rows[k]; r.total = Math.round(r.total * 10000) / 10000; return r; }), unknown: unknown };
  }

  function comma(n) { var s = String(Math.round(n * 1000) / 1000).split("."); s[0] = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, ","); return s.join("."); }
  function format(value, unit) {
    if (unit === "IU") return comma(value) + "IU";
    var mg = value * (TO_MG[unit] || 1);
    if (mg >= 1000 && mg % 100 === 0) return comma(mg / 1000) + "g";
    if (mg > 0 && mg < 1) return comma(mg * 1000) + "㎍";
    return comma(mg) + "mg";
  }

  /* 합계와 상한 비교 — 질량 합계가 limit.mg 를 넘으면 "over", 아니면 "within". IU 합계나 상한 값이 없으면 판단하지 않는다(null) */
  function compare(row, limit) {
    if (!row || row.unit !== "mg" || !limit || !(limit.mg > 0)) return null;
    return row.total > limit.mg ? "over" : "within";
  }

  var Intake = { total: total, format: format, usable: usable, compare: compare };
  if (typeof window !== "undefined") window.Intake = Intake;
  if (typeof module !== "undefined") module.exports = Intake;
})();
