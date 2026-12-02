"""날짜별 트렌드 노트(YYYY/MM/YYYY-MM-DD.md)를 읽어 README.md 색인과 glossary.md 용어집을 다시 만든다.

사용법: python scripts/build_index.py
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NOTE_GLOB = "20[0-9][0-9]/[01][0-9]/*.md"

README_HEAD = """# 🤖 AI · 모빌리티 기술 트렌드 로그 🚗

자동차 소프트웨어 개발자를 목표로, AI와 모빌리티 분야의 기술 소식을 매일 정리하는 기록입니다.
원문은 티스토리 [DAILY TECH LOG](https://nnginii.tistory.com/category/DAILY%20TECH%20LOG)에 올리고, 이 저장소에는 같은 글을 마크다운으로 보관하며 색인과 용어집을 함께 관리합니다.

## 정리 방식

- 하루 3~5개 소식을 **AI**와 **모빌리티**로 나눠 정리합니다.
- 각 소식은 사실 요약과 해석을 분리하고, 발표 단계와 실제 적용 단계를 구분해서 씁니다.
- 처음 등장한 기술 용어는 `관련 개념`으로 풀어 쓰고, [용어집](glossary.md)에 모읍니다.
- 모든 소식에는 공식 발표나 언론 보도 출처를 함께 남깁니다.

## 저장소 구조

```
.
├── README.md            # 전체 색인 (이 문서)
├── glossary.md          # 관련 개념 용어집
├── TEMPLATE.md          # 새 노트 작성 템플릿
├── .github/workflows/
│   └── sync-tistory.yml # 매일 밤 티스토리 새 글 자동 반영
├── scripts/
│   ├── build_index.py   # README 색인·용어집 자동 생성
│   ├── sync_tistory.py  # 티스토리 RSS → 마크다운 노트 변환·커밋
│   └── make_history.py  # 게시 시각 기준 커밋 기록 생성
└── 2026/
    └── 11/
        └── 2026-11-11.md …
```
"""


def parse_note(path: Path):
    text = path.read_text(encoding="utf-8")
    date = path.stem
    original = re.search(r"^original:\s*(\S+)", text, re.M).group(1)
    items, section = [], None
    for line in text.splitlines():
        if re.match(r"^## .*AI 트렌드", line):
            section = "AI"
        elif re.match(r"^## .*모빌리티 트렌드", line):
            section = "Mobility"
        elif re.match(r"^## ", line):
            section = None
        m = re.match(r"^### \d+\.\s*(.+)$", line)
        if m and section:
            items.append((section, m.group(1).strip()))
    concepts = re.findall(r"^#### 📘 관련 개념 \| (.+)\n\n(.+)$", text, re.M)
    return {"date": date, "path": path.relative_to(ROOT).as_posix(),
            "original": original, "items": items, "concepts": concepts}


def build():
    notes = sorted((parse_note(p) for p in ROOT.glob(NOTE_GLOB)), key=lambda n: n["date"])
    n_items = sum(len(n["items"]) for n in notes)

    glossary = {}
    for n in notes:
        for term, desc in n["concepts"]:
            glossary.setdefault(term.strip(), (desc.strip(), n["date"], n["path"]))

    out = [README_HEAD]
    if notes:
        out.append(f"## 기록 현황\n\n"
                   f"- 기간: {notes[0]['date']} ~ {notes[-1]['date']}\n"
                   f"- 노트 {len(notes)}편 · 소식 {n_items}건 · 용어 {len(glossary)}개\n")

    months = {}
    for n in notes:
        months.setdefault(n["date"][:7], []).append(n)
    out.append("## 색인\n")
    for month in sorted(months, reverse=True):
        y, m = month.split("-")
        out.append(f"### {y}년 {int(m)}월\n")
        out.append("| 날짜 | 🤖 AI | 🚗 모빌리티 | 원문 |")
        out.append("|---|---|---|---|")
        for n in sorted(months[month], key=lambda x: x["date"], reverse=True):
            ai = "<br>".join(f"· {t}" for s, t in n["items"] if s == "AI") or "-"
            mo = "<br>".join(f"· {t}" for s, t in n["items"] if s == "Mobility") or "-"
            out.append(f"| [{n['date'][5:]}]({n['path']}) | {ai} | {mo} | [티스토리]({n['original']}) |")
        out.append("")
    (ROOT / "README.md").write_text("\n".join(out), encoding="utf-8")

    g = ["# 📘 용어집\n",
         "트렌드 노트의 `관련 개념`에서 다룬 용어를 모았습니다. 날짜를 누르면 처음 등장한 노트로 이동합니다.\n",
         "| 용어 | 설명 | 처음 등장 |", "|---|---|---|"]
    for term in sorted(glossary, key=str.casefold):
        desc, date, path = glossary[term]
        g.append(f"| **{term}** | {desc.replace('|', '/')} | [{date}]({path}) |")
    (ROOT / "glossary.md").write_text("\n".join(g) + "\n", encoding="utf-8")
    print(f"notes={len(notes)} items={n_items} terms={len(glossary)}")


if __name__ == "__main__":
    build()
