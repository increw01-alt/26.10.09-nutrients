/* 성분 상세 페이지 i/<id>.html — 본문(상단·탭·섹션·옆 칸)은 빌드가 그린다(scripts/build_site.py render_page).
 * 여기서는 본문을 다시 그리지 않고, 기기·실시간 데이터가 필요한 부분만 덧붙인다:
 *   분류 그림(Illus SVG) · 탭 표시 · 쇼핑 버튼과 제휴 고지 · 이 성분의 신고 제품(data/products/top/<id>.json).
 * '내 영양제에 추가' 버튼의 상태는 layout.js 가 [data-my-add] 공통 처리로 맡는다.
 * 옛 주소 ingredient.html?id=<id> 는 정적 페이지로 보낸다. */
(function () {
  "use strict";
  var D = window.Data, esc = D.esc;

  function renderProducts(it, items, sample) {
    var el = document.getElementById("ingredient-products"); if (!el) return;
    items = (items || []).slice(0, 6);
    var html = (sample ? '<p class="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">아래 제품은 <strong>샘플 데이터</strong>입니다. 식약처 API 키를 설정하고 수집 스크립트를 실행하면 실제 신고 제품으로 교체됩니다.</p>' : "");
    if (!items.length) html += '<p class="text-sm text-ink-400">이 성분이 포함된 신고 제품이 아직 수집되지 않았습니다.</p>';
    else html += '<p class="mb-3 text-xs text-ink-500">식약처에 신고된 ' + esc(it.name) + ' 함유 제품 중 제품명에 성분이 드러나는 단일 목적 제품을 우선 보여드립니다.</p><div class="grid gap-3 sm:grid-cols-2">' + items.map(function (p) {
      return '<div class="rounded-xl border border-ink-100 p-4"><p class="font-bold text-ink-900">' + esc(p.name) + '</p><p class="mt-0.5 text-xs text-ink-500">' + esc(p.company) + (p.registeredAt ? ' · ' + esc(D.fmtDate(p.registeredAt)) + ' 신고' : "") + (p.shape ? ' · ' + esc(p.shape) : "") + '</p><p class="mt-2 line-clamp-2 whitespace-pre-line text-xs text-ink-600">' + esc(p.function || p.f || "") + '</p><div class="mt-3">' + window.Affiliate.buttonsHtml(p.shopQuery || p.name.replace(/^\[샘플\]\s*/, ""), { size: "sm", short: true }) + '</div></div>';
    }).join("") + "</div>";
    html += '<a href="' + D.productsUrl(it.id) + '" class="mt-4 inline-flex items-center gap-1 text-sm font-bold text-brand-700 hover:underline">' + esc(it.name) + ' 함유 제품 전체 보기 <i data-lucide="arrow-right" class="h-4 w-4"></i></a>';
    el.innerHTML = html; D.icons(el);
  }

  function initTabs() {
    var quick = document.getElementById("ingredient-quick"); if (!quick) return;
    function activate(tabId) { quick.querySelectorAll("a[data-tab]").forEach(function (x) { x.classList.toggle("active", x.getAttribute("data-tab") === tabId); }); }
    quick.addEventListener("click", function (e) { var a = e.target.closest("a[data-tab]"); if (a) activate(a.getAttribute("data-tab")); });
    try {   // 섹션이 화면 상단에 오면 해당 탭 표시
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) { if (en.isIntersecting) activate(en.target.id); });
      }, { rootMargin: "-140px 0px -70% 0px" });
      quick.querySelectorAll("a[data-tab]").forEach(function (a) { var el = document.getElementById(a.getAttribute("data-tab")); if (el) io.observe(el); });
    } catch (e) { /* 구형 브라우저 무시 */ }
  }

  function hydrate(app) {
    var ds = app.dataset, it = { id: ds.id, name: ds.name, shopQuery: ds.shopQuery };
    var I = window.Illus;
    if (I) app.querySelectorAll("[data-illus-cat]").forEach(function (el) { el.innerHTML = I.forCategory(el.getAttribute("data-illus-cat")); });
    initTabs();
    window.Affiliate.ready().then(function () {
      var btns = document.getElementById("ingredient-shop-buttons"); if (btns) { btns.innerHTML = window.Affiliate.buttonsHtml(it.shopQuery); D.icons(btns); }
      var disc = document.getElementById("ingredient-disclosure"); if (disc) disc.textContent = window.Affiliate.disclosure();
      // 목록 파일(수 MB) 대신 meta.json 으로 샘플 여부만 확인하고, 성분별 상위 파일만 불러옵니다
      D.meta().catch(function () { return {}; }).then(function (m) {
        var sample = !!(m && m.products && m.products.source === "sample");
        return D.productsTop(it.id).then(function (items) { renderProducts(it, items, sample); });
      }).catch(function () { var el = document.getElementById("ingredient-products"); if (el) el.innerHTML = ""; });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    var app = document.getElementById("ingredient-app");
    if (app && app.dataset.ssr === "1") { hydrate(app); return; }
    // 옛 주소 ingredient.html?id=<id> — 정적 페이지로 보내고, id 가 없거나 형식이 아니면 안내
    var id = D.qs("id");
    if (id && /^[a-z0-9-]+$/.test(id)) { location.replace(D.ingredientUrl(id)); return; }
    var hero = document.getElementById("ingredient-hero");
    if (hero) hero.innerHTML = '<div class="mx-auto max-w-3xl px-4 py-10 sm:px-6"><div class="rounded-2xl border border-rose-100 bg-rose-50 p-6"><h1 class="text-xl font-extrabold text-rose-700">성분을 찾을 수 없습니다</h1><p class="mt-2 text-sm text-rose-800">주소가 잘못되었거나 아직 등록되지 않은 성분입니다.</p><a class="mt-4 inline-block font-bold text-brand-700 underline" href="' + D.url("ingredients.html") + '">성분 사전으로 이동</a></div></div>';
    if (app) app.classList.remove("hidden");
    var ssr = document.getElementById("ssr"); if (ssr) ssr.remove();
  });
})();
