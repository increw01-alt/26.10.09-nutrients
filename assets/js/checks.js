/* 대상별 확인 항목 — 내 정보(셀프체크 답)에 해당하는 주의 문장을, 저장한 성분의 사전 문장(cautions·drugCautions)에서 그대로 골라 보여 준다.
 * 새 문장을 만들지 않는다: 사전에 적힌 문장 가운데 대상 낱말이 든 것만 원문 그대로. 해당 문장이 없다고 '괜찮다'는 뜻이 아니므로 화면이 그 점을 함께 적는다.
 * 순수 함수라 Node 에서 테스트한다(tests/checks.test.mjs). 화면은 pages/my.js.
 *   groups(profile)                 → [{ key, label, re }]   내 정보에 해당하는 대상
 *   find(profile, ids, byId)        → [{ key, label, items: [{ id, name, lines: [원문…] }] }]
 */
(function () {
  "use strict";
  var GROUPS = [
    { key: "pregnancy", label: "임신·수유", q: "life", opts: ["pregnant", "breastfeeding", "postpartum"], re: /임신|임산부|임부|수유/ },
    { key: "child", label: "어린이·청소년", q: "age", opts: ["kids", "teens"], re: /어린이|영[·ㆍ‧・]?\s*유아|소아|청소년/ },
    { key: "senior", label: "70대 이상", q: "age", opts: ["70s"], re: /고령|노인|65세 이상|70세 이상/ },
    { key: "anticoagulant", label: "항응고제·항혈소판제 복용", q: "meds", opts: ["anticoagulant"], re: /항응고|와파린|쿠마딘|항혈소판|항혈전|아스피린|혈액\s*응고/ },
    { key: "diabetes", label: "당뇨약 복용", q: "meds", opts: ["diabetes"], re: /당뇨|혈당강하|혈당약|인슐린/ },
    { key: "hypertension", label: "고혈압약 복용", q: "meds", opts: ["hypertension"], re: /혈압약|고혈압|혈압강하|혈압조절제|혈압\s*치료|ACE 억제제/ },
    { key: "thyroid", label: "갑상선약 복용", q: "meds", opts: ["thyroid"], re: /(^|[^부])갑상선/ },
    { key: "surgery", label: "수술 예정", q: "meds", opts: ["surgery"], re: /수술/ },
    { key: "liver", label: "간질환", q: "meds", opts: ["liver-disease"], re: /간\s?질환|간 수치|간 손상|간경변|간에 해/ },
    { key: "kidney", label: "신장질환·투석", q: "meds", opts: ["kidney"], re: /신장|투석/ },
    { key: "cancer", label: "항암 치료 중", q: "meds", opts: ["cancer"], re: /항암|방사선\s*치료|호르몬 의존성|타목시펜/ },
    { key: "antidepressant", label: "항우울제 복용", q: "meds", opts: ["antidepressant"], re: /항우울|SSRI|세로토닌|MAO/ },
    { key: "nsaid", label: "진통소염제 복용", q: "meds", opts: ["nsaid"], re: /소염|NSAID|항염증제|아스피린/ },
    { key: "ppi", label: "위산억제제·위장약 복용", q: "meds", opts: ["ppi"], re: /위산억제|위산분비|위산 분비 억제|PPI|H2차단제|제산제|오메프라졸/ },
    { key: "antibiotics", label: "항생제 복용", q: "meds", opts: ["antibiotics"], re: /항생제/ },
    { key: "osteoporosis", label: "골다공증약 복용", q: "meds", opts: ["osteoporosis"], re: /골다공증약|비스포스포네이트/ },
    { key: "gout", label: "통풍약 복용", q: "meds", opts: ["gout"], re: /통풍|요산/ },
    { key: "antihistamine", label: "항히스타민제 복용", q: "meds", opts: ["antihistamine"], re: /항히스타민|졸음|졸림|진정제/ },
    { key: "contraceptive", label: "피임약 복용", q: "meds", opts: ["contraceptive"], re: /피임약/ },
    { key: "hair-loss", label: "탈모약 복용", q: "meds", opts: ["hair-loss"], re: /탈모약|전립선약|피나스테리드/ },
    { key: "weight-loss", label: "비만 치료제 복용", q: "meds", opts: ["weight-loss"], re: /체중감량제|오를리스타트|비만\s*치료/ },
    { key: "smoker", label: "흡연", q: "life", opts: ["smoker"], re: /흡연/ },
    { key: "drinker", label: "잦은 술자리", q: "life", opts: ["drinker"], re: /음주\s*(중\s*)?피하|음주를 피|술과/ }
  ];
  var MAX_LINES = 3;

  function groups(profile) {
    if (!profile) return [];
    return GROUPS.filter(function (g) { var v = profile[g.q] || []; return g.opts.some(function (o) { return v.indexOf(o) >= 0; }); });
  }

  function find(profile, ids, byId) {
    return groups(profile).map(function (g) {
      var items = [];
      (ids || []).forEach(function (id) {
        var it = byId[id]; if (!it) return;
        var lines = (it.cautions || []).concat(it.drugCautions || []).filter(function (s) { return typeof s === "string" && g.re.test(s); }).slice(0, MAX_LINES);
        if (lines.length) items.push({ id: id, name: it.name, lines: lines });
      });
      return { key: g.key, label: g.label, items: items };
    }).filter(function (g) { return g.items.length; });
  }

  var Checks = { groups: groups, find: find };
  if (typeof window !== "undefined") window.Checks = Checks;
  if (typeof module !== "undefined") module.exports = Checks;
})();
