// 대상별 확인 항목(assets/js/checks.js) 테스트. 실행: node --test tests/checks.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
const req = createRequire(import.meta.url);
const C = req("../assets/js/checks.js"), I = req("../assets/js/intake.js");
const byId = {
  ashwagandha: { name: "아쉬아간다추출물", cautions: ["영·유아, 어린이, 임산부 및 수유부는 섭취를 피하기 (식약처 인정 시 주의사항)", "과다 섭취하지 않기"], drugCautions: ["졸음을 유발하는 약물과 함께 섭취하지 않기"] },
  gynostemma: { name: "돌외잎추출물", cautions: ["일일섭취량보다 많이 먹으면 위장장애가 생길 수 있음"], drugCautions: ["아스피린, 혈액항응고제 복용 시 섭취에 주의 (식약처 인정 시 주의사항)"] },
  zinc: { name: "아연", cautions: ["공복에 먹으면 메스꺼울 수 있음"], drugCautions: [] },
};

test("내 정보에 해당하는 대상만, 사전 문장을 원문 그대로 고른다", () => {
  const r = C.find({ life: ["pregnant"], meds: ["anticoagulant"] }, ["ashwagandha", "gynostemma", "zinc", "없는성분"], byId);
  assert.deepEqual(r.map((g) => g.key), ["pregnancy", "anticoagulant"]);
  assert.deepEqual(r[0].items, [{ id: "ashwagandha", name: "아쉬아간다추출물", lines: [byId.ashwagandha.cautions[0]] }]);
  assert.deepEqual(r[1].items.map((x) => x.id), ["gynostemma"]);
});

test("해당 문장이 없거나 내 정보가 없으면 빈 목록", () => {
  assert.deepEqual(C.find({ meds: ["thyroid"] }, ["zinc"], byId), []);
  assert.deepEqual(C.find(null, ["zinc"], byId), []);
  assert.deepEqual(C.find({ age: ["30s"], life: ["none"], meds: ["none"] }, ["ashwagandha"], byId), []);
  assert.deepEqual(C.groups({ age: ["kids"] }).map((g) => g.key), ["child"]);
});

test("합계와 상한 비교: 질량 합계가 상한을 넘을 때만 over, IU·상한 없음은 판단하지 않음", () => {
  assert.equal(I.compare({ unit: "mg", total: 40 }, { mg: 35 }), "over");
  assert.equal(I.compare({ unit: "mg", total: 35 }, { mg: 35 }), "within");
  assert.equal(I.compare({ unit: "IU", total: 9999 }, { mg: 0.1 }), null);
  assert.equal(I.compare({ unit: "mg", total: 40 }, null), null);
  assert.equal(I.compare({ unit: "mg", total: 40 }, { mg: 0 }), null);
});

const J = (f) => JSON.parse(readFileSync(new URL("../data/" + f, import.meta.url), "utf8"));
const real = J("ingredients.json").items, realById = Object.fromEntries(real.map((i) => [i.id, i])), allIds = real.map((i) => i.id);

test("셀프체크의 모든 약·질환 답에 확인 항목이 있고, 실제 사전에서 문장을 찾는다", () => {
  const meds = J("finder.json").questions.find((q) => q.id === "meds").options.filter((o) => o.id !== "none");
  for (const o of meds) {
    const r = C.find({ meds: [o.id] }, allIds, realById);
    assert.equal(r.length, 1, o.id + ": 확인 항목 없음");
  }
});

test("식약처 주의사항의 질환 문장을 놓치지 않는다", () => {
  const has = (p, id) => C.find(p, [id], realById).length === 1;
  assert.ok(has({ meds: ["liver-disease"] }, "red-yeast-rice"));
  assert.ok(has({ meds: ["kidney"] }, "creatine"));
  assert.ok(has({ meds: ["diabetes"] }, "chromium"));
  assert.ok(has({ meds: ["hypertension"] }, "coleus-forskohlii"));
  assert.ok(has({ meds: ["anticoagulant"] }, "pomegranate"));
  assert.ok(has({ life: ["drinker"] }, "garcinia"));
  assert.ok(!has({ meds: ["thyroid"] }, "vitamin-d"));   // '부갑상선 질환' 은 갑상선약 문장이 아님
});
