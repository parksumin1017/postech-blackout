"""학교 시설관리 도면(.gsd, XML)을 층마다 게임용 JSON + 확인용 SVG로 바꾼다.

입력:  ref/gsd/<건물코드>/<층코드>/*.gsd, ref/gsd/index.json (도면 사이트에서 받은 목록)
출력:  ref/floorplans/<건물코드>/<층>.json, <층>.svg, ref/floorplans/index.json

사용:  python tools/convert_floorplans.py [건물코드 ...]   (없으면 전부)

좌표는 도면 좌표 그대로(미터). 블록 참조는 위치/회전/배율/반전을 적용해 펼친다.
문, 계단, 승강기, 위생기구는 도면 작성자마다 레이어 이름이 달라서 규칙으로 찾는다.
찾은 근거는 항목마다 "근거"에 적는다.
"""
import sys, os, re, json, math, glob, html
import xml.etree.ElementTree as ET
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'ref')          # 목록의 FILE_PATH("gsd/P001/01/")는 여기 기준
OUT = os.path.join(ROOT, 'ref', 'floorplans')

# ---------- 분류 규칙 ----------
RE_TITLE = re.compile(r'TITLE', re.I)
RE_STAIR_LAYER = re.compile(r'계단|stair|논슬립', re.I)
RE_ELEV_LAYER = re.compile(r'EVTR|ELEV|엘리|승강', re.I)
RE_ELEV_TEXT = re.compile(r'^\s*(E\s*/?\s*\.?\s*V\.?|ELEV(\.|ATOR)?|엘리베이터|승강기)\s*$', re.I)
RE_UPDN_TEXT = re.compile(r'^\s*(UP|DN|DOWN)\s*$', re.I)
RE_SANI_LAYER = re.compile(r'위생|toilet|plumb|sani|^sol$|^wid$', re.I)
RE_SANI_NAME = re.compile(r'toilet|urinal|변기|소변|세면|lav|basin|sink|씽크|싱크|수전|샤워|욕조|bath|shower|\bwc|정수|^to[-_]?\d|^to-|^TO\d', re.I)
RE_DOOR_LAYER_BAD = re.compile(r'위생|toilet|가구|furn|^sol$|^wid$|dim|치수|title|냉난방|sym|^mk|bub|계단|stair|text|글자|문자|축|grid|cen', re.I)
SANI_KIND = [(re.compile(r'urinal|소변|to-?ur', re.I), '소변기'),
             (re.compile(r'toilet|변기|wc|to-?cl|TO\d', re.I), '변기'),
             (re.compile(r'lav|basin|세면|to-?la', re.I), '세면기'),
             (re.compile(r'shower|샤워', re.I), '샤워'),
             (re.compile(r'bath|욕조|to-?ba', re.I), '욕조'),
             (re.compile(r'sink|씽크|싱크', re.I), '싱크'),
             (re.compile(r'정수', re.I), '정수기'),
             (re.compile(r'수전', re.I), '수전')]
DOOR_R = (0.55, 1.9)      # 문짝 폭(호 반지름), 미터
DOOR_SWEEP = (78, 102)    # 문 여닫이 호의 각도


# ---------- 기하 ----------
def mat_mul(a, b):
    return (a[0]*b[0] + a[1]*b[3], a[0]*b[1] + a[1]*b[4], a[0]*b[2] + a[1]*b[5] + a[2],
            a[3]*b[0] + a[4]*b[3], a[3]*b[1] + a[4]*b[4], a[3]*b[2] + a[4]*b[5] + a[5])

IDENT = (1, 0, 0, 0, 1, 0)

def ap(m, p):
    return (m[0]*p[0] + m[1]*p[1] + m[2], m[3]*p[0] + m[4]*p[1] + m[5])

def det(m):
    return m[0]*m[4] - m[1]*m[3]

def v2(s):
    a = s.split('_')
    return (float(a[0]), float(a[1]))

