/* 기능성 중복 확인 — 함께 먹는 항목 가운데 식약처 인정 기능성이 같은 것을 묶는다. 순수 함수(tests/overlap.test.mjs).
 *   find(functions, entries, byId) → [{ id, label, items: [{ name, ings: [제품 안의 해당 성분 이름] }] }]
 *   functions: data/functions-index.json 의 items, entries: 성분 id 또는 제품 { id, name, ings } (Store.entries 꼴)
 * 서로 다른 항목 2개 이상에 서로 다른 성분 2개 이상이 있을 때만 알린다(같은 성분 중복은 추가 요약·함량 합계가 맡는다).
 * 비타민·미네랄은 여러 제품에 흔히 들어 거의 항상 겹치고 함량 합계·상한으로 보는 편이 맞아 세지 않는다.
 * 기능성은 성분 기준이라 제품이 그 기능성으로 신고됐는지는 라벨에서 확인해야 한다 — 화면 문구가 이를 알린다. */
(function () {
  "use strict";
  var NUTRIENT = { vitamin: true, mineral: true };

  function find(functions, entries, byId) {
    var list = (entries || []).map(function (e) {
      if (typeof e === "string") return byId[e] ? { name: byId[e].name, product: false, ings: [e] } : null;
      return e && e.id ? { name: e.name || e.id, product: true, ings: e.ings || [] } : null;
    }).filter(Boolean);
    return (functions || []).map(function (f) {
      var ids = {}, items = [];
      list.forEach(function (e) {
        var hit = e.ings.filter(function (id) { return byId[id] && !NUTRIENT[byId[id].category] && f.ingredients.indexOf(id) >= 0; });
        if (!hit.length) return;
        hit.forEach(function (id) { ids[id] = true; });
        items.push({ name: e.name, ings: e.product ? hit.map(function (id) { return byId[id].name; }) : [] });
      });
      return items.length > 1 && Object.keys(ids).length > 1 ? { id: f.id, label: f.label, items: items } : null;
    }).filter(Boolean);
  }

  var Overlap = { find: find };
  if (typeof window !== "undefined") window.Overlap = Overlap;
  if (typeof module !== "undefined") module.exports = Overlap;
})();
