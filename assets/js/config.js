/* =========================================================
 * 사이트 전역 설정 — 실제 정보로 교체해서 사용하세요.
 * (이 파일만 수정하면 브랜드명·도메인·제휴 ID가 전체 페이지에 반영됩니다)
 * ========================================================= */
window.SITE = {
  name: "영양제.kr",                             // 브랜드명 (도메인과 동일하게 사용)
  nameEn: "yeongyangje.kr",
  tagline: "영양제 추천 · 궁합 · 복용 가이드",
  url: "https://xn--og5b1hx9c.kr",             // 영양제.kr (퓨니코드 표기 — canonical·OG·sitemap에 사용)
  description: "영양제 추천 성분, 영양제 궁합, 먹는 시간과 순서까지. 성분별 효능·권장량·주의사항과 식약처 건강기능식품 정보, 고민별·대상별 영양제 가이드를 제공합니다.",
  contactEmail: "help@usdt.io.kr",                 // 문의 이메일 (소개·이용약관·푸터에 반영)
  // 푸터 사업자 정보 — 사업자등록증(2026-12-24 정정)·건강기능식품 영업신고증 표기 그대로. 빌드(footer_business)도 이 줄을 읽으므로 형식을 유지한다
  business: [
    { label: "상호", value: "해피웨이브" },
    { label: "대표", value: "정재욱" },
    { label: "사업자등록번호", value: "278-04-03457" },
    { label: "건강기능식품 영업신고", value: "제2026-0311330호" },
    { label: "주소", value: "전남광주통합특별시 서구 시청로 60, 803호(치평동, 상무 대라수 오피스텔)" }
  ],
  ogImage: "assets/images/og-default.png",       // 소셜 공유 썸네일 PNG 1200x630 (디자인 원본은 scripts/make_og_image.py 로 재생성)
  // 검색엔진 소유 확인 메타태그 값 (없으면 빈 문자열 유지)
  naverSiteVerification: "ea7f0a747323533a9bc41af6ff79b0e82413bfd6",                     // 네이버 서치어드바이저 HTML 태그의 content 값 → python scripts/build_site.py 실행 시 index.html 에 삽입
  googleSiteVerification: "",                    // 구글 서치콘솔 HTML 태그의 content 값 (DNS 방식으로 확인했다면 비워 둬도 됨)
  gaMeasurementId: "G-ZYTWT7L92T",                // Google Analytics 4 측정 ID (2026-10-19 속성 영양제.kr, 웹 스트림). 비우면 분석 스크립트를 싣지 않음. layout.js 가 로컬·pages.dev 미리보기에서는 제외
  // 앱 스토어 주소 — 앱 안내 배너(layout.js)와 메인의 스토어 표시가 함께 쓴다. App Store 는 심사 중(2026-12-23 제출)이라 비워 두면 '심사 중' 안내가 나오고, 승인 뒤 주소를 넣으면 내려받기 링크로 바뀐다
  apps: {
    android: "https://play.google.com/store/apps/details?id=kr.yeongyangje.app",
    ios: ""
  },
  appShopping: false                             // 앱(Capacitor) 안에서 쇼핑 버튼·제휴 고지를 보일지. 쿠팡 파트너스 최종승인 뒤 앱을 채널로 등록하고 true 로 (app.js 가 html.app-noshop 으로 반영)                // Google Analytics 4 측정 ID (2026-10-19 속성 영양제.kr, 웹 스트림). 비우면 분석 스크립트를 싣지 않음. layout.js 가 로컬·pages.dev 미리보기에서는 제외
};

/* ---------------------------------------------------------
 * 제휴(어필리에이트) 설정
 *  - 링크프라이스: affiliateId(A로 시작하는 ID)와 머천트 코드를 입력하면
 *    11번가·G마켓·옥션 링크가 자동으로 딥링크로 감싸집니다.
 *    머천트 코드는 링크프라이스 관리자 > 머천트 목록에서 확인 후 수정하세요.
 *  - 쿠팡 파트너스: scripts/build_affiliate_links.py 가 API로 딥링크를 생성해
 *    data/deeplinks.json 에 저장합니다. (키 없으면 일반 검색 링크로 연결)
 * --------------------------------------------------------- */