def vec3(s):
    return [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?(?:[eE]-?\d+)?', s)]

def params(e):
    out = {}
    ps = e.find('Params')
    if ps is not None:
        for p in ps.findall('Prm'):
            v = p.find('V')
            out[p.get('Nm')] = v.text if v is not None else None
    return out

def ocs(e):
    """법선이 -Z이면 OCS의 X축이 뒤집힌다."""
    n = e.get('_norm')
    if n:
        z = float(n.split('_')[2])
        if z < 0:
            return (-1, 0, 0, 0, 1, 0)
    return IDENT

def ref_matrix(r):
    p = params(r)
    L = vec3(p.get('Location') or '0 0 0')
    a = float(p.get('Angle') or 0)
    S = vec3(p.get('Scale') or '1 1 1')
    ax = vec3(p.get('Axis') or '0 0 1')
    c, s = math.cos(a), math.sin(a)
    m = (c*S[0], -s*S[1], 0, s*S[0], c*S[1], 0)
    if len(ax) >= 3 and ax[2] < 0:
        # 법선 -Z: 블록 안쪽만 X 반전. 삽입점은 이미 도면(WCS) 좌표로 저장되어 있다
        # (삽입점까지 뒤집으면 건물이 -x 쪽에 거울상으로 하나 더 생긴다)
        m = mat_mul((-1, 0, 0, 0, 1, 0), m)
    return (m[0], m[1], L[0], m[3], m[4], L[1])

def poly_area(pts):
    a = 0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i+1) % len(pts)]
        a += x1*y2 - x2*y1
    return a / 2

def seg_dist(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    L = dx*dx + dy*dy
    t = 0 if L == 0 else max(0, min(1, ((p[0]-a[0])*dx + (p[1]-a[1])*dy) / L))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)

def poly_dist(p, poly):
    """점과 다각형 사이 거리(안이면 0)."""
    inside = False
    n = len(poly)
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i+1) % n]
        if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2-x1)*(p[1]-y1)/(y2-y1) + x1:
            inside = not inside
    if inside:
        return 0.0
    return min(seg_dist(p, poly[i], poly[(i+1) % n]) for i in range(n))

def rnd(p, k=3):
    return [round(p[0], k), round(p[1], k)]

def clean_text(s):
    s = re.sub(r'\\[A-Za-z][^;\\{}]*;', '', s)     # \fArial|b0; 같은 서식
    s = s.replace('\\P', ' ').replace('{', '').replace('}', '')
    return re.sub(r'\s+', ' ', s).strip()


# ---------- 펼치기 ----------
class Flat:
    def __init__(self):
        self.lines = []    # (a, b, layer, blockchain)
        self.arcs = []     # (c, r, a0, a1, layer, chain)  a0->a1 반시계
        self.circles = []  # (c, r, layer, chain)
        self.texts = []    # (txt, p, layer, chain, height)
        self.refs = []     # (name, m, layer, chain)  펼친 블록 참조(위생기구 판정용)
        self.rooms = []
        self.nonzero_loc = 0


def flatten(root):
    blocks = {}
    blockset = None
    for e in root.iter('Elm'):
        if e.get('Ty') == 'CdBlockSet':
            blockset = e
            break
    if blockset is not None:
        for b in blockset:
            if b.tag == 'Elm' and b.get('Ty') == 'CdBlock':
                blocks[b.get('Nm')] = b
    F = Flat()

    def eff_layer(e, parent_layer):
        l = e.get('_lyn') or '0'
        return parent_layer if (l == '0' and parent_layer) else l

    def walk(elems, m, parent_layer, chain, depth):
        for e in elems:
            if e.tag != 'Elm':
                continue
            t = e.get('Ty')
            if t in ('CdBlockSet', 'LayerSet', 'XcDocumentOption'):
                continue
            if t in ('SiteSet', 'Site', 'LevelSet', 'Level', 'CdDrawing', 'CdEntitySet'):
                walk(list(e), m, parent_layer, chain, depth)
                continue
            lay = eff_layer(e, parent_layer)
            if t == 'CdLine':
                p = params(e).get('Location')
                if p and any(abs(x) > 1e-9 for x in vec3(p)):
                    F.nonzero_loc += 1
                F.lines.append((ap(m, v2(e.get('_srt'))), ap(m, v2(e.get('_end'))), lay, chain))
            elif t == 'CdPolyline2d':
                mm = mat_mul(m, ocs(e))
                vs = [ap(mm, v2(v.get('_pos'))) for v in e if v.tag == 'Elm' and v.get('Ty') == 'CdVertex2d']
                closed = int(e.get('_flg') or 0) & 1
                for i in range(len(vs) - (0 if closed else 1)):
                    F.lines.append((vs[i], vs[(i+1) % len(vs)], lay, chain))
            elif t in ('CdArc', 'CdCircle'):
                mm = mat_mul(m, ocs(e))
                c0 = v2(e.get('_cent') or '0_0_0')
                r0 = float(e.get('_rad') or 0)
                c = ap(mm, c0)
                r = r0 * math.sqrt(abs(det(mm)))
                if t == 'CdCircle':
                    F.circles.append((c, r, lay, chain))
                else:
                    a0, a1 = float(e.get('_stra')), float(e.get('_enda'))
                    p0 = ap(mm, (c0[0] + r0*math.cos(a0), c0[1] + r0*math.sin(a0)))
                    p1 = ap(mm, (c0[0] + r0*math.cos(a1), c0[1] + r0*math.sin(a1)))
                    b0 = math.atan2(p0[1]-c[1], p0[0]-c[0]); b1 = math.atan2(p1[1]-c[1], p1[0]-c[0])
                    if det(mm) < 0:
                        b0, b1 = b1, b0
                    F.arcs.append((c, r, b0, b1, lay, chain))
            elif t == 'CdText':
                p = params(e)
                loc = vec3(p.get('Location') or '0 0 0')
                s = clean_text(e.get('_txt') or '')
                if s:
                    F.texts.append((s, ap(m, (loc[0], loc[1])), lay, chain,
                                    float(e.get('_ht') or 0) * math.sqrt(abs(det(m)))))
            elif t == 'KPolyline' and depth == 0:
                vs = [v2(v.get('_pos')) for v in e if v.tag == 'Elm' and v.get('Ty') == 'CurveVertex2d']
                if len(vs) >= 3:
                    F.rooms.append({'cd': e.get('_Cd') or '', 'name': e.get('_rName') or '',
                                    'area': e.get('_Area') or '', 'pts': vs})
            elif t == 'CdBlockReference':
                name = e.get('_blnm')
                if name is None or RE_TITLE.search(name):
                    continue
                b = blocks.get(name)
                if b is None or depth > 8 or name in chain:
                    continue
                mm = mat_mul(m, ref_matrix(e))
                F.refs.append((name, mm, lay, chain))
                walk(list(b), mm, lay, chain + (name,), depth + 1)

    for lv in root.iter('Elm'):
        if lv.get('Ty') == 'Level':
            walk(list(lv), IDENT, None, (), 0)
            break
    else:
        walk(list(root), IDENT, None, (), 0)
    return F


