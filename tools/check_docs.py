"""문서 검사. 깃 커밋 전에 돈다 (.githooks/pre-commit).

막는 것
1. CLAUDE.md 5절 지도에 링크가 없는 문서/ 안의 .md
2. 문서와 README, CLAUDE.md 안의 상대 링크가 없는 파일을 가리킴

사용법: python tools/check_docs.py   (문제가 있으면 목록을 찍고 1을 돌려준다)
"""
import os, re, sys, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
bad = []

claude = open('CLAUDE.md', encoding='utf-8').read()
mapsec = claude[claude.index('## 5. 지도'):claude.index('## 6.')]
listed = {os.path.normpath(m.strip('<>')) for m in re.findall(r'\]\(<?([^)#>]+\.md)>?\)', mapsec)}
for f in glob.glob('문서/**/*.md', recursive=True):
    if os.path.normpath(f) not in listed:
        bad.append(f'지도에 없는 문서: {f}  → CLAUDE.md 3절 조건을 보고, 맞으면 5절 지도에 넣는다')

for f in glob.glob('문서/**/*.md', recursive=True) + ['README.md', 'CLAUDE.md']:
    for link in re.findall(r'\]\(([^)]+)\)', open(f, encoding='utf-8').read()):
        link = link.strip('<>')
        if re.match(r'[a-z]+:', link):
            continue
        path = link.split('#')[0]
        if path and '.' not in path and '/' not in path:
            continue  # 링크가 아니라 [](...) 모양의 글
        if path and not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(f), path))):
            bad.append(f'깨진 링크: {f} → {link}')

if bad:
    print('\n'.join(bad))
    sys.exit(1)
print('문서 검사 통과')
