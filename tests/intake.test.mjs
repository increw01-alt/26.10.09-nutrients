// 하루 표시 함량 합계(assets/js/intake.js) 테스트. 실행: node --test tests/intake.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
const I = createRequire(import.meta.url)("../assets/js/intake.js");
const amt = (id, amount, unit, daily = true) => ({ label: id, id, amount, unit, per: 1500, perUnit: "mg", daily });

test("하루 기준으로 확인된 줄만 성분별로 더하고 제품별 내역을 남긴다", () => {
  const r = I.total([
    { id: "1", name: "칼슘A", ings: ["calcium", "vitamin-d"], amounts: [amt("calcium", 285.9, "mg"), amt("vitamin-d", 10, "㎍")] },
    { id: "2", name: "칼슘B", ings: ["calcium"], amounts: [amt("calcium", 0.3, "g")] },
  ]);
  assert.deepEqual(r.rows.map((x) => [x.id, x.unit, x.total]), [["calcium", "mg", 585.9], ["vitamin-d", "mg", 0.01]]);
  assert.deepEqual(r.rows[0].parts, [{ product: "칼슘A", amount: 285.9, unit: "mg" }, { product: "칼슘B", amount: 0.3, unit: "g" }]);
  assert.deepEqual(r.unknown, []);
});

test("하루 기준이 아닌 줄·id 없는 줄은 더하지 않고, 못 읽은 제품을 알려 준다", () => {
  const r = I.total([
    { id: "1", name: "아연A", ings: ["zinc"], amounts: [amt("zinc", 8.5, "mg")] },
    { id: "2", name: "아연B", ings: ["zinc"], amounts: [amt("zinc", 10, "mg", false)] },          // 기준량이 하루 섭취량인지 확인 안 됨
    { id: "3", name: "홍삼C", ings: ["red-ginseng"], amounts: [{ label: "진세노사이드", amount: 9, unit: "mg", daily: true }] },
    { id: "4", name: "무정보", ings: ["zinc"] },
  ]);
  assert.deepEqual(r.rows.map((x) => [x.id, x.total]), [["zinc", 8.5]]);
  assert.deepEqual(r.rows[0].missing, ["아연B", "무정보"]);
  assert.deepEqual(r.unknown, ["아연B", "홍삼C", "무정보"]);
});

test("IU 는 질량과 섞지 않고 따로 더한다, 한 제품의 같은 성분은 첫 줄만", () => {
  const r = I.total([
    { id: "1", name: "D-IU", ings: ["vitamin-d"], amounts: [amt("vitamin-d", 1000, "IU"), amt("vitamin-d", 400, "IU")] },
    { id: "2", name: "D-㎍", ings: ["vitamin-d"], amounts: [amt("vitamin-d", 25, "㎍")] },
  ]);
  assert.deepEqual(r.rows.map((x) => [x.unit, x.total]), [["IU", 1000], ["mg", 0.025]]);
  assert.deepEqual(I.total([]).rows, []); assert.deepEqual(I.total(null), { rows: [], unknown: [] });
});

test("표시 형식", () => {
  assert.equal(I.format(585.9, "mg"), "585.9mg");
  assert.equal(I.format(0.025, "mg"), "0.025mg");
  assert.equal(I.format(25, "㎍"), "0.025mg");
  assert.equal(I.format(2.4, "㎍"), "0.0024mg");
  assert.equal(I.format(1.279, "mg"), "1.279mg");
  assert.equal(I.format(1500, "mg"), "1.5g");
  assert.equal(I.format(1234, "mg"), "1,234mg");
  assert.equal(I.format(1000, "IU"), "1,000IU");
});