# ---------- 묶기 ----------
def cluster_boxes(items, gap):
    """items: [(minx,miny,maxx,maxy,payload)] -> 겹치거나 gap 안인 것끼리 묶음."""
    n = len(items)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    # 격자 해시로 이웃만 비교
    cell = max(gap * 4, 1.0)
    grid = defaultdict(list)
    for i, it in enumerate(items):
        for gx in range(int(math.floor((it[0]-gap)/cell)), int(math.floor((it[2]+gap)/cell)) + 1):
            for gy in range(int(math.floor((it[1]-gap)/cell)), int(math.floor((it[3]+gap)/cell)) + 1):
                grid[(gx, gy)].append(i)
    for idx in grid.values():
        for a in range(len(idx)):
            i = idx[a]
            for b in range(a+1, len(idx)):
                j = idx[b]
                A, B = items[i], items[j]
                if A[0]-gap <= B[2] and B[0]-gap <= A[2] and A[1]-gap <= B[3] and B[1]-gap <= A[3]:
                    ri, rj = find(i), find(j)
                    if ri != rj:
                        parent[ri] = rj
    groups = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(items[i])
    return list(groups.values())

def box_of(group):
    return (min(g[0] for g in group), min(g[1] for g in group), max(g[2] for g in group), max(g[3] for g in group))

def rect(b):
    return [rnd((b[0], b[1])), rnd((b[2], b[1])), rnd((b[2], b[3])), rnd((b[0], b[3]))]


