"""건물별 출입구 확인 그림(ref/floorplans/<코드>/entrances.svg)을 한 장에 모은다. 문제 있는 건물이 앞에 온다.

출력: ref/floorplans/entrances_overview.svg
사용: python tools/entrance_overview.py
"""
import os, re, json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FP = os.path.join(ROOT, 'ref', 'floorplans')
COLS, CW, CH, HEAD = 5, 340, 300, 34


def main():
    d = json.load(open(os.path.join(ROOT, 'data', 'entrances.json'), encoding='utf-8'))['건물']
    items = []
    for code, v in d.items():
        path = os.path.join(FP, code, 'entrances.svg')
        if not os.path.exists(path):
            continue
        g = v.get('맞춤', {})
        iou = max((a['IoU'] for a in g.values()), default=0)
        bad = [p for p in v['문제'] if not p.startswith('OSM 길이 닿지 않아 도면으로')]
        items.append((len(bad) == 0, iou, code, v, path, bad))
    items.sort(key=lambda t: (t[0], t[1]))
    rows = (len(items) + COLS - 1) // COLS
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{COLS * CW}" height="{rows * (CH + HEAD) + 40}" style="background:#fafafa;font-family:sans-serif">',
         f'<text x="10" y="26" font-size="18">출입구 자동 추출 모아보기 · {len(items)}개 · 빨간 테두리 = 자동 판정 문제 있음(앞쪽), 회색 = 문제 없음 · 회색 면=도면 1층, 주황 점선=OSM, 빨강 점=출입구</text>']
    for k, (ok, iou, code, v, path, bad) in enumerate(items):
        x, y = (k % COLS) * CW, 40 + (k // COLS) * (CH + HEAD)
        s = open(path, encoding='utf-8').read()
        vb = re.search(r'viewBox="([^"]+)"', s).group(1)
        inner = s[s.index('>', s.index('<svg')) + 1: s.rindex('</svg>')]
        inner = re.sub(r'<text[^>]*>[^<]*· IoU[^<]*</text>', '', inner)   # 개별 제목은 뺀다
        o.append(f'<rect x="{x + 3}" y="{y + 3}" width="{CW - 6}" height="{CH + HEAD - 6}" fill="#fff" stroke="{"#bbb" if ok else "#e0301e"}" stroke-width="{1 if ok else 2.5}"/>')
        o.append(f'<text x="{x + 10}" y="{y + 20}" font-size="13" font-weight="bold">{code} {v["건물명"][:16]} · IoU {iou:.2f} · 문 {len(v.get("출입", []))}</text>')
        if bad:
            o.append(f'<text x="{x + 10}" y="{y + 34}" font-size="10" fill="#c0392b">{" / ".join(bad)[:70]}</text>')
        o.append(f'<svg x="{x + 6}" y="{y + HEAD + 4}" width="{CW - 12}" height="{CH - 10}" viewBox="{vb}" preserveAspectRatio="xMidYMid meet">{inner}</svg>')
    o.append('</svg>')
    out = os.path.join(FP, 'entrances_overview.svg')
    open(out, 'w', encoding='utf-8').write('\n'.join(o))
    print(out, len(items), '문제', sum(1 for t in items if not t[0]))


if __name__ == '__main__':
    main()
