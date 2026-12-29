/* 해외 제품 라벨 조회 — 미국 국립보건원(NIH) 식이보충제 라벨 데이터베이스(DSLD) 공개 API 응답을 화면용으로 정리한다.
 * 라벨에 적힌 것만 옮긴다: 성분 이름·1회 제공량당 표시량·%DV·그 밖의 원료. 미국 라벨의 기능 문구(claims·statements)는 국내 인정 기능성이 아니므로 읽지 않는다.
 * 성분 사전과의 연결은 이름 기준이다(성분 사전 영문명 + data/dsld-map.json 의 별칭). 못 맞춘 줄은 추정하지 않고 연결 없이 둔다.
 * 순수 함수라 Node 에서 테스트한다(tests/dsld.test.mjs). 화면은 pages/overseas.js.
 *   buildMap(ingredients, cfg)  cfg: { aliases: { "DSLD 이름": 성분 id }, skip: [자동 연결에서 뺄 성분 id] } → { 정규화한 이름: 성분 id }
 *   matchId(map, row) → 성분 id | null
 *   barcode(q) → 숫자만 남긴 바코드(UPC·EAN, 8~14자리) | ""   sameBarcode(a, b) → 앞자리 0 차이를 무시하고 같은 번호인지
 *   lang 인자("en")를 주면 제형·단위를 한글로 바꾸지 않고 라벨 표기 그대로 둔다(영문 화면 en/overseas.html).
 *   parseHit(hit) → { id, name, brand, form, offMarket, date }
 *   blockedHits([{ label, keys }], items) → [{ label, item }]   searchBlocked(items, 검색어) → [item]   (items = data/blocked.json, scripts/fetch_blocked.py)
 *   parseLabel(label, map, lang, blockedItems) → { id, name, brand, form, offMarket, upc, serving, rows: [{ name, amount, dv, id, sub }], other: [이름], blocked: [{ label, item }], ids: [연결된 성분 id], url }
 */