def tread_flights(F):
    """같은 길이의 평행선이 0.2~0.4m 간격으로 6개 이상 늘어선 것 = 계단 디딤판. 가까운 것끼리 한 계단으로 묶는다."""
    buckets = defaultdict(list)
    for a, b, lay, ch in F.lines:
        L = math.hypot(b[0]-a[0], b[1]-a[1])
        if not (0.8 <= L <= 4.0) or RE_SANI_LAYER.search(lay):
            continue
        deg = round(math.degrees(math.atan2(b[1]-a[1], b[0]-a[0]))) % 180   # 0도와 179.99도를 같게
        ang = math.radians(deg)
        ux, uy = math.cos(ang), math.sin(ang)      # 선 방향
        nx, ny = -uy, ux                            # 법선
        mx, my = (a[0]+b[0])/2, (a[1]+b[1])/2
        buckets[(deg, round(L, 1))].append((mx*nx + my*ny, mx*ux + my*uy, a, b))
    flights = []
    for key, ls in buckets.items():
        if len(ls) < 6:
            continue
        # 선 방향 위치가 같은 것끼리(한 줄로 늘어선 것)
        ls.sort(key=lambda t: t[1])
        groups = [[ls[0]]]
        for t in ls[1:]:
            if t[1] - groups[-1][-1][1] <= 0.15:
                groups[-1].append(t)
            else:
                groups.append([t])
        for g in groups:
            g.sort(key=lambda t: t[0])
            run = [g[0]]
            for t in g[1:] + [None]:
                if t is not None and 0.18 <= t[0] - run[-1][0] <= 0.42:
                    run.append(t)
                    continue
                if t is not None and t[0] - run[-1][0] < 0.02:
                    continue  # 겹친 선
                if len(run) >= 6:
                    gaps = [run[i+1][0]-run[i][0] for i in range(len(run)-1)]
                    if max(gaps) - min(gaps) < 0.08:
                        pts = [p for r in run for p in (r[2], r[3])]
                        flights.append((min(p[0] for p in pts), min(p[1] for p in pts),
                                        max(p[0] for p in pts), max(p[1] for p in pts), len(run)))
                run = [t] if t is not None else []
    out = []
    for g in cluster_boxes(flights, 1.6):
        bx = box_of(g)
        if max(bx[2]-bx[0], bx[3]-bx[1]) > 25:
            continue
        out.append((bx, sum(x[4] for x in g)))
    return out


