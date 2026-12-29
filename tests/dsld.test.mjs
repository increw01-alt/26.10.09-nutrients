// 해외 제품 라벨 조회(assets/js/dsld.js) 테스트. 실행: node --test tests/dsld.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
const L = createRequire(import.meta.url)("../assets/js/dsld.js");
const json = (p) => JSON.parse(readFileSync(new URL(p, import.meta.url), "utf8"));
const ING = [
  { id: "vitamin-c", en: "Vitamin C (Ascorbic acid)" }, { id: "folate", en: "Folate / Folic acid" }, { id: "bilberry", en: "Bilberry Extract" },
  { id: "magnesium", en: "Magnesium" }, { id: "multivitamin", en: "Multivitamin / Mineral" }, { id: "coq10", en: "Coenzyme Q10 (Ubiquinone / Ubiquinol)" },
];

test("성분 사전 영문명에서 괄호 설명·extract 를 빼고 '/' 로 나눈 이름을 잇는다", () => {
  assert.deepEqual(L.enNames("Folate / Folic acid"), ["Folate", "Folic acid"]);
  assert.deepEqual(L.enNames("Bilberry Extract"), ["Bilberry"]);
  const m = L.buildMap(ING, { skip: ["multivitamin"], aliases: { "Fish Oil": "omega-3" } });
  assert.equal(m.vitaminc, "vitamin-c");
  assert.equal(m.folicacid, "folate");
  assert.equal(m.bilberry, "bilberry");
  assert.equal(m.mineral, undefined);        // 범주 이름은 자동 연결에서 뺀다
  assert.equal(m.fishoil, "omega-3");
  assert.equal(L.matchId(m, { ingredientGroup: "Coenzyme Q-10", name: "Ubiquinone" }), "coq10");   // 하이픈·대소문자 차이는 무시
  assert.equal(L.matchId(m, { ingredientGroup: "Xylitol", name: "Xylitol" }), null);              // 못 맞춘 줄은 추정하지 않는다
});

test("표시량은 라벨에 적힌 것만 — 양이 없는 줄(NP·0)은 빈 값", () => {
  assert.equal(L.amountText({ quantity: 500, unit: "mg", operator: "=" }), "500 mg");
  assert.equal(L.amountText({ quantity: 1250, unit: "mcg", operator: "=" }), "1.25 mg");
  assert.equal(L.amountText({ quantity: 2.4, unit: "mcg", operator: "=" }), "0.0024 mg");
  assert.equal(L.amountText({ quantity: 400, unit: "mcg DFE", operator: "<" }), "< 0.4 mg DFE");
  assert.equal(L.amountText({ quantity: 2.5, unit: "Gram(s)", operator: "<" }), "< 2.5 g");
  assert.equal(L.amountText({ quantity: 0, unit: "NP" }), "");
  assert.equal(L.amountText(undefined), "");
  assert.equal(L.servingText([{ minQuantity: 2, maxQuantity: 2, minDailyServings: 1, maxDailyServings: 1, unit: "Tablet(s)" }]), "2 정 · 하루 1회(라벨 기준)");
  assert.equal(L.servingText([]), "");
});

test("검색 결과와 라벨을 화면용으로 정리하고 기능 문구는 옮기지 않는다", () => {
  const hit = L.parseHit({ _id: "33919", _source: { fullName: "Magnesium Glycinate", brandName: "Vinco's", physicalState: { langualCodeDescription: "Powder" }, offMarket: 0, entryDate: "2014-06-25" } });
  assert.deepEqual(hit, { id: "33919", name: "Magnesium Glycinate", brand: "Vinco's", form: "분말", offMarket: false, date: "2014-06-25" });
  const m = L.buildMap(ING, {});
  const lb = L.parseLabel({
    id: 1, fullName: "C + Mag", brandName: "B", offMarket: 1, upcSku: "0 1", physicalState: { langualCodeDescription: "Softgel Capsule" },
    servingSizes: [{ minQuantity: 1, maxQuantity: 2, unit: "Softgel(s)" }],
    statements: [{ notes: "Supports immune health" }], claims: [{ langualCodeDescription: "Structure/Function" }],
    ingredientRows: [
      { name: "Vitamin C", ingredientGroup: "Vitamin C", quantity: [{ quantity: 500, unit: "mg", operator: "=", dailyValueTargetGroup: [{ percent: 556 }] }], nestedRows: [] },
      { name: "Proprietary Blend", ingredientGroup: "Proprietary Blend", quantity: [{ quantity: 300, unit: "mg", operator: "=", dailyValueTargetGroup: [{ percent: null }] }],
        nestedRows: [{ name: "Magnesium Citrate", ingredientGroup: "Magnesium", quantity: [{ quantity: 0, unit: "NP" }] }, { name: "Ascorbyl Palmitate", ingredientGroup: "Vitamin C", quantity: [] }] },
    ],
    otheringredients: { ingredients: [{ name: "Gelatin" }, { name: "Glycerin" }] },
  }, m);
  assert.equal(lb.form, "연질캡슐");
  assert.equal(lb.offMarket, true);
  assert.equal(lb.serving, "1~2 연질캡슐");
  assert.deepEqual(lb.rows[0], { name: "Vitamin C", amount: "500 mg", dv: "556%", id: "vitamin-c", sub: [] });
  assert.equal(lb.rows[1].id, null);
  assert.deepEqual(lb.rows[1].sub.map((s) => [s.id, s.amount]), [["magnesium", ""], ["vitamin-c", ""]]);
  assert.deepEqual(lb.ids, ["vitamin-c", "magnesium"]);          // 중복 없이, 묶음 안 성분까지
  assert.deepEqual(lb.other, ["Gelatin", "Glycerin"]);
  assert.equal(lb.url, "https://dsld.od.nih.gov/label/1");
  assert.equal(JSON.stringify(lb).includes("immune"), false);
  assert.equal(L.parseLabel({}, m).rows.length, 0);
});

