"""티스토리 DAILY TECH LOG의 새 글을 가져와 날짜별 노트로 저장하고, 글마다 게시 시각으로 커밋한다.

- RSS에서 최근 글 목록을 읽고, 제목이 '[AI, 모빌리티] ... 기술 트렌드 정리' 형식인 글만 처리한다.
- 이미 저장된 글(front matter의 original 주소가 같은 글)은 건너뛴다.
- 기존 노트와 본문이 똑같은 글(다른 날 글을 복사한 경우)은 저장하지 않고 경고만 남긴다.
- 커밋 작성자는 git 설정을 따르고, 커밋 날짜는 티스토리 게시 시각을 쓴다.

사용법: python scripts/sync_tistory.py [--no-commit]
"""
import os
import re
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_index  # noqa: E402

BLOG = "https://nnginii.tistory.com"
TITLE_RE = re.compile(r"\[AI,?\s*모빌리티\].*?(\d{1,2})월\s*(\d{1,2})일\s*기술 트렌드")
UA = {"User-Agent": "Mozilla/5.0 (ai-mobility-trends sync)"}
SKIP_CLASSES = {"another_category", "container_postbtn", "revenue_unit_wrap"}


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


# ---------- HTML -> Markdown ----------

def to_md(node) -> str:
    out = []
    for n in node.children:
        if isinstance(n, NavigableString):
            out.append(str(n))
            continue
        if not isinstance(n, Tag):
            continue
        t = n.name.lower()
        if t in ("script", "style", "iframe", "noscript", "img", "figure"):
            continue
        if SKIP_CLASSES & set(n.get("class") or []) or (n.get("id") or "").startswith("ad"):
            continue
        inner = to_md(n)
        if t == "a":
            href = n.get("href") or ""
            href = re.sub(r"[?&]utm_source=chatgpt\.com", "", href)
            out.append(f"[{inner.strip()}]({href})" if href.startswith("http") else inner)
        elif re.fullmatch(r"h[1-6]", t):
            out.append(f"\n\n{'#' * int(t[1])} {inner.strip()}\n\n")
        elif t == "li":
            out.append(f"\n- {inner.strip()}")
        elif t == "br":
            out.append("\n")
        elif t in ("p", "div", "ul", "ol", "blockquote", "table", "tr"):
            out.append(f"\n{inner}\n")
        elif t in ("b", "strong"):
            out.append(f"**{inner.strip()}**" if inner.strip() else inner)
        elif t == "hr":
            out.append("\n---\n")
        else:
            out.append(inner)
    return "".join(out)