# ---------- 분석 ----------
def analyze(F):
    rooms = []
    for r in F.rooms:
        cds, nms, ars = r['cd'].split('@'), r['name'].split('@'), r['area'].split('@')
        def num(x):
            try: return round(float(x), 2)
            except ValueError: return None
        item = {'코드': r['cd'], '이름': r['name'],
                '면적': num(ars[0]) if len(ars) == 1 else round(sum(num(a) or 0 for a in ars), 2),
                '꼭짓점': [rnd(p) for p in r['pts']]}
        if len(cds) > 1:
            item['묶음'] = [{'코드': c, '이름': re.sub(r'_sub\d+$', '', n), '면적': num(a)}
                          for c, n, a in zip(cds, nms + [''] * len(cds), ars + [''] * len(cds))]
        rooms.append(item)

    # 문: 여닫이 호
    raw = []
    for c, r, a0, a1, lay, chain in F.arcs:
        sweep = math.degrees((a1 - a0) % (2*math.pi))
        if not (DOOR_R[0] <= r <= DOOR_R[1] and DOOR_SWEEP[0] <= sweep <= DOOR_SWEEP[1]):
            continue
        if RE_DOOR_LAYER_BAD.search(lay) or any(RE_SANI_NAME.search(b) for b in chain):
            continue
        e0 = (c[0] + r*math.cos(a0), c[1] + r*math.sin(a0))
        e1 = (c[0] + r*math.cos(a1), c[1] + r*math.sin(a1))
        raw.append({'c': c, 'r': r, 'e': (e0, e1), 'mid': (a0 + math.radians(sweep)/2), 'lay': lay,
                    'blk': chain[-1] if chain else None})
    # 같은 호가 두 번 그려진 것 제거
    uniq = []
    for d in raw:
        if not any(math.hypot(d['c'][0]-u['c'][0], d['c'][1]-u['c'][1]) < 0.05 and abs(d['r']-u['r']) < 0.05 for u in uniq):
            uniq.append(d)
    # 양개문: 경첩 거리 = 두 반지름 합, 맞은편끼리
    used = set(); doors = []
    for i, d in enumerate(uniq):
        if i in used: continue
        pair = None
        for j in range(i+1, len(uniq)):
            if j in used: continue
            u = uniq[j]
            dist = math.hypot(d['c'][0]-u['c'][0], d['c'][1]-u['c'][1])
            if abs(dist - (d['r'] + u['r'])) < 0.12 and abs(d['r'] - u['r']) < 0.35:
                # 닫힌 두 문짝 끝이 두 경첩의 가운데에서 만나야 양개문
                mid = ((d['c'][0]+u['c'][0])/2, (d['c'][1]+u['c'][1])/2)
                meet = lambda x: min(math.hypot(e[0]-mid[0], e[1]-mid[1]) for e in x['e'])
                if meet(d) < 0.15 + abs(d['r']-u['r']) and meet(u) < 0.15 + abs(d['r']-u['r']):
                    pair = j; break
        if pair is not None:
            u = uniq[pair]; used.add(pair)
            pos = ((d['c'][0]+u['c'][0])/2, (d['c'][1]+u['c'][1])/2)
            ends = [d['c'], u['c']] + list(d['e']) + list(u['e'])
            doors.append({'pos': pos, 'rot': d['mid'], 'w': d['r'] + u['r'], 'two': True,
                          'blk': d['blk'], 'lay': d['lay'], 'probe': [(d['c'], e) for e in d['e']] + [(u['c'], e) for e in u['e']]})
        else:
            doors.append({'pos': d['c'], 'rot': d['mid'], 'w': d['r'], 'two': False,
                          'blk': d['blk'], 'lay': d['lay'], 'probe': [(d['c'], e) for e in d['e']]})
    door_out = []
    for d in doors:
        near = []
        for rm in rooms:
            poly = rm['꼭짓점']
            if any(min(poly_dist(a, poly), poly_dist(b, poly), poly_dist(((a[0]+b[0])/2, (a[1]+b[1])/2), poly)) < 0.35
                   for a, b in d['probe']):
                near.append(rm['코드'])
        door_out.append({'위치': rnd(d['pos']), '회전': round(math.degrees(d['rot']) % 360, 1),
                         '폭': round(d['w'], 2), '양개': d['two'], '블록': d['blk'], '레이어': d['lay'],
                         '닿는호실': near, '근거': '여닫이 호'})

    # 계단: 계단 레이어 선 묶음 + 계단 이름의 호실 + UP/DN 글자
    stairs = []
    items = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]), lay)
             for a, b, lay, ch in F.lines if RE_STAIR_LAYER.search(lay)]
    for g in cluster_boxes(items, 0.6):
        bx = box_of(g)
        w, h = bx[2]-bx[0], bx[3]-bx[1]
        if len(g) < 4 or max(w, h) < 1.5 or max(w, h) > 40:
            continue
        stairs.append({'위치': rnd(((bx[0]+bx[2])/2, (bx[1]+bx[3])/2)), '꼭짓점': rect(bx),
                       '근거': '계단 레이어: ' + ', '.join(sorted({x[4] for x in g}))})
    for bx, n in tread_flights(F):
        if any(s['꼭짓점'] and poly_dist(((bx[0]+bx[2])/2, (bx[1]+bx[3])/2), s['꼭짓점']) < 0.5 for s in stairs):
            continue
        stairs.append({'위치': rnd(((bx[0]+bx[2])/2, (bx[1]+bx[3])/2)), '꼭짓점': rect(bx),
                       '디딤판수': n, '근거': '디딤판 모양(같은 간격의 평행선)'})
    for rm in rooms:
        if re.search(r'계단', rm['이름']):
            xs = [p[0] for p in rm['꼭짓점']]; ys = [p[1] for p in rm['꼭짓점']]
            stairs.append({'위치': rnd((sum(xs)/len(xs), sum(ys)/len(ys))), '꼭짓점': rm['꼭짓점'], '근거': '호실 이름'})
    updn = [t for t in F.texts if RE_UPDN_TEXT.match(t[0])]
    for t in updn:
        p = t[1]
        hit = sorted([s for s in stairs if s['꼭짓점'] and poly_dist(p, s['꼭짓점']) < 2.5], key=lambda s: poly_dist(p, s['꼭짓점']))
        if hit:
            hit[0].setdefault('글자', []).append(t[0].upper())
        else:
            # 레이어로 못 찾은 계단: 글자 위치만
            close = [s for s in stairs if s['꼭짓점'] is None and math.hypot(s['위치'][0]-p[0], s['위치'][1]-p[1]) < 4]
            if close:
                close[0]['글자'].append(t[0].upper())
            else:
                stairs.append({'위치': rnd(p), '꼭짓점': None, '근거': 'UP/DN 글자', '글자': [t[0].upper()]})

    # 승강기
    elevs = []
    items = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]), lay)
             for a, b, lay, ch in F.lines if RE_ELEV_LAYER.search(lay)]
    for g in cluster_boxes(items, 0.3):
        bx = box_of(g)
        w, h = bx[2]-bx[0], bx[3]-bx[1]
        if len(g) < 3 or not (0.9 <= max(w, h) <= 6):
            continue
        elevs.append({'위치': rnd(((bx[0]+bx[2])/2, (bx[1]+bx[3])/2)), '꼭짓점': rect(bx),
                      '근거': '승강기 레이어: ' + ', '.join(sorted({x[4] for x in g}))})
    for t in F.texts:
        if RE_ELEV_TEXT.match(t[0]) and not any(math.hypot(e['위치'][0]-t[1][0], e['위치'][1]-t[1][1]) < 3 for e in elevs):
            elevs.append({'위치': rnd(t[1]), '꼭짓점': None, '근거': '글자: ' + t[0]})

    # 위생기구: 가장 바깥 블록 참조 하나만
    sani = []
    for name, m, lay, chain in F.refs:
        if any(RE_SANI_NAME.search(b) for b in chain):
            continue  # 이미 바깥 블록이 위생기구로 잡힘
        hit = RE_SANI_NAME.search(name) or (RE_SANI_LAYER.search(lay) and not RE_TITLE.search(name))
        if not hit:
            continue
        kind = next((k for rx, k in SANI_KIND if rx.search(name) or rx.search(lay)), '기타')
        sani.append({'위치': rnd(ap(m, (0, 0))), '블록': name, '레이어': lay, '종류': kind, '근거': '블록'})
    # 블록이 아닌 위생기구 선(펼쳐진 것)
    items = [(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]), lay)
             for a, b, lay, ch in F.lines if not ch and RE_SANI_LAYER.search(lay)]
    items += [(c[0]-r, c[1]-r, c[0]+r, c[1]+r, lay) for c, r, a0, a1, lay, ch in F.arcs if not ch and RE_SANI_LAYER.search(lay)]
    for g in cluster_boxes(items, 0.05):
        bx = box_of(g)
        if max(bx[2]-bx[0], bx[3]-bx[1]) > 3 or len(g) < 2:
            continue
        cx, cy = (bx[0]+bx[2])/2, (bx[1]+bx[3])/2
        if any(math.hypot(s['위치'][0]-cx, s['위치'][1]-cy) < 0.6 for s in sani):
            continue
        lay = sorted({x[4] for x in g})[0]
        kind = next((k for rx, k in SANI_KIND if rx.search(lay)), '기타')
        sani.append({'위치': rnd((cx, cy)), '블록': None, '레이어': lay, '종류': kind, '근거': '위생 레이어 선 묶음'})

    texts = [{'내용': s, '위치': rnd(p), '레이어': lay} for s, p, lay, ch, h in F.texts]
    return rooms, door_out, stairs, elevs, sani, texts