(function () {
  "use strict";
  var API = "https://api.ods.od.nih.gov/dsld/v9";
  var SITE = "https://dsld.od.nih.gov/label/";
  var FORMS = { "Tablet or Pill": "정제", "Capsule": "캡슐", "Softgel Capsule": "연질캡슐", "Powder": "분말", "Liquid": "액상", "Gummy or Jelly": "구미·젤리", "Lozenge": "트로키", "Bar": "바" };
  var UNITS = { "Gram(s)": "g", "Calorie(s)": "kcal", "Tablet(s)": "정", "Capsule(s)": "캡슐", "Softgel(s)": "연질캡슐", "Scoop(s)": "스쿱", "Gummy(ies)": "구미", "Packet(s)": "포", "Teaspoon(s)": "작은술", "Tablespoon(s)": "큰술", "Drop(s)": "방울" };

  function norm(s) { return String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, ""); }
  function unit(u, lang) { return lang !== "en" && Object.prototype.hasOwnProperty.call(UNITS, u) ? UNITS[u] : String(u || ""); }   // 영문 화면은 라벨 표기 그대로
  function num(n) { return String(Number(n) < 1 ? Math.round(Number(n) * 1e7) / 1e7 : Math.round(Number(n) * 1e4) / 1e4).replace(/\B(?=(\d{3})+(?!\d))/g, function (m, _g, off, str) { return str.indexOf(".") >= 0 && off > str.indexOf(".") ? "" : ","; }); }

  /* 성분 사전 영문명 "Vitamin C (Ascorbic acid)" · "Folate / Folic acid" · "Bilberry Extract" → 괄호 설명을 빼고 '/' 로 나눈 이름들(끝의 extract 제외) */
  function enNames(en) {
    return String(en || "").replace(/\s*\(.*?\)/g, "").split("/").map(function (s) { return s.trim().replace(/\s+(complex\s+)?extract$/i, ""); }).filter(Boolean);
  }
  function buildMap(ingredients, cfg) {
    var map = {}, skip = (cfg && cfg.skip) || [], aliases = (cfg && cfg.aliases) || {};
    (ingredients || []).forEach(function (it) {
      if (!it || !it.id || skip.indexOf(it.id) >= 0) return;
      enNames(it.en).forEach(function (n) { var k = norm(n); if (k && !map[k]) map[k] = it.id; });
    });
    Object.keys(aliases).forEach(function (name) { var k = norm(name); if (k) map[k] = aliases[name]; });   // 별칭이 자동 연결보다 우선
    return map;
  }
  function matchId(map, row) {
    if (!map || !row) return null;
    return map[norm(row.ingredientGroup)] || map[norm(row.name)] || null;
  }

  /* 라벨의 표시량 한 칸 → "500 mg". 라벨에 양이 없으면(NP, 0) 빈 문자열 — 추정하지 않는다 */
  function amountText(q, lang) {
    if (!q || q.unit === "NP" || !(Number(q.quantity) > 0)) return "";
    var op = q.operator && q.operator !== "=" ? q.operator + " " : "";
    if (lang !== "en" && /^mcg\b/.test(q.unit || "")) return op + num(q.quantity / 1000) + " mg" + q.unit.slice(3);   // 우리말 화면은 mg 하나로(1,000mcg = 1mg)
    return op + num(q.quantity) + (q.unit ? " " + unit(q.unit, lang) : "");
  }
  function dvText(q) {
    var g = q && q.dailyValueTargetGroup && q.dailyValueTargetGroup[0];
    return g && g.percent != null && g.percent !== "" ? num(g.percent) + "%" : "";
  }
  function servingText(sizes, lang) {
    var s = (sizes || [])[0]; if (!s) return "";
    var qty = s.minQuantity === s.maxQuantity || s.maxQuantity == null ? num(s.minQuantity) : num(s.minQuantity) + "~" + num(s.maxQuantity);
    var per = s.maxDailyServings ? (s.minDailyServings && s.minDailyServings !== s.maxDailyServings ? s.minDailyServings + "~" + s.maxDailyServings : s.maxDailyServings) : "";
    return qty + " " + unit(s.unit, lang) + (per ? (lang === "en" ? " · " + per + " per day (per label)" : " · 하루 " + per + "회(라벨 기준)") : "");
  }
  function formText(ps, lang) { var d = ps && ps.langualCodeDescription; return d ? ((lang !== "en" && FORMS[d]) || d) : ""; }

  /* 입력이 숫자·공백·하이픈뿐이고 숫자가 8~14자리면 바코드 번호로 본다 */
  function barcode(q) {
    var s = String(q || "").trim();
    if (!/^[\d\s-]+$/.test(s)) return "";
    var d = s.replace(/\D/g, "");
    return d.length >= 8 && d.length <= 14 ? d : "";
  }
  /* UPC-A(12자리)와 EAN-13(앞에 0) 처럼 앞자리 0 만 다른 표기는 같은 번호 */
  function sameBarcode(a, b) {
    var x = String(a || "").replace(/\D/g, "").replace(/^0+/, ""), y = String(b || "").replace(/\D/g, "").replace(/^0+/, "");
    return !!x && x === y;
  }

  /* 식약처 반입차단 목록(data/blocked.json)과 이름 대조 — 라벨 이름이 목록의 이름과 같거나 그 이름으로 시작할 때만(낱말 단위) 잡는다.
   * 'Sea Buckthorn' 이 'Buckthorn' 에 걸리지 않게 중간 일치는 보지 않고, NAC·PEA 처럼 3글자 이하 약칭은 대소문자까지 똑같을 때만 본다. */
  function words(s) {
    var w = String(s || "").toLowerCase().replace(/['’]/g, "").split(/[^a-z0-9]+/).filter(Boolean).map(function (t) { return t.length > 4 ? t.replace(/s$/, "") : t; });
    w = w.filter(function (t, i) { return t !== w[i - 1]; });                    // Kava kava → kava
    return w.length > 1 && w[0] === "l" ? w.slice(1) : w;                         // L-Citrulline = Citrulline
  }
  function sameName(label, name) {
    if (String(name).replace(/[^A-Za-z0-9]/g, "").length <= 3) return String(label || "").trim() === name;
    var a = words(label), b = words(name);
    return b.length > 0 && b.every(function (t, i) { return a[i] === t; });
  }
  function blockedHits(names, items) {
    var out = [], seen = {};
    (names || []).forEach(function (n) {
      (items || []).forEach(function (b) {
        var key = b.ko + "|" + n.label;
        if (seen[key] || !(b.names || []).some(function (x) { return n.keys.some(function (k) { return sameName(k, x); }); })) return;
        seen[key] = 1; out.push({ label: n.label, item: b });
      });
    });
    return out;
  }
  /* 목록 직접 찾기: 한글·영문·기타명칭에 검색어가 들어 있는 것 */
  function searchBlocked(items, q) {
    var k = function (s) { return String(s || "").toLowerCase().replace(/[^a-z0-9가-힣]+/g, ""); }, key = k(q);
    if (key.length < 2) return [];
    return (items || []).filter(function (b) { return [b.ko, b.en, b.etc].some(function (s) { return k(s).indexOf(key) >= 0; }); });
  }

  function parseHit(hit, lang) {
    var s = (hit && hit._source) || {};
    return { id: String((hit && hit._id) || ""), name: s.fullName || "", brand: s.brandName || "", form: formText(s.physicalState, lang), offMarket: !!s.offMarket, date: s.entryDate || "" };
  }
  function parseRow(r, map, lang) {
    var q = (r.quantity || [])[0];
    return { name: r.name || "", amount: amountText(q, lang), dv: dvText(q), id: matchId(map, r), sub: (r.nestedRows || []).map(function (n) { return parseRow(n, map, lang); }) };
  }
  function parseLabel(d, map, lang, blocked) {
    d = d || {};
    var rows = (d.ingredientRows || []).map(function (r) { return parseRow(r, map, lang); }), ids = [];
    (function walk(list) { list.forEach(function (r) { if (r.id && ids.indexOf(r.id) < 0) ids.push(r.id); walk(r.sub); }); })(rows);
    var names = [], other = ((d.otheringredients && d.otheringredients.ingredients) || []).map(function (o) { return o.name || ""; }).filter(Boolean);
    (function walk(list) { (list || []).forEach(function (r) { names.push({ label: r.name || "", keys: [r.name, r.ingredientGroup].filter(Boolean) }); walk(r.nestedRows); }); })(d.ingredientRows);
    other.forEach(function (n) { names.push({ label: n, keys: [n] }); });
    return {
      id: String(d.id || ""), name: d.fullName || "", brand: d.brandName || "", form: formText(d.physicalState, lang), offMarket: !!d.offMarket, upc: d.upcSku || "",
      serving: servingText(d.servingSizes, lang), rows: rows,
      other: other, blocked: blockedHits(names, blocked), ids: ids, url: SITE + encodeURIComponent(String(d.id || ""))
    };
  }

  var Dsld = {
    norm: norm, enNames: enNames, buildMap: buildMap, matchId: matchId, amountText: amountText, servingText: servingText, parseHit: parseHit, parseLabel: parseLabel, barcode: barcode, sameBarcode: sameBarcode, blockedHits: blockedHits, searchBlocked: searchBlocked,
    searchUrl: function (q, size) { return API + "/search-filter?q=" + encodeURIComponent(String(q || "").trim()) + "&size=" + (size || 20); },
    labelApiUrl: function (id) { return API + "/label/" + encodeURIComponent(String(id)); },
    labelUrl: function (id) { return SITE + encodeURIComponent(String(id)); }
  };
  if (typeof window !== "undefined") window.Dsld = Dsld;
  if (typeof module !== "undefined") module.exports = Dsld;
})();
