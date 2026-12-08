/* 제품 비교 — product-compare.html?ids=신고번호,신고번호(,신고번호). 식약처 신고 정보를 나란히 놓을 뿐, 우열·추천은 쓰지 않는다.
 * 표시 함량은 신고 기준규격에서 읽은 줄(amounts)만, 기준량이 하루 섭취량으로 확인되지 않은 줄은 기준량을 함께 적는다(환산하지 않음). */
(function () {
  "use strict";
  var D = window.Data, esc = D.esc, MAX = 3;
  var ids = (D.qs("ids") || "").split(",").map(function (s) { return s.trim(); }).filter(Boolean).filter(function (x, i, a) { return a.indexOf(x) === i; }).slice(0, MAX);
  var app, core, extra = { names: null, match: null }, q = "";

  function url(list) { return D.url("product-compare.html") + "?ids=" + list.map(encodeURIComponent).join(","); }
  function amountText(a) {
    var num = String(a.amount).replace(/\B(?=(\d{3})+(?!\d))/g, ",") + a.unit;
    return esc(num) + (a.daily ? ' <span class="text-xs text-ink-400">하루 섭취량 기준</span>' : ' <span class="text-xs text-ink-400">제품 ' + esc(String(a.per) + a.perUnit) + ' 기준</span>');
  }
  function cell(html) { return '<td class="border-t border-ink-100 px-3 py-3 align-top text-sm leading-relaxed text-ink-700">' + (html || '<span class="text-ink-300">–</span>') + "</td>"; }
  function row(label, cells) { return '<tr><th scope="row" class="w-28 border-t border-ink-100 bg-ink-50 px-3 py-3 text-left align-top text-xs font-bold text-ink-600">' + label + "</th>" + cells.map(cell).join("") + "</tr>"; }
  function pre(t) { return t ? '<div class="whitespace-pre-line">' + esc(t) + "</div>" : ""; }

  function render(list) {
    var found = list.filter(function (p) { return !!p; });
    document.title = (found.length ? found.map(function (p) { return p.name; }).join(" vs ") + " 비교" : "제품 비교") + " | " + ((window.SITE || {}).name || "영양제.kr");
    var head = '<tr><td class="px-3 py-3"></td>' + found.map(function (p) {
      var rest = found.filter(function (x) { return x.id !== p.id; }).map(function (x) { return x.id; });
      return '<th scope="col" class="px-3 py-3 text-left align-top"><a class="text-base font-extrabold text-ink-900 hover:text-brand-700" href="' + D.url("product.html") + "?id=" + encodeURIComponent(p.id) + '">' + esc(p.name) + "</a>" +
        '<div class="mt-1 text-xs font-normal text-ink-500">' + esc(p.company || "") + "</div>" +
        '<a class="mt-2 inline-block text-xs font-bold text-ink-400 underline hover:text-brand-700" href="' + (rest.length ? url(rest) : D.url("product-compare.html")) + '">비교에서 빼기</a></th>';
    }).join("") + "</tr>";
    /* 같은 성분은 한 줄로: 성분 사전 id 가 있으면 id, 없으면 공백·구두점을 뺀 이름으로 맞춘다('비타민B1'·'비타민 B1') */
    function amountKey(a) { return a.id ? "id:" + a.id : "n:" + String(a.label || "").replace(/[\s()\[\]·,._\-]/g, "").toLowerCase(); }
    var keys = [], labelOf = {};
    found.forEach(function (p) { (p.amounts || []).forEach(function (a) { var k = amountKey(a); if (!(k in labelOf)) { labelOf[k] = a.label; keys.push(k); } }); });
    var amountRows = keys.map(function (k) {
      return row(esc(labelOf[k]), found.map(function (p) { var a = (p.amounts || []).filter(function (x) { return amountKey(x) === k; })[0]; return a ? amountText(a) : ""; }));
    }).join("");
    var table = found.length ? '<div class="overflow-x-auto rounded-2xl border border-ink-100 bg-white shadow-card"><table class="w-full min-w-[36rem] border-collapse">' + "<thead>" + head + "</thead><tbody>" +
      row("제형", found.map(function (p) { return esc(p.shape || ""); })) +
      row("신고일", found.map(function (p) { return p.registeredAt ? esc(D.fmtDate(p.registeredAt)) : ""; })) +
      row("사전 연결 성분", found.map(function (p) {
        return (p.ingredients || []).filter(function (x) { return !!core.byId[x]; }).map(function (x) { return '<a class="mr-1 inline-block rounded-full bg-brand-50 px-2 py-0.5 text-xs font-bold text-brand-800 hover:underline" href="' + D.ingredientUrl(x) + '">' + esc(core.byId[x].name) + "</a>"; }).join(" ");
      })) +
      row("기능성", found.map(function (p) { return pre(p.function); })) +
      row("섭취 방법", found.map(function (p) { return pre(p.intake); })) +
      (amountRows ? '<tr><th colspan="' + (found.length + 1) + '" class="border-t border-ink-100 bg-brand-50 px-3 py-2 text-left text-xs font-extrabold text-brand-900">신고된 표시 함량</th></tr>' + amountRows : row("표시 함량", found.map(function () { return '<span class="text-xs text-ink-400">신고 정보에서 읽지 못했습니다. 제품 라벨을 확인하세요.</span>'; }))) +
      row("주의사항", found.map(function (p) { return pre(p.caution); })) +
      row("원재료", found.map(function (p) { return pre(p.rawMaterials); })) +
      "</tbody></table></div>" : "";
    var missing = list.length - found.length;
    app.innerHTML =
      (found.length < 2 ? '<p class="rounded-xl border border-ink-100 bg-white p-4 text-sm text-ink-600">' + (found.length ? "비교할 제품을 하나 더 골라 주세요." : "비교할 제품을 골라 주세요. 최대 " + MAX + "개까지 나란히 볼 수 있습니다.") + "</p>" : "") +
      (missing ? '<p class="mt-3 text-xs text-ink-400">주소의 제품 ' + missing + "개는 신고 목록에서 찾지 못했습니다.</p>" : "") +
      (table ? '<div class="mt-4">' + table + "</div>" : "") +
      (found.length < MAX ? '<div class="mt-6 rounded-2xl border border-ink-100 bg-white p-5"><label for="pc-search" class="text-sm font-bold text-ink-900">비교할 제품 추가</label>' +
        '<input id="pc-search" type="text" autocomplete="off" placeholder="제품명·제조사로 검색" class="mt-2 w-full rounded-xl border border-ink-200 px-4 py-3 text-sm" value="' + esc(q) + '"><ul id="pc-hits" class="mt-2 divide-y divide-ink-100"></ul></div>' : "") +
      '<p class="mt-6 text-xs leading-relaxed text-ink-400">출처: 식품의약품안전처 식품안전나라 건강기능식품 품목제조신고. 신고 내용을 그대로 나란히 놓은 것이며 어느 제품이 더 낫다는 뜻이 아닙니다. 표시 함량은 신고 기준규격에서 읽을 수 있는 줄만 옮겼고, 실제 제품 라벨이 우선합니다.</p>';
    D.icons(app);
    var inp = document.getElementById("pc-search");
    if (inp) inp.addEventListener("input", function () { q = inp.value; hits(found); });
    if (inp && q) hits(found);
  }

  function hits(found) {
    var box = document.getElementById("pc-hits"); if (!box) return;
    var text = q.trim();
    if (!text) { box.innerHTML = ""; return; }
    if (!extra.names) {
      box.innerHTML = '<li class="py-2 text-sm text-ink-400">제품 목록을 불러오는 중…</li>';
      if (!extra.loading) extra.loading = D.productNames().then(function (n) { extra.names = n && n.p ? n : { p: [], c: [], i: [] }; extra.match = D.productMatcher(extra.names); hits(found); }).catch(function () { extra.names = { p: [], c: [], i: [] }; });
      return;
    }
    var have = found.map(function (p) { return p.id; });
    var list = extra.match ? extra.match(text, 8).idx.map(function (i) { return extra.names.p[i]; }).filter(function (pp) { return have.indexOf(pp[0]) < 0; }) : [];
    box.innerHTML = list.length ? list.map(function (pp) {
      return '<li><a class="flex items-center justify-between gap-3 py-2.5 text-sm hover:text-brand-700" href="' + url(have.concat([pp[0]])) + '"><span class="font-bold text-ink-800">' + esc(pp[1]) + '</span><span class="shrink-0 text-xs text-ink-400">' + esc((extra.names.c || [])[pp[3]] || "") + "</span></a></li>";
    }).join("") : '<li class="py-2 text-sm text-ink-400">맞는 제품이 없습니다.</li>';
  }

  document.addEventListener("DOMContentLoaded", function () {
    app = document.getElementById("pc-app");
    Promise.all([D.core()].concat(ids.map(function (id) { return D.productDetail(id); }))).then(function (r) {
      core = r[0];
      render(r.slice(1));
    }).catch(function (e) { if (window.console) console.warn(e); app.innerHTML = '<p class="text-sm text-ink-500">데이터를 불러오지 못했어요. 잠시 뒤 다시 시도해 주세요.</p>'; });
  });
})();