def extent(F, rooms):
    xs = [p[0] for a, b, *_ in F.lines for p in (a, b)]
    ys = [p[1] for a, b, *_ in F.lines for p in (a, b)]
    for r in rooms:
        xs += [p[0] for p in r['꼭짓점']]; ys += [p[1] for p in r['꼭짓점']]
    if not xs:
        return None
    xs.sort(); ys.sort()
    q = lambda a, f: a[min(len(a)-1, int(len(a)*f))]
    return (q(xs, 0.005), q(ys, 0.005), q(xs, 0.995), q(ys, 0.995))


# ---------- SVG ----------
def svg(F, rooms, doors, stairs, elevs, sani, bx, title):
    pad = 2
    x0, y0, x1, y1 = bx[0]-pad, bx[1]-pad, bx[2]+pad, bx[3]+pad
    W, H = x1-x0, y1-y0
    inb = lambda p: x0 <= p[0] <= x1 and y0 <= p[1] <= y1
    P = lambda p: f'{p[0]:.3f},{-p[1]:.3f}'
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.2f} {-y1:.2f} {W:.2f} {H:.2f}" '
         f'width="{min(2400, max(800, W*30)):.0f}" height="{min(2400, max(800, W*30))*H/W:.0f}" style="background:#fff">',
         '<style>.g{stroke:#999;fill:none;stroke-width:1px;vector-effect:non-scaling-stroke}'
         '.room{fill:rgba(60,130,255,.18);stroke:#2a6fdb;stroke-width:1.5px;vector-effect:non-scaling-stroke}'
         '.door{stroke:#e0301e;fill:none;stroke-width:2px;vector-effect:non-scaling-stroke}'
         '.stair{fill:rgba(30,170,80,.25);stroke:#1a9a48;stroke-width:1.5px;vector-effect:non-scaling-stroke}'
         '.elev{fill:rgba(150,60,200,.3);stroke:#8a2be2;stroke-width:1.5px;vector-effect:non-scaling-stroke}'
         '.sani{fill:#f39c12;stroke:none}'
         'text{font-family:sans-serif}</style>',
         f'<title>{html.escape(title)}</title>']
    d = []
    for a, b, lay, ch in F.lines:
        if inb(a) or inb(b):
            d.append(f'M{P(a)}L{P(b)}')
    for c, r, a0, a1, lay, ch in F.arcs:
        if not inb(c): continue
        p0 = (c[0]+r*math.cos(a0), c[1]+r*math.sin(a0)); p1 = (c[0]+r*math.cos(a1), c[1]+r*math.sin(a1))
        sw = (a1-a0) % (2*math.pi)
        d.append(f'M{P(p0)}A{r:.3f},{r:.3f} 0 {1 if sw > math.pi else 0} 0 {P(p1)}')
    o.append(f'<path class="g" d="{"".join(d)}"/>')
    for c, r, lay, ch in F.circles:
        if inb(c):
            o.append(f'<circle class="g" cx="{c[0]:.3f}" cy="{-c[1]:.3f}" r="{r:.3f}"/>')
    for s in stairs:
        if s['꼭짓점']:
            o.append(f'<polygon class="stair" points="{" ".join(P(p) for p in s["꼭짓점"])}"/>')
        else:
            o.append(f'<circle class="stair" cx="{s["위치"][0]}" cy="{-s["위치"][1]}" r="0.8"/>')
    for e in elevs:
        if e['꼭짓점']:
            o.append(f'<polygon class="elev" points="{" ".join(P(p) for p in e["꼭짓점"])}"/>')
        else:
            o.append(f'<circle class="elev" cx="{e["위치"][0]}" cy="{-e["위치"][1]}" r="0.8"/>')
    for r in rooms:
        o.append(f'<polygon class="room" points="{" ".join(P(p) for p in r["꼭짓점"])}"/>')
    for dr in doors:
        x, y = dr['위치']; a = math.radians(dr['회전']); w = dr['폭']
        o.append(f'<circle class="door" cx="{x}" cy="{-y}" r="0.18"/>'
                 f'<line class="door" x1="{x}" y1="{-y}" x2="{x + w*math.cos(a):.3f}" y2="{-(y + w*math.sin(a)):.3f}"/>')
    for s in sani:
        o.append(f'<circle class="sani" cx="{s["위치"][0]}" cy="{-s["위치"][1]}" r="0.25"/>')
    fs = max(0.35, min(1.2, W/90))
    for s, p, lay, ch, h in F.texts:
        if inb(p):
            o.append(f'<text x="{p[0]:.2f}" y="{-p[1]:.2f}" font-size="{fs*0.55:.2f}" fill="#777">{html.escape(s)}</text>')
    for r in rooms:
        xs = [p[0] for p in r['꼭짓점']]; ys = [p[1] for p in r['꼭짓점']]
        cx, cy = sum(xs)/len(xs), sum(ys)/len(ys)
        code = r['코드'].split('.')[-1] if '.' in r['코드'] else r['코드']
        o.append(f'<text x="{cx:.2f}" y="{-cy:.2f}" font-size="{fs:.2f}" fill="#123f8c" font-weight="bold" '
                 f'text-anchor="middle">{html.escape(code)}</text>')
    lx, ly = x0 + 0.5, -y1 + fs*1.6
    o.append(f'<text x="{lx:.2f}" y="{ly:.2f}" font-size="{fs*1.4:.2f}" fill="#000">{html.escape(title)}</text>')
    legend = [('#2a6fdb', '호실(코드)'), ('#e0301e', '문(경첩+방향)'), ('#1a9a48', '계단'), ('#8a2be2', '승강기'), ('#f39c12', '위생기구')]
    for i, (c, t) in enumerate(legend):
        o.append(f'<text x="{lx:.2f}" y="{ly + fs*1.5*(i+1):.2f}" font-size="{fs:.2f}" fill="{c}">■ {t}</text>')
    o.append('</svg>')
    return '\n'.join(o)


