# 자동 수집·배포 검증 운영 (2026-11-12)

## 적용 상태

- 로컬 작업 브랜치: `codex/automation-validation-2026-11-12`. 이 문서 작성 시 푸시·배포·Cloudflare 설정 변경 전이다.
- 운영 기본 브랜치: `claude/supplement-info-compatibility-site-1o2qrj`.
- Cloudflare Pages 프로젝트: `26-10-09-nutrients`, 운영 도메인: `https://xn--og5b1hx9c.kr`.
- 기존 Cloudflare Git 연동은 GitHub Actions의 성공을 기다리지 않는다. **아래 빌드 명령을 Cloudflare에 적용하기 전까지 직접 푸시의 운영 배포 차단은 활성화되지 않는다.**

## 공통 검증

프로젝트 루트에서 `python scripts/validate_site.py`를 실행한다. API 키를 읽어 수집하거나 커밋·푸시하지 않는다. 자산과 생성 HTML·meta는 재생성한다.

1. 제품 전체 목록·의약품 색인·원료·뉴스가 비어 있지 않은지, 실제 건수와 메타 건수·수집 시각이 있는지 검사.
2. Tailwind CSS와 아이콘 재생성.
3. Python 테스트 전체 실행(빌드·앱 설정·이미지 변환·수집 규칙·검증 실패 처리 포함).
4. JavaScript 테스트 전체 실행(저장·궁합 시간표·알림·서비스워커 등).
5. 정적 사이트 빌드.
6. 내부 링크·sitemap·JSON-LD·중복 제목·색인 점검.
7. 데이터 검사 재실행.

어느 단계든 실패하거나 180초를 초과하면 즉시 종료 코드 1로 중단한다. `check_site.py`의 실패는 차단하고, 기존 경고는 로그에 남겨 검토한다. `--baseline-ref HEAD`를 추가하면 수집 전 커밋 대비 건수가 20% 넘게 줄었을 때도 중단한다. 20%는 운영 검토 기준이며 공공기관의 품질 기준이 아니다. 실제 대량 회수·데이터 정리인 경우 원인과 원본을 확인한 뒤 별도 검토한다.

## GitHub Actions

| 파일 | 실행·보호 |
|---|---|
| `update-data.yml` | 매일 03:15 KST 예약. 정기·일반 수동 실행 10분. 명시적으로 `products_max_rows=0`을 입력한 수동 전체 백필만 기존 70분 한도 유지. 검증을 통과한 결과만 커밋 |
| `build-assets.yml` | 운영 브랜치의 자산·데이터·템플릿·테스트 변경. 10분. 자동 커밋 전 공통 검증 |
| `validate-site.yml` | PR·push·수동 실행. 읽기 권한, Secrets 없이 10분 검증. PR 결과 이름: `Validate site / validate` |
| `deploy-pages.yml` | 기존 GitHub Pages용 대체 경로. 현재 Cloudflare 운영 경로와 별개. 수동 또는 `main` push 시 업로드 전 동일 검증 |

- 두 자동 커밋 작업은 `site-write-${{ github.ref }}` 동시 실행 그룹을 공유하고 새 실행이 이전 실행을 취소한다. 서로 다른 소스를 검증 없이 합쳐 푸시하지 않는다.
- 커밋 직전 원격 브랜치와 시작 커밋을 비교한다. 중간에 다른 푸시가 있으면 실패로 종료한다. 강제 푸시·자동 rebase는 하지 않는다.
- `git add`는 데이터·사이트 생성 파일·CSS·아이콘으로 한정한다.
- 외부 API 실패 시 수집기의 기존 데이터 유지 동작은 그대로다. 수집 단계 시간 초과·검증 실패로 작업 전체가 실패하면 커밋하지 않아 기존 배포가 유지된다. 실행 제한을 낮추면 API가 느린 날에는 최신화가 건너뛰어질 수 있다.
- 의약품의 정기 수집 시간 예산은 240초, 단계 제한은 5분이다. 전체 작업 10분 제한이 우선한다. 백필은 시간 예산 1,200초를 유지한다.
- GitHub cron은 예약 시각의 정시 실행을 보장하지 않는다. 11월 12일 실행은 09:36 시작, 09:40 완료였다. 화면의 데이터별 실제 갱신 시각을 기준으로 본다.