def normalize(text: str) -> str:
    t = text.replace(" ", " ")
    t = re.sub(r"[ \t]+\n", "\n", t)
    # 링크 미리보기 카드: 링크 글자 안에 줄바꿈이 있으면 첫 줄만 남긴다.
    t = re.sub(r"\[([^\]\n]*)\n[^\]]*\]\((https?:[^)]+)\)", lambda m: f"[{m.group(1).strip()}]({m.group(2)})", t)
    t = re.sub(r"^\**\s*🤖\s*\**\s*오늘의 트렌드 한줄 소개\s*\**\s*🚗\**\s*$", "## 🤖 오늘의 트렌드 한줄 소개 🚗", t, flags=re.M)
    t = re.sub(r"^(#{2,4}) \*\*(.+?)\*\*\s*$", r"\1 \2", t, flags=re.M)
    t = re.sub(r"^### (\d+)\.\s*", r"### \1. ", t, flags=re.M)
    t = re.sub(r"^\*\*관련 개념\s*\|\s*(.+?)\*\*\s*$", r"#### 📘 관련 개념 | \1", t, flags=re.M)
    t = re.sub(r"^\*\*관련 기사\*\*\s*$", "#### 🔗 관련 기사", t, flags=re.M)

    lines, seen = [], set()
    for line in t.split("\n"):
        m = re.fullmatch(r"\s*\[(.+)\]\((https?:[^)]+)\)\s*", line)
        if m:
            if m.group(2) in seen:
                continue
            seen.add(m.group(2))
            label = re.sub(r"\s+[—–-]\s+", " | ", m.group(1), count=1)
            lines.append(f"- [{label}]({m.group(2)})")
        else:
            # 본문 끝에 붙은 출처 칩 링크([매체](url))는 관련 기사에 있으므로 지운다.
            line = re.sub(r"\s*\[[^\]]{1,30}\]\(https?:[^)]+\)\s*$", "", line) if not line.lstrip().startswith("- [") else line
            lines.append(line.lstrip())
    t = "\n".join(lines)

    t = re.sub(r"([^\n])\n(#{2,4} )", r"\1\n\n\2", t)
    t = re.sub(r"^(#{2,4} [^\n]+)\n(?!\n)", r"\1\n\n", t, flags=re.M)
    t = re.sub(r"(\n- \[[^\n]+)\n\n(?=- \[)", r"\1\n", t)
    t = re.sub(r"(\n- \[[^\n]+)\n\n(?=- \[)", r"\1\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


# ---------- 노트 ----------

def existing_notes():
    notes = {}
    for p in ROOT.glob(build_index.NOTE_GLOB):
        text = p.read_text(encoding="utf-8")
        m = re.search(r"^original:\s*(\S+)", text, re.M)
        if m:
            notes[m.group(1)] = p
    return notes


def body_of(text: str) -> str:
    m = re.search(r"## 🤖 오늘의 트렌드 한줄 소개 🚗(.*?)<!-- 💭", text, re.S)
    return re.sub(r"\s+", "", m.group(1)) if m else ""


def build_note(url: str):
    html = fetch(url)
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.find("meta", property="og:title") or {}).get("content", "")
    pub = (soup.find("meta", property="article:published_time") or {}).get("content", "")
    m = TITLE_RE.search(title)
    if not (m and pub):
        return None
    body_el = soup.select_one(".contents_style") or soup.select_one(".tt_article_useless_p_margin")
    if body_el is None:
        print(f"! 본문을 찾지 못함: {url}")
        return None
    year = pub[:4]
    mm, dd = int(m.group(1)), int(m.group(2))
    date = f"{year}-{mm:02d}-{dd:02d}"
    body = normalize(to_md(body_el))
    text = (
        f'---\ntitle: "[AI, 모빌리티] {year}년 {mm}월 {dd}일 기술 트렌드 정리"\n'
        f"date: {date}\npublished: {pub}\noriginal: {url}\n---\n\n"
        f"# {year}년 {mm}월 {dd}일 AI · 모빌리티 기술 트렌드\n\n"
        f"> 📝 원문: [티스토리 DAILY TECH LOG]({url})\n\n{body}\n\n"
        f"<!-- 💭 내 관점: 자동차 SW 개발자 시선에서 본 시사점을 1~2줄 추가 -->\n"
    )
    return {"date": date, "published": pub, "url": url, "text": text}


def git(*args, env=None):
    subprocess.run(["git", *args], cwd=ROOT, check=True, env=env)


def main():
    commit = "--no-commit" not in sys.argv
    rss = ET.fromstring(fetch(f"{BLOG}/rss"))
    links = []
    for item in rss.iter("item"):
        title = item.findtext("title") or ""
        link = (item.findtext("link") or "").split("?")[0]
        if TITLE_RE.search(title) and link:
            links.append(link)

    have = existing_notes()
    bodies = {body_of(p.read_text(encoding="utf-8")): p for p in have.values()}
    fetched = [n for n in (build_note(link) for link in links if link not in have) if n]
    fetched.sort(key=lambda n: n["published"])

    # 먼저 올린 글을 기준으로, 본문이 같은 나중 글은 건너뛴다.
    new = []
    for note in fetched:
        key = body_of(note["text"])
        dup = bodies.get(key)
        if dup:
            print(f"! {note['date']} 글({note['url']})이 {Path(dup).name}와 본문이 같아서 건너뜀")
            continue
        bodies[key] = f"{note['date']}.md"
        new.append(note)

    for note in new:
        y, m, _ = note["date"].split("-")
        path = ROOT / y / m / f"{note['date']}.md"
        if path.exists():
            print(f"! {path.name}가 이미 있어서 건너뜀 ({note['url']})")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(note["text"], encoding="utf-8")
        build_index.build()
        print(f"+ {note['date']} ({note['published']})")
        if commit:
            env = dict(os.environ, GIT_AUTHOR_DATE=note["published"], GIT_COMMITTER_DATE=note["published"])
            git("add", "-A", env=env)
            git("commit", "-q", "-m", f"{note['date']} AI·모빌리티 기술 트렌드 정리", env=env)

    if not new:
        print("새 글 없음")


if __name__ == "__main__":
    main()