# ---------- 실행 ----------
def floor_label(fl_cd):
    return fl_cd.lstrip('0') if fl_cd.isdigit() else fl_cd

def main(only):
    idx = json.load(open(os.path.join(REF, 'gsd', 'index.json'), encoding='utf-8'))
    by_bld = defaultdict(list)
    for f in idx['floors']:
        by_bld[f['BLD_CD']].append(f)
    out_index = {'설명': {
        '좌표': '도면 좌표 그대로, 단위 미터, y는 위쪽이 +',
        '원점보정': '꼭짓점에 더하면 그 층 도면의 왼쪽 아래가 (0,0) 근처가 된다. 층마다 도면이 옆으로 늘어서 그려져 있어서 층끼리 겹쳐 보려면 이 값을 쓴다. 도면 범위로 잡은 값이라 층 사이가 정확히 맞는다는 보장은 없다 [추정]',
        '문': '여닫이 호(90도 안팎, 반지름 0.55~1.9m)로 찾았다. 미닫이, 자동문, 호를 안 그린 문은 빠진다. 위치는 경첩(양개문은 두 경첩의 가운데), 회전은 열린 문짝 방향(도), 닿는호실은 문 근처 0.35m 안의 호실 폴리곤',
        '계단': '계단 이름이 든 레이어의 선 묶음, 이름이 계단인 호실, UP/DN 글자',
        '승강기': 'EVTR/ELEV/엘리/승강 레이어의 선 묶음, E/V·ELEV 등의 글자. ELE 레이어는 입면선일 수 있어 쓰지 않았다',
        '위생기구': '이름이나 레이어가 변기, 소변기, 세면기, 샤워, 욕조, 싱크, 수전 등인 블록. 종류는 이름으로 추정',
        '출처': 'spacesystem.postech.ac.kr 도면(.gsd), 받은 날 ' + idx.get('fetched', '')[:10]},
        '건물': []}
    stats = []
    for b in idx['buildings']:
        code = b['BLD_CD']
        floors = by_bld.get(code, [])
        entry = {'건물코드': code, '건물명': b['BLD_NM'], '장소id': None, '층': []}
        dup = defaultdict(int)
        for f in floors:
            dup[f['FL_CD']] += 1
        for f in floors:
            label = floor_label(f['FL_CD'])
            fname = label if dup[f['FL_CD']] == 1 else f"{label}_{f['PLAN_CD']}"
            fe = {'층': label, '층명': f['FL_NM'], '파일': None, '도면버전': f['PLAN_VER'], '호실수': 0}
            path = os.path.join(REF, (f['FILE_PATH'] or '') + (f['FILE_NM'] or '') + '.gsd') if f['FILE_NM'] else None
            if not path or not os.path.exists(path) or os.path.getsize(path) == 0:
                fe['없음'] = '도면 파일 없음'
                entry['층'].append(fe)
                continue
            if only and code not in only:
                fe['파일'] = f'{code}/{fname}.json'
                entry['층'].append(fe)
                continue
            root = ET.parse(path).getroot()
            F = flatten(root)
            rooms, doors, stairs, elevs, sani, texts = analyze(F)
            bx = extent(F, rooms)
            if bx is None:
                fe['없음'] = '도형 없음'
                entry['층'].append(fe)
                continue
            data = {'건물코드': code, '건물명': b['BLD_NM'], '층': label, '층명': f['FL_NM'],
                    '도면버전': f['PLAN_VER'], '원점보정': [round(-bx[0], 2), round(-bx[1], 2)],
                    '범위': [round(bx[0], 2), round(bx[1], 2), round(bx[2], 2), round(bx[3], 2)],
                    '호실': rooms, '문': doors, '계단': stairs, '승강기': elevs, '위생기구': sani, '글자': texts}
            od = os.path.join(OUT, code)
            os.makedirs(od, exist_ok=True)
            with open(os.path.join(od, fname + '.json'), 'w', encoding='utf-8') as fp:
                json.dump(data, fp, ensure_ascii=False, separators=(',', ':'))
            with open(os.path.join(od, fname + '.svg'), 'w', encoding='utf-8') as fp:
                fp.write(svg(F, rooms, doors, stairs, elevs, sani, bx, f"{code} {b['BLD_NM']} {f['FL_NM']}"))
            fe['파일'] = f'{code}/{fname}.json'
            fe['호실수'] = len(rooms)
            fe['개수'] = {'문': len(doors), '계단': len(stairs), '승강기': len(elevs), '위생기구': len(sani), '글자': len(texts)}
            entry['층'].append(fe)
            stats.append((code, fname, len(rooms), len(doors), len(stairs), len(elevs), len(sani), len(texts), F.nonzero_loc))
            print(code, b['BLD_NM'], fname, '호실', len(rooms), '문', len(doors), '계단', len(stairs),
                  '승강기', len(elevs), '위생', len(sani), '글자', len(texts), flush=True)
        out_index['건물'].append(entry)
    os.makedirs(OUT, exist_ok=True)
    if not only:
        with open(os.path.join(OUT, 'index.json'), 'w', encoding='utf-8') as fp:
            json.dump(out_index, fp, ensure_ascii=False, indent=1)
    if any(s[8] for s in stats):
        print('주의: Location이 0이 아닌 선이 있음', [s[:2] for s in stats if s[8]])


if __name__ == '__main__':
    main(set(sys.argv[1:]))