## Cloudflare에서 적용할 값 (승인 후)

Workers & Pages → `26-10-09-nutrients` → Settings → Builds & deployments에서 Production과 Preview에 동일하게 적용한다.

| 항목 | 값 |
|---|---|
| Framework preset | None |
| Production branch | `claude/supplement-info-compatibility-site-1o2qrj` 유지 |
| Root directory | 저장소 루트(기존 값 유지) |
| Build output directory | `/` (기존 값 유지) |
| Build command | `python -m pip install -r requirements-ci.txt && npm ci && python scripts/validate_site.py` |
| 환경변수 | `PYTHON_VERSION=3.12`, `NODE_VERSION=22`, `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8` |
| API·서명 비밀값 | 추가 불필요. 수집·앱 서명 키는 기존 GitHub Secrets에만 유지 |

Cloudflare는 빌드 명령의 비정상 종료 코드로 배포 실패를 판단한다. GitHub의 검사 결과만 추가해서는 같은 효과가 나지 않는다.

적용 순서:

1. 변경·로컬 검증 결과 승인 후 Cloudflare 빌드 명령을 먼저 설정한다. 설정 직후 옛 커밋이 자동 빌드되면 새 파일이 없으므로 실패할 수 있으나 기존 성공 배포는 유지한다.
2. 작업 브랜치 푸시 → PR 생성 → GitHub 검증과 Cloudflare Preview 빌드 성공 확인.
3. 운영 브랜치 반영은 별도 확인 후 진행. PR 필수 검사 설정을 사용할 경우 `Validate site / validate`를 선택한다(권한 설정 변경은 아직 하지 않음).
4. 운영 배포의 커밋 SHA, 홈페이지·`/today`·성분 페이지, `/data/meta.json`의 데이터별 갱신 시각을 확인한다.

검증 도입을 위해 DNS·도메인 연결·GA4·제휴 설정을 바꿀 필요는 없다.

## 실패 확인·로컬 재현

이번 변경에서 Tailwind의 간접 개발 의존성 `postcss-selector-parser`를 6.1.4에서 6.1.6으로 패치했다. 주 버전 변경 없이 [GHSA-rj75-hqrm-r3gf](https://github.com/advisories/GHSA-rj75-hqrm-r3gf)의 영향을 받는 버전을 교체했고, 잠금 파일 기준 `npm ci` 감사 결과는 취약점 0건이었다(2026-11-12 확인). 서비스 이용자를 대상으로 한 침해가 발견되었다는 의미는 아니다.

GitHub Actions의 실패 단계 로그와 Job summary를 먼저 확인한다. Cloudflare는 해당 Deployment의 Build log를 확인한다. 빌드 시각과 수집 시각은 다르다. `data/meta.json`의 `products.updatedAt`·`drugs.updatedAt` 등을 확인한다.

PowerShell, `C:\Users\OK\Desktop\블로그이미지\26.10.12 영양제.kr`:

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$pythonExe = 'C:\Users\OK\AppData\Local\Python\pythoncore-3.14-64\python.exe'
& $pythonExe -m pip install -r requirements-ci.txt
if ($LASTEXITCODE -ne 0) { throw 'Python 의존성 설치 실패' }
npm.cmd ci
if ($LASTEXITCODE -ne 0) { throw 'npm 설치 실패' }
& $pythonExe scripts/validate_site.py --baseline-ref HEAD
if ($LASTEXITCODE -ne 0) { throw '배포 검증 실패' }
git diff --check
git status --short
```

이 PC의 `python` 명령은 WindowsApps 별칭 실행에 실패했으므로 확인된 실제 경로를 썼다. 다른 PC·Linux에서는 설치된 Python 경로를 사용한다. 검증으로 생기는 `data/meta.json`의 빌드 시각만 변경된 경우 수집 시각과 혼동하지 않는다.

공식 근거(확인 2026-11-12): [Cloudflare 빌드 설정](https://developers.cloudflare.com/pages/configuration/build-configuration/), [GitHub workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax).
