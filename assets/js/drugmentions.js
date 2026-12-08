/* 의약품 상호작용 문장 속 영양 성분 언급 — 식약처 e약은요 '상호작용' 본문에서 영양 성분 이름이 적힌 문장을 그대로 찾아 준다.
 * 해석·요약하지 않고 원문 문장을 인용하기 위한 것이라, 이름이 분명히 적힌 경우만 잡는다(칼슘채널차단제·칼륨보존성 이뇨제 같은 약 분류 이름은 제외).
 * 순수 함수라 Node 에서 테스트한다(tests/drugmentions.test.mjs). 화면은 pages/drug.js 의 상호작용 구역.
 *   sentences(text)          → 문장 배열
 *   find(text, has)          → [{ id, sentences: [원문 문장…] }]   has(id) 가 false 인 성분은 뺀다(성분 사전에 없는 id)
 */
(function () {
  "use strict";
  var RULES = [
    ["calcium", /칼슘(?!\s*(채널|통로|길항|차단))/],
    ["iron", /철분|철\s*함유|철\s*제제|철제[,)(\s]/],
    ["magnesium", /마그네슘/],
    ["zinc", /아연/],
    ["potassium", /칼륨(?!\s*(보존|채널|통로))/],
    ["vitamin-a", /비타민\s*A(?![A-Za-z])/],
    ["vitamin-d", /비타민\s*D(?![A-Za-z])/],
    ["vitamin-c", /비타민\s*C(?![A-Za-z])|아스코르[브빈]산/],
    ["vitamin-e", /비타민\s*E(?![A-Za-z])/],
    ["vitamin-k", /비타민\s*K(?![A-Za-z])/],
    ["folate", /엽산/]
  ];
  var MAX_SENTENCES = 2, MAX_CHARS = 400;

  function sentences(text) {
    return String(text || "").replace(/\r/g, "").split(/\n+|(?<=[다오요음]\.)\s*/).map(function (s) { return s.trim(); }).filter(Boolean);
  }

  function find(text, has) {
    var list = sentences(text), out = [];
    RULES.forEach(function (r) {
      if (has && !has(r[0])) return;
      var hit = list.filter(function (s) { return r[1].test(s); }).slice(0, MAX_SENTENCES)
        .map(function (s) { return s.length > MAX_CHARS ? s.slice(0, MAX_CHARS - 1) + "…" : s; });
      if (hit.length) out.push({ id: r[0], sentences: hit });
    });
    return out;
  }

  var DrugMentions = { sentences: sentences, find: find };
  if (typeof window !== "undefined") window.DrugMentions = DrugMentions;
  if (typeof module !== "undefined") module.exports = DrugMentions;
})();
