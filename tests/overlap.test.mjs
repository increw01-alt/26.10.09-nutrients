// 기능성 중복 확인(assets/js/overlap.js) 테스트. 실행: node --test tests/overlap.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const O = createRequire(import.meta.url)("../assets/js/overlap.js");
const byId = {
  garcinia: { name: "가르시니아", category: "herbal" }, "green-tea-extract": { name: "녹차추출물", category: "herbal" },
  "vitamin-c": { name: "비타민 C", category: "vitamin" }, selenium: { name: "셀레늄", category: "mineral" }, theanine: { name: "테아닌", category: "amino" },
};
const functions = [
  { id: "body-fat", label: "체지방 감소", ingredients: ["garcinia", "green-tea-extract"] },
  { id: "antioxidant", label: "항산화", ingredients: ["vitamin-c", "selenium", "green-tea-extract"] },
];

test("서로 다른 항목의 서로 다른 성분이 같은 기능성이면 알린다", () => {
  const r = O.find(functions, ["garcinia", "green-tea-extract", "theanine"], byId);
  assert.equal(r.length, 1);
  assert.equal(r[0].id, "body-fat");
  assert.deepEqual(r[0].items, [{ name: "가르시니아", ings: [] }, { name: "녹차추출물", ings: [] }]);
});

test("비타민·미네랄은 세지 않는다", () => {
  assert.deepEqual(O.find(functions, ["vitamin-c", "selenium", "green-tea-extract"], byId), []);
});

test("한 제품 안의 성분끼리, 같은 성분만 겹친 경우는 알리지 않는다", () => {
  const both = { id: "p:1", name: "다이어트 제품", ings: ["garcinia", "green-tea-extract"] };
  assert.deepEqual(O.find(functions, [both], byId), []);
  assert.deepEqual(O.find(functions, [{ id: "p:2", name: "가", ings: ["garcinia"] }, "garcinia"], byId), []);
  assert.deepEqual(O.find(functions, [both, "garcinia"], byId)[0].items, [{ name: "다이어트 제품", ings: ["가르시니아", "녹차추출물"] }, { name: "가르시니아", ings: [] }]);
});

test("모르는 성분·빈 입력은 건너뛴다", () => {
  assert.deepEqual(O.find(null, ["garcinia"], byId), []);
  assert.deepEqual(O.find(functions, ["없음", null, { id: "p:3", name: "성분 정보 없음" }], byId), []);
});
