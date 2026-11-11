"""노트마다 티스토리 게시 시각으로 커밋을 하나씩 만들어 GitHub 잔디가 날짜별로 찍히게 한다.

- 커밋 날짜는 각 노트 front matter의 `published` 값(실제 게시 시각)을 쓴다.
- 커밋마다 그 시점까지의 노트로 README 색인과 용어집을 다시 만든다.
- 작성자는 이 컴퓨터의 git 설정(user.name, user.email)을 그대로 쓴다.
  잔디에 반영되려면 user.email이 GitHub 계정에 등록된 이메일이어야 한다.

사용법 (압축을 푼 폴더에서, .git 폴더가 없는 상태로):
    python scripts/make_history.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_index  # noqa: E402

NOTE_GLOB = "20[0-9][0-9]/[01][0-9]/*.md"


def git(*args, env=None):
    subprocess.run(["git", *args], cwd=ROOT, check=True, env=env)


def git_out(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip()


def main():
    if (ROOT / ".git").exists():
        sys.exit("이미 .git 폴더가 있습니다. 기존 기록을 지우려면 .git 폴더를 먼저 삭제하고 다시 실행하세요.")

    notes = []
    for p in ROOT.glob(NOTE_GLOB):
        m = re.search(r"^published:\s*(\S+)", p.read_text(encoding="utf-8"), re.M)
        if not m or "YYYY" in m.group(1):
            sys.exit(f"{p}: published 값이 없습니다.")
        notes.append((m.group(1), p))
    notes.sort()

    # 노트를 잠시 빼 두고 게시 순서대로 하나씩 되돌리며 커밋한다.
    stash = Path(tempfile.mkdtemp())
    for _, p in notes:
        dst = stash / p.relative_to(ROOT)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), dst)

    try:
        git("init", "-q", "-b", "main")
        if not git_out("config", "user.email"):
            sys.exit("git user.email이 설정되지 않았습니다. GitHub 계정 이메일로 설정한 뒤 다시 실행하세요.")

        for i, (published, p) in enumerate(notes):
            src = stash / p.relative_to(ROOT)
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), p)
            build_index.build()

            env = dict(os.environ, GIT_AUTHOR_DATE=published, GIT_COMMITTER_DATE=published)
            git("add", "-A", env=env)
            msg = f"{p.stem} AI·모빌리티 기술 트렌드 정리"
            if i == 0:
                msg += "\n\n저장소 구조, 템플릿, 색인 스크립트 추가"
            git("commit", "-q", "-m", msg, env=env)
            print(f"[{published}] {msg.splitlines()[0]}")
    finally:
        # 실패하더라도 노트 파일은 원래 자리로 돌려놓는다.
        for _, p in notes:
            src = stash / p.relative_to(ROOT)
            if src.exists():
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), p)
        shutil.rmtree(stash, ignore_errors=True)


if __name__ == "__main__":
    main()