test("숫자만 든 8~14자리 입력은 바코드 번호로 보고, 앞자리 0 차이는 같은 번호로 본다", () => {
  assert.equal(L.barcode("0 31604 02684 4"), "031604026844");
  assert.equal(L.barcode("8809360172547"), "8809360172547");
  assert.equal(L.barcode("1234567"), "");                 // 너무 짧음
  assert.equal(L.barcode("vitamin d3 5000"), "");         // 글자가 섞이면 이름 검색
  assert.equal(L.barcode(""), "");
  assert.equal(L.sameBarcode("0 31604 02684 4", "31604026844"), true);
  assert.equal(L.sameBarcode("0031604026844", "031604026844"), true);
  assert.equal(L.sameBarcode("031604026844", "031604026845"), false);
  assert.equal(L.sameBarcode("", ""), false);              // 라벨에 번호가 없으면 같다고 보지 않는다
});

test("영문 화면(lang en)은 제형·단위를 라벨 표기 그대로 둔다", () => {
  assert.equal(L.amountText({ quantity: 1250, unit: "mcg", operator: "=" }, "en"), "1,250 mcg");
  assert.equal(L.servingText([{ minQuantity: 2, maxQuantity: 2, minDailyServings: 1, maxDailyServings: 1, unit: "Tablet(s)" }], "en"), "2 Tablet(s) · 1 per day (per label)");
  assert.equal(L.parseHit({ _id: "1", _source: { fullName: "A", physicalState: { langualCodeDescription: "Powder" } } }, "en").form, "Powder");
  assert.equal(L.parseLabel({ id: 1, physicalState: { langualCodeDescription: "Softgel Capsule" }, ingredientRows: [{ name: "Vitamin C", quantity: [{ quantity: 2, unit: "Gram(s)" }] }] }, {}, "en").rows[0].amount, "2 Gram(s)");
});

test("API 주소는 검색어를 인코딩하고, 실제 별칭 파일은 성분 사전 id 만 가리킨다", () => {
  assert.equal(L.searchUrl(" nature made ", 20), "https://api.ods.od.nih.gov/dsld/v9/search-filter?q=nature%20made&size=20");
  assert.equal(L.labelApiUrl("71248"), "https://api.ods.od.nih.gov/dsld/v9/label/71248");
  const items = json("../data/ingredients.json").items, cfg = json("../data/dsld-map.json"), ids = new Set(items.map((i) => i.id));
  for (const [name, id] of Object.entries(cfg.aliases)) assert.ok(ids.has(id), `${name} → ${id}`);
  const m = L.buildMap(items, cfg);
  assert.equal(m[L.norm("Vitamin D")], "vitamin-d");
  assert.equal(m[L.norm("Coenzyme Q-10")], "coq10");
  assert.equal(m[L.norm("Thiamin")], "vitamin-b1");
  assert.equal(m.mineral, undefined);
  for (const id of Object.values(m)) assert.ok(ids.has(id));
});

test("반입차단 목록과는 같은 이름이거나 그 이름으로 시작할 때만 맞춘다", () => {
  const items = [
    { ko: "시트룰린", en: "L-citrulline", etc: "Citrulline Malate", names: ["L-citrulline", "Citrulline Malate"] },
    { ko: "버크톤(껍질)", en: "Buckthorn", etc: "", names: ["Buckthorn"] }, { ko: "석류씨", en: "Pomegranate Seed", etc: "", names: ["Pomegranate Seed"] },
    { ko: "엔아세틸시스테인", en: "N-acetyl-cysteine", etc: "NAC", names: ["N-acetyl-cysteine", "NAC"] },
    { ko: "페닐에틸아민", en: "Phenylethylamine", etc: "PEA", names: ["Phenylethylamine", "PEA"] }, { ko: "카바카바(뿌리, 잎, 줄기)", en: "Kava kava", etc: "", names: ["Kava kava"] },
  ];
  const hit = (name, group) => L.blockedHits([{ label: name, keys: [name, group].filter(Boolean) }], items).map((h) => h.item.ko);
  assert.deepEqual(hit("Citrulline"), ["시트룰린"]);
  assert.deepEqual(hit("L-Citrulline DL-Malate"), ["시트룰린"]);
  assert.deepEqual(hit("Sea Buckthorn oil"), []);
  assert.deepEqual(hit("Pomegranate extract"), []);
  assert.deepEqual(hit("Pea Protein"), []);
  assert.deepEqual(hit("Pea"), []);
  assert.deepEqual(hit("NAC"), ["엔아세틸시스테인"]);
  assert.deepEqual(hit("Kava Root Extract"), ["카바카바(뿌리, 잎, 줄기)"]);
  const lb = L.parseLabel({ ingredientRows: [{ name: "Blend", nestedRows: [{ name: "Citrulline Malate" }] }], otheringredients: { ingredients: [{ name: "Gelatin" }] } }, {}, "ko", items);
  assert.deepEqual(lb.blocked.map((b) => b.label), ["Citrulline Malate"]);
  assert.deepEqual(L.searchBlocked(items, "카바").map((b) => b.en), ["Kava kava"]);
  assert.equal(L.searchBlocked(items, "n").length, 0);
});
