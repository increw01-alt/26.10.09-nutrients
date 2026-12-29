/* 가이드 페이지: 정적으로 생성된 본문에 쇼핑 버튼과 카드 넘기기 버튼만 붙입니다 */
(function () {
  "use strict";
  /* 넘겨 보는 카드(#cards): 이전·다음 버튼. 스크립트가 없어도 손으로 넘길 수 있다 */
  function initCards() {
    var list = document.querySelector(".gc-list"), nav = document.querySelector(".gc-nav");
    if (!list || !nav) return;
    var btn = nav.querySelectorAll("button");
    var calm = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    function update() {
      btn[0].disabled = list.scrollLeft < 5;
      btn[1].disabled = list.scrollLeft + list.clientWidth > list.scrollWidth - 5;
    }
    [-1, 1].forEach(function (dir, i) {
      btn[i].addEventListener("click", function () {
        list.scrollBy({ left: dir * (list.children[1].offsetLeft - list.children[0].offsetLeft), behavior: calm ? "auto" : "smooth" });
      });
    });
    list.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    nav.hidden = false;
    update();
  }
  document.addEventListener("DOMContentLoaded", function () {
    initCards();
    if (!window.Affiliate) return;
    window.Affiliate.ready().then(function () {
      document.querySelectorAll(".js-shop[data-query]").forEach(function (el) {
        el.innerHTML = window.Affiliate.buttonsHtml(el.getAttribute("data-query"), { size: "sm", short: true });
      });
      if (window.Data) window.Data.icons();
    });
  });
})();