window.AFFILIATE = {
  linkprice: {
    enabled: false,                              // 2026-12-23 중지: 광고 심의 확인 전까지 일반 링크만 쓴다 (승인은 2026-10-16). 켤 때 아래 disclosure·소개·가이드·궁합 체크·개인정보처리방침 문구도 함께 바꾼다
    affiliateId: "A100708741",                   // 링크프라이스 어필리에이트 ID (링크에 그대로 노출되는 값)
    // 머천트 코드 (링크프라이스 머천트 목록 2026-10-16 기준). 여기 있는 shop key 만 제휴 링크로 바뀌고, 없는 쇼핑몰은 일반 검색 링크로 간다.
    // 승인완료: gmarket(G마켓)·auction(옥션)·dswellife(대상웰라이프 웰라이프몰, 최대 7%)·iherb(아이허브)·lotteon·cjbrand·pulmuone·emart
    // 11st(11번가)도 승인완료(12-29 확인) — 검색 버튼까지 제휴로 바꿀 때 아래에 "11st": "11st" 추가. coupang 도 링크프라이스 경유 승인대기(현재 쿠팡 버튼은 쿠팡 파트너스 직접 연동)
    merchants: {
      "gmarket": "gmarket",
      "auction": "auction",
      "wellife": "dswellife",
      "iherb": "iherb"
    },
    // 링크프라이스 딥링크 형식 — 관리자 페이지의 '딥링크 생성' 형식과 다르면 여기만 수정
    buildUrl: function (merchantCode, targetUrl) {
      return "https://click.linkprice.com/click.php?m=" + encodeURIComponent(merchantCode) +
        "&a=" + encodeURIComponent(window.AFFILIATE.linkprice.affiliateId) +
        "&l=9999&l_cd1=3&l_cd2=0&tu=" + encodeURIComponent(targetUrl);
    }
  },
  coupang: {
    enabled: false,                              // TODO: 쿠팡 파트너스 승인 후 true (딥링크는 스크립트로 생성)
    subId: "yeongyangje"                          // 서브 ID (채널 구분용)
  },
  // color 는 흰 글씨가 읽히도록 브랜드 색을 어둡게 맞춘 값(대비 4.5:1 이상, 테스트가 확인).
  // 표시할 쇼핑몰 목록 (순서대로 버튼 노출). searchUrl 은 검색어로 상품 목록을 여는 주소
  shops: [
    { key: "coupang", label: "쿠팡", short: "쿠팡", color: "#df211c", network: "coupang",
      searchUrl: function (q) { return "https://www.coupang.com/np/search?q=" + encodeURIComponent(q); } },
    { key: "11st", label: "11번가", short: "11번가", color: "#e30032", network: "linkprice",
      searchUrl: function (q) { return "https://search.11st.co.kr/Search.tmall?kwd=" + encodeURIComponent(q); } },
    { key: "gmarket", label: "G마켓", short: "G마켓", color: "#008428", network: "linkprice",
      searchUrl: function (q) { return "https://browse.gmarket.co.kr/search?keyword=" + encodeURIComponent(q); } },
    { key: "wellife", label: "웰라이프몰", short: "웰라이프", color: "#6b4fbb", network: "linkprice",   // 대상웰라이프 공식몰(뉴케어·락피도·건강식품), 검색 결과 /products/result?query=
      searchUrl: function (q) { return "https://www.wellife.co.kr/products/result?query=" + encodeURIComponent(q); } },
    { key: "iherb", label: "아이허브", short: "아이허브", color: "#438000", network: "linkprice",
      searchUrl: function (q) { return "https://kr.iherb.com/search?kw=" + encodeURIComponent(q); } },
    { key: "naver", label: "네이버쇼핑", short: "네이버", color: "#02833b", network: null,
      searchUrl: function (q) { return "https://search.shopping.naver.com/search/all?query=" + encodeURIComponent(q); } }
  ],
  // 쇼핑 링크 안내 문구 — 제휴 링크는 shop.html(링크프라이스 관리자에서 변환한 주소)에만 있다. 쇼핑몰 버튼까지 제휴로 바꾸면 쿠팡 파트너스 필수 문구가 든 제휴 고지로 되돌린다
  disclosure: "'쇼핑' 메뉴의 링크(쿠팡 제외)로 구매하시면 사이트가 수수료를 받습니다. 그 밖의 쇼핑몰 버튼은 일반 검색 링크이며 수수료가 없습니다."
};
