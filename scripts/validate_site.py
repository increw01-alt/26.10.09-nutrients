"""로컬·GitHub Actions·Cloudflare 공통 배포 검증. API 호출·커밋·푸시 없음.

준비: npm ci && python -m pip install -r requirements-ci.txt
실행: python scripts/validate_site.py [--baseline-ref HEAD]
자산·생성 HTML은 재생성한다. 한 단계라도 실패하면 즉시 비정상 종료한다.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def validation_commands(baseline_ref: str | None = None) -> list[list[str]]:
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm") or "npm"
    node = shutil.which("node") or "node"
    health = [sys.executable, "scripts/check_data_health.py"]
    if baseline_ref:
        health += ["--baseline-ref", baseline_ref]
    tests = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "tests").glob("*.test.mjs"))
    if not tests:
        raise RuntimeError("JavaScript 테스트 파일이 없습니다")
    return [
        health,
        [npm, "run", "assets"],
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        [node, "--test", *tests],
        [sys.executable, "scripts/build_site.py"],
        [sys.executable, "scripts/check_site.py"],
        health,
    ]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline-ref")
    args = ap.parse_args()
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    for command in validation_commands(args.baseline_ref):
        print("\n[검증] " + " ".join(command), flush=True)
        try:
            subprocess.run(command, cwd=ROOT, env=env, check=True, timeout=180)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            print(f"[실패] 배포 검증을 중단합니다: {exc}", file=sys.stderr)
            return 1
    print("\n[통과] 데이터·자산·Python/JavaScript 테스트·빌드·사이트 검증 완료")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
