"""학교 도면을 OSM 건물 윤곽에 겹쳐서, OSM 길이 건물에 닿는 점(출입 지점)이 도면의 어디인지 찾는다.

입력:  ref/gsd/ (원본 도면), ref/floorplans/ (변환된 도면), ref/osm/buildings_geom.json, ref/osm/ways.json
출력:  data/entrances.json, ref/floorplans/<건물코드>/entrances.svg (확인용)

사용:  python tools/find_entrances.py [건물코드 ...]   (없으면 전부)

방법
1. 도면 건물 ↔ OSM 건물은 이름 표(ALIAS)로 잇는다.
2. 층마다 도면의 선을 굵게 칠해 합친 덩어리 중 가장 큰 것을 그 층의 바닥 윤곽으로 본다(치수선·축선·글자 레이어는 뺀다).
3. 바닥 윤곽을 OSM 윤곽에 맞춘다: 무게중심을 맞추고 회전을 0~360도에서 찾고(겹침 비율 IoU 최대), 평행이동을 조금 다듬는다.
4. OSM 길의 꼭짓점 중 윤곽 2m 안에 있는 것, 길이 윤곽을 가로지르는 점을 출입 지점으로 본다(build_graph.py와 같은 기준).
5. 출입 지점을 도면 좌표로 옮겨, 층마다 바로 안쪽에 무엇이 있는지(계단, 호실, '현관' 같은 글자, 바깥문) 적는다.
6. 층 고르기: '현관/방풍실/로비/출입' 글자나 방에 붙지 않은 문이 가까이 있는 층. 없으면 가장 낮은 지상층을 '추정'으로 둔다.
"""
import sys, os, re, json, math
import xml.etree.ElementTree as ET
from shapely.geometry import LineString, Polygon, Point, MultiPolygon
from shapely.ops import unary_union
from shapely import affinity, make_valid, set_precision

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from convert_floorplans import flatten  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'ref')
LAT0, LON0 = 36.0140, 129.3220                       # build_graph.py와 같은 투영
KX, KY = math.cos(math.radians(LAT0)) * 111320, 110540
DOOR_R = 2.0

# 도면 건물코드 → OSM 건물 이름. 확실한 것만 넣는다. 없는 건물은 '짝 없음'으로 보고한다.
ALIAS = {
    'P001': '대학본부 (Administration Building)', 'P002': '무은재기념관', 'P003': '수리과학관',
    'P011': '제1공학관', 'P012': '제2공학관', 'P013': '제3공학관', 'P014': '제4공학관', 'P015': '제5공학관',
    'P018': '인공지능연구원', 'P019': 'LG연구동', 'P020': '환경공학동', 'P021': '대강당', 'P022': '학생회관',
    'P025': '포스코국제관', 'P030': '박태준학술정보관', 'P031': '생명공학연구센터', 'P032': '지곡연구동',
    'P033': '한국로봇융합연구원', 'P050': '풍동동', 'P051': '기계실험동', 'P052': '기계공작동',
    'P053': '제2실험동', 'P054': '제1실험동', 'P057': '생명과학관', 'P058': '화학관', 'P060': '나노융합기술원',
    'P070': '지곡회관 (Jigok Community Center)', 'P071': '대학체육관', 'P072': 'POSPLEX', 'P087': 'C5',
    'P114': '남자 기숙사 14', 'P116': '기숙사 16 DICE', 'P120': '기숙사 20동 (LG 상남관)', 'P124': '기숙사 21동',
    'P121': '여자 기숙사 1', 'P122': '여자 기숙사 2', 'P123': '여자 기숙사 3',
    'P131': '대학원생 아파트 1동', 'P132': '대학원생 아파트 2동', 'P133': '대학원생 아파트 3동', 'P134': '대학원생 아파트 4동',
    'P151': 'posville 1', 'P152': 'posville 2', 'P153': 'posville 3', 'P154': 'posville 4', 'P155': 'posville 5', 'P156': 'posville 6',
    'P251': '포항산업과학연구원 연구1동', 'P252': '포항산업과학연구원 연구2동',
    'P253': '포항산업과학연구원 연구3동', 'P254': '포항산업과학연구원 연구4동',
}
# OSM 이름이 없거나 숫자뿐이라 id로 잇는 건물 ('osm:<id>'). 근거는 group_buildings.py 결과와 사용자 확인.
ALIAS.update({
    # 교수아파트: 교수아파트 장소(D-05) 300m 안의 OSM 이름 '4'~'9'가 동 번호와 같다
    'P184': 'osm:1012922896', 'P185': 'osm:1012922900', 'P186': 'osm:1012922901',
    'P187': 'osm:1012922903', 'P188': 'osm:1012922907', 'P189': 'osm:1012922910',
    # 동력실: 모양만으로 맞춤 (제4 IoU 0.93, 제1·2는 0.82~0.83으로 검토 필요)
    'P201': 'osm:897850554', 'P202': 'osm:1258299050', 'P204': 'osm:137110181',
})
for n in list(range(1, 14)) + [15, 17, 18, 19]:
    ALIAS[f'P{100 + n}'] = f'남자 기숙사 {n}'

# 사용자 답 (2026-12-18). 도면·OSM보다 우선한다.
# 생활관: "대부분의 동은 문을 열면 정면에 계단이 보여. 2층으로 들어가는 동은 없을 거야." (5동 외에는 가보지 않은 기억)
DORM = {f'P{n}' for n in range(101, 125)}
# 문 수: "지곡회관은 문이 한 네 개쯤", "학생회관도 기억상 5개는 돼" (기억, 대략)
DOOR_COUNT = {'P070': 4, 'P022': 5}

RE_SKIP_LAYER = re.compile(r'dim|치수|축|grid|cen|text|title|bub|글자|문자|hatch|해치|패턴|가구|furn|위생|sym|^mk|tag|번호|name|area|면적|조경|land|tree|식재|주차|park|elev|입면|단면|sect|^0$|defpoint', re.I)
RE_ENTRY_TEXT = re.compile(r'현관|방풍|로비|lobby|출입구|^입구$|^ENT', re.I)


def proj(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def unproj(x, y):
    return (LAT0 + y / KY, LON0 + x / KX)


def load(rel):
    return json.load(open(os.path.join(ROOT, rel), encoding='utf-8'))


def osm_polys():
    out = {}
    for w in load('ref/osm/buildings_geom.json')['elements']:
        nm = w.get('tags', {}).get('name')
        if w.get('geometry') and len(w['geometry']) >= 4:
            out[f"osm:{w['id']}"] = Polygon([proj(q['lat'], q['lon']) for q in w['geometry']]).buffer(0)
        if nm and w.get('geometry') and len(w['geometry']) >= 4:
            pg = Polygon([proj(q['lat'], q['lon']) for q in w['geometry']]).buffer(0)
            if nm in out:
                out[nm] = out[nm].union(pg)
            else:
                out[nm] = pg
    return out


def osm_ways():
    segs = []
    for w in load('ref/osm/ways.json')['elements']:
        if 'highway' not in w.get('tags', {}) or not w.get('geometry'):
            continue
        pts = [proj(q['lat'], q['lon']) for q in w['geometry']]
        segs.append((pts, w['tags']))
    return segs


def biggest(g):
    if isinstance(g, MultiPolygon):
        g = max(g.geoms, key=lambda p: p.area)
    return Polygon(g.exterior) if g and not g.is_empty else None


def footprint(gsd_path, rooms):
    """층 도면의 바닥 윤곽. 선을 굵게 칠해 합친 가장 큰 덩어리(구멍은 메운다)."""
    F = flatten(ET.parse(gsd_path).getroot())
    room_u = unary_union([Polygon(r['꼭짓점']).buffer(0) for r in rooms if len(r['꼭짓점']) >= 3]) if rooms else None
    ls = []
    for a, b, lay, ch in F.lines:
        if RE_SKIP_LAYER.search(lay or ''):
            continue
        L = math.dist(a, b)
        if L < 0.05 or L > 120:
            continue
        ls.append(LineString([a, b]))
    if not ls:
        return None, F
    blob = unary_union([set_precision(l, 0.001).buffer(0.35, cap_style=2) for l in ls if l.length > 0])
    blob = blob.buffer(0.6).buffer(-0.6)        # 문틈 같은 작은 틈은 메운다
    cand = [Polygon(p.exterior) for p in (blob.geoms if isinstance(blob, MultiPolygon) else [blob])]
    cand = [c for c in cand if c.area > 30]
    if not cand:
        return None, F
    if room_u is not None and not room_u.is_empty:
        # 호실을 가장 많이 품은 덩어리 (같은 파일에 입면도 등이 있어도 평면도를 고른다)
        best = max(cand, key=lambda c: (c.intersection(room_u).area, c.area))
    else:
        best = max(cand, key=lambda c: c.area)
    shrunk = biggest(best.buffer(-0.35, join_style=2)) if best.area > 100 else best
    return (shrunk if shrunk is not None and shrunk.area > 0.5 * best.area else best), F


def iou(a, b):
    u = a.union(b).area
    return a.intersection(b).area / u if u else 0


def wall_dir(poly):
    """외곽 변들의 주된 방향(도, 0~90)과 그 뚜렷함(0~1). 변 길이로 가중한 4θ 원형 평균."""
    cs = sn = tot = 0.0
    for a, b in zip(poly.exterior.coords, list(poly.exterior.coords)[1:]):
        L = math.dist(a, b)
        if L < 0.5:
            continue
        t = math.atan2(b[1] - a[1], b[0] - a[0]) * 4
        cs, sn, tot = cs + L * math.cos(t), sn + L * math.sin(t), tot + L
    if not tot:
        return 0.0, 0.0
    return (math.degrees(math.atan2(sn, cs)) / 4) % 90, math.hypot(cs, sn) / tot


def align(fp, osm):
    """fp(도면 좌표)를 osm(미터)에 맞추는 회전·이동. 도면점 p → rotate(p - c_fp, θ) + c_osm + (dx,dy).
    회전은 두 외곽의 벽 방향이 평행·수직이 되는 네 각도(±1.5도 다듬기)만 본다. 건물 벽은 서로 나란해야 하므로.
    그중 겹침(IoU)이 가장 큰 것을 고르고, 이동은 ±20m 격자에서 찾은 뒤 다듬는다(OSM이 건물 일부만 그린 경우 대비)."""
    cf, co = fp.centroid, osm.centroid
    base = affinity.translate(fp, -cf.x, -cf.y)
    osm0 = affinity.translate(osm, -co.x, -co.y)
    df, sf = wall_dir(fp)
    do, so = wall_dir(osm)
    th0 = (do - df) % 90

    def shift_search(rot):
        best = (0.0, 0.0, iou(rot, osm0))
        for dx in range(-20, 21, 2):
            for dy in range(-20, 21, 2):
                sc = iou(affinity.translate(rot, dx, dy), osm0)
                if sc > best[2]:
                    best = (dx, dy, sc)
        for step in (1.0, 0.25):
            improved = True
            while improved:
                improved = False
                for ddx, ddy in ((step, 0), (-step, 0), (0, step), (0, -step)):
                    sc = iou(affinity.translate(rot, best[0] + ddx, best[1] + ddy), osm0)
                    if sc > best[2] + 1e-4:
                        best = (best[0] + ddx, best[1] + ddy, sc)
                        improved = True
        return best

    best = None
    for k in range(4):
        th = th0 + 90 * k
        dx, dy, sc = shift_search(affinity.rotate(base, th, origin=(0, 0)))
        if best is None or sc > best[3]:
            best = (th, dx, dy, sc)
    th = best[0]
    for d in (-1.5, -1.0, -0.5, 0.5, 1.0, 1.5):
        rot = affinity.rotate(base, th + d, origin=(0, 0))
        sc = iou(affinity.translate(rot, best[1], best[2]), osm0)
        if sc > best[3] + 1e-3:
            best = (th + d, best[1], best[2], sc)
    return {'각도': round(best[0] % 360, 2), 'dx': round(best[1], 2), 'dy': round(best[2], 2), 'IoU': round(best[3], 3),
            '벽방향차': round(abs(((best[0] - th0) + 45) % 90 - 45), 2), '벽뚜렷함': [round(sf, 2), round(so, 2)],
            'c_fp': (cf.x, cf.y), 'c_osm': (co.x, co.y)}


def to_plan(p, A):
    """OSM 미터 → 도면 좌표 (align의 역)."""
    x, y = p[0] - A['c_osm'][0] - A['dx'], p[1] - A['c_osm'][1] - A['dy']
    t = math.radians(-A['각도'])
    return (x * math.cos(t) - y * math.sin(t) + A['c_fp'][0], x * math.sin(t) + y * math.cos(t) + A['c_fp'][1])


def to_osm(p, A):
    x, y = p[0] - A['c_fp'][0], p[1] - A['c_fp'][1]
    t = math.radians(A['각도'])
    return (x * math.cos(t) - y * math.sin(t) + A['c_osm'][0] + A['dx'], x * math.sin(t) + y * math.cos(t) + A['c_osm'][1] + A['dy'])


def contacts(osm, segs):
    """OSM 길이 건물 윤곽에 닿는 점들. build_graph.py의 DOOR_R 기준 + 윤곽을 가로지르는 점."""
    ring = osm.exterior
    pts = []
    for pts_w, tags in segs:
        for q in pts_w:
            if ring.distance(Point(q)) <= DOOR_R or osm.contains(Point(q)):
                if ring.distance(Point(q)) <= DOOR_R:
                    pts.append((q, tags.get('highway')))
        ls = LineString(pts_w)
        x = ls.intersection(ring)
        for g in getattr(x, 'geoms', [x]):
            if g.geom_type == 'Point':
                pts.append(((g.x, g.y), tags.get('highway')))
    out = []
    for q, hw in pts:
        if all(math.dist(q, r[0]) > 3 for r in out):
            out.append((q, hw))
    if out:
        return out, '닿음'
    # 닿는 길이 없으면: 20m 안의 길마다 윤곽에서 가장 가까운 점 (건물 둘레 6m 안에서 겹치면 하나로)
    near = []
    for pts_w, tags in segs:
        ls = LineString(pts_w)
        d = ls.distance(ring)
        if d > 20:
            continue
        from shapely.ops import nearest_points
        a, _ = nearest_points(ring, ls)
        near.append((d, (a.x, a.y), tags.get('highway')))
    for d, q, hw in sorted(near):
        if all(math.dist(q, r[0]) > 6 for r in out):
            out.append((q, hw))
    return out, '가까운 길'


def look(fl, p, centroid):
    """도면 한 층에서 출입 지점 p 바로 안쪽에 무엇이 있나."""
    vx, vy = centroid[0] - p[0], centroid[1] - p[1]
    n = math.hypot(vx, vy) or 1
    q = (p[0] + vx / n * 1.5, p[1] + vy / n * 1.5)          # 1.5m 안쪽
    res = {}
    best = None
    for r in fl.get('호실', []):
        if len(r['꼭짓점']) < 3:
            continue
        d = Polygon(r['꼭짓점']).buffer(0).distance(Point(q))
        if best is None or d < best[0]:
            best = (d, r)
    if best and best[0] < 3:
        res['호실'] = {'코드': best[1]['코드'], '이름': best[1]['이름'], '거리': round(best[0], 1)}
    st = [math.dist(q, s['위치']) for s in fl.get('계단', [])]
    if st and min(st) < 6:
        res['계단거리'] = round(min(st), 1)
    tx = [(math.dist(q, t['위치']), t['내용']) for t in fl.get('글자', []) if RE_ENTRY_TEXT.search(t['내용'].strip())]
    tx = [t for t in tx if t[0] < 8]
    if tx:
        res['글자'] = min(tx)[1]
    dr = [math.dist(q, d['위치']) for d in fl.get('문', []) if not d.get('닿는호실')]
    if dr and min(dr) < 4:
        res['바깥문거리'] = round(min(dr), 1)
    return res


WALKABLE = {'footway', 'service', 'steps', 'pedestrian', 'path', 'cycleway', 'residential', 'living_street', 'unclassified', 'track'}


def plan_candidates(fl, fp):
    """도면에서 공용 공간(호실이 아닌 곳: 복도, 계단실, 로비)이 바깥벽에 닿는 구간. 출입구 후보."""
    rooms = unary_union([set_precision(make_valid(Polygon(r['꼭짓점'])), 0.01).buffer(0.15) for r in fl.get('호실', []) if len(r['꼭짓점']) >= 3])
    inner = set_precision(fp, 0.01).buffer(-0.25, join_style=2)
    common = inner.difference(rooms) if not rooms.is_empty else inner
    band = fp.exterior.buffer(0.9)
    touch = common.intersection(band)
    ring = fp.exterior
    out = []
    for g in getattr(touch, 'geoms', [touch]):
        if g.is_empty or g.area < 0.6:
            continue
        # 바깥벽을 따라 잰 길이
        proj = [ring.project(Point(p)) for p in g.exterior.coords] if g.geom_type == 'Polygon' else []
        if not proj:
            continue
        span = max(proj) - min(proj)
        if span < 0.9 or span > ring.length / 2:
            continue
        lo, hi = min(proj), max(proj)
        spots = [(lo + hi) / 2]
        if span > 6:   # 긴 공용 구간이면 계단과 마주 보는 벽 지점도 후보로 (넓은 복도가 한 덩어리로 잡힐 때)
            for s_ in fl.get('계단', []):
                t = ring.project(Point(s_['위치']))
                if lo <= t <= hi and ring.distance(Point(s_['위치'])) < 8:
                    spots.append(t)
        for t in spots:
            out.append(_cand(fl, ring, t, span))
    return out


def _cand(fl, ring, t, span):
    if True:
        mid = ring.interpolate(t)
        p = (mid.x, mid.y)
        st = min((math.dist(p, s['위치']) for s in fl.get('계단', [])), default=99)
        sani = min((math.dist(p, s['위치']) for s in fl.get('위생기구', [])), default=99)
        door = min((math.dist(p, d['위치']) for d in fl.get('문', []) if not d.get('닿는호실')), default=99)
        txt = [t['내용'] for t in fl.get('글자', []) if RE_ENTRY_TEXT.search(t['내용'].strip()) and math.dist(p, t['위치']) < 6]
        return {'p': p, '폭': round(span, 1), '계단': round(st, 1), '위생': round(sani, 1), '바깥문': round(door, 1),
                '글자': txt[0] if txt else None}


def rank_candidates(cands, A, segs):
    """후보마다 가장 가까운 걸을 수 있는 길까지 거리와 점수. 낮을수록 좋다."""
    lines = [LineString(p) for p, t in segs if t.get('highway') in WALKABLE and len(p) >= 2]
    for c in cands:
        q = Point(to_osm(c['p'], A))
        c['길거리'] = round(min(l.distance(q) for l in lines), 1) if lines else 99
        s = c['길거리']
        if c['글자']:
            s -= 15
        if c['바깥문'] < 2:
            s -= 6
        if c['계단'] < 5:
            s -= 4          # 기숙사·교사동 모두 출입은 대개 계단실이나 홀에 붙는다
        if c['위생'] < 2.5:
            s += 10         # 화장실 창문
        c['점수'] = round(s, 1)
    return sorted(cands, key=lambda c: c['점수'])


def floor_order(lbl):
    if lbl.upper().startswith('B'):
        return -int(re.sub(r'\D', '', lbl) or 1)
    try:
        return float(re.sub(r'[^\d.]', '', lbl.split('_')[0]) or 0)
    except ValueError:
        return 0


def svg_check(code, name, fp, A, osm, fl, pts, path):
    osm_plan = Polygon([to_plan(p, A) for p in osm.exterior.coords])
    allg = unary_union([fp, osm_plan])
    x0, y0, x1, y1 = allg.bounds
    pad = 6
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    W, H = x1 - x0, y1 - y0
    P = lambda p: f'{p[0]:.2f},{-p[1]:.2f}'
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.1f} {-y1:.1f} {W:.1f} {H:.1f}" width="100%" style="background:#fff">',
         '<style>*{vector-effect:non-scaling-stroke}text{font-family:sans-serif}</style>',
         f'<polygon points="{" ".join(P(p) for p in fp.exterior.coords)}" fill="rgba(0,0,0,.06)" stroke="#555" stroke-width="1.5"/>',
         f'<polygon points="{" ".join(P(p) for p in osm_plan.exterior.coords)}" fill="none" stroke="#e67e22" stroke-width="2" stroke-dasharray="6 3"/>']
    for r in fl.get('호실', []):
        if len(r['꼭짓점']) >= 3:
            o.append(f'<polygon points="{" ".join(P(p) for p in r["꼭짓점"])}" fill="rgba(60,130,255,.15)" stroke="#2a6fdb" stroke-width="1"/>')
            c = Polygon(r['꼭짓점']).centroid
            o.append(f'<text x="{c.x:.1f}" y="{-c.y:.1f}" font-size="{max(W / 70, .6):.2f}" text-anchor="middle" fill="#123f8c">{r["코드"].split(".")[-1]}</text>')
    for s in fl.get('계단', []):
        o.append(f'<circle cx="{s["위치"][0]}" cy="{-s["위치"][1]}" r="{max(W / 90, .5):.2f}" fill="#1a9a48"/>')
    for i, e in enumerate(pts):
        p = e['도면좌표']
        o.append(f'<circle cx="{p[0]}" cy="{-p[1]}" r="{max(W / 60, .8):.2f}" fill="#e0301e"/>'
                 f'<text x="{p[0] + W / 50:.1f}" y="{-p[1]:.1f}" font-size="{max(W / 45, 1):.2f}" fill="#e0301e">{i + 1}</text>')
    o.append(f'<text x="{x0 + 1:.1f}" y="{-y1 + W / 30:.1f}" font-size="{W / 40:.2f}">{code} {name} · 회색=도면 바닥, 주황 점선=OSM, 빨강=출입 지점 · IoU {A["IoU"]}</text>')
    o.append('</svg>')
    open(path, 'w', encoding='utf-8').write('\n'.join(o))


def main(only):
    gidx = load('ref/gsd/index.json')
    fidx = load('ref/floorplans/index.json')
    gsd_of = {}
    for f in gidx['floors']:
        lbl = f['FL_CD'].lstrip('0') if f['FL_CD'].isdigit() else f['FL_CD']
        if f['FILE_NM']:
            gsd_of.setdefault((f['BLD_CD'], lbl), os.path.join(REF, f['FILE_PATH'] + f['FILE_NM'] + '.gsd'))
    osm = osm_polys()
    segs = osm_ways()
    out_path = os.path.join(ROOT, 'data', 'entrances.json')
    result = load('data/entrances.json')['건물'] if (only and os.path.exists(out_path)) else {}
    for b in fidx['건물']:
        code, name = b['건물코드'], b['건물명']
        if only and code not in only:
            continue
        floors = [f for f in b['층'] if f.get('파일')]
        if not floors:
            continue
        rec = {'건물명': name, 'OSM이름': ALIAS.get(code), '문제': []}
        result[code] = rec
        try:
            one(code, name, floors, rec, osm, segs, gsd_of)
        except Exception as ex:  # 한 건물이 실패해도 나머지는 계속
            rec['문제'].append(f'처리 오류: {type(ex).__name__}: {ex}')
            print(code, name, '— 오류', ex, flush=True)

    data = {'설명': {'방법': __doc__.split('방법')[1].strip(), '층근거': '글자 > 방에 붙지 않은 문 > 가장 낮은 지상층(추정)'},
            '건물': result}
    with open(out_path, 'w', encoding='utf-8') as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)


def one(code, name, floors, rec, osm, segs, gsd_of):
    if True:
        if not rec['OSM이름'] or rec['OSM이름'] not in osm:
            rec['문제'].append('OSM 짝 없음')
            print(code, name, '— OSM 짝 없음', flush=True)
            return
        O = osm[rec['OSM이름']]
        cps, how = contacts(O, segs)
        rec['출입근거'] = how
        aligns, fls = {}, {}
        for f in floors:
            lbl = f['층']
            fl = load('ref/floorplans/' + f['파일'])
            gp = gsd_of.get((code, lbl.split('_')[0]))
            if not gp or not os.path.exists(gp):
                continue
            fp, _ = footprint(gp, fl.get('호실', []))
            if fp is None:
                continue
            A = align(fp, O)
            A['면적비'] = round(fp.area / O.area, 2)
            aligns[lbl], fls[lbl] = (A, fp), fl
        if not aligns:
            rec['문제'].append('도면 바닥 윤곽을 못 만듦')
            print(code, name, '— 윤곽 없음', flush=True)
            return
        ground = [l for l in aligns if floor_order(l) >= 1] or list(aligns)
        g0 = min(ground, key=floor_order)
        rec['맞춤'] = {l: {k: v for k, v in a[0].items() if k not in ('c_fp', 'c_osm')} for l, a in aligns.items()}
        A0 = aligns[g0][0]
        if A0['IoU'] < 0.7:
            rec['문제'].append(f'겹침 낮음 (지상 {g0}층 IoU {A0["IoU"]})')
        if not 0.7 <= A0['면적비'] <= 1.4:
            rec['문제'].append(f'면적 차이 큼 (도면/OSM {A0["면적비"]})')
        cands = rank_candidates(plan_candidates(fls[g0], aligns[g0][1]), A0, segs)
        rec['도면후보'] = [{k: (v if k != 'p' else [round(x, 2) for x in v]) for k, v in c.items()} for c in cands[:6]]
        if how != '닿음' or not cps:
            # 길이 건물에 닿지 않으면 도면 후보 중 점수가 가장 좋은 것과, 그와 5점 안이면서 계단에 붙은 것
            if cands:
                best = cands[0]['점수']
                pick = [c for c in cands if c is cands[0] or (c['점수'] <= best + 5 and c['계단'] < 5)][:3]
                cps = [(to_osm(c['p'], A0), '도면 후보') for c in pick]
                how = '도면 후보(공용 공간이 바깥벽에 닿는 곳, 가까운 길 순)'
                rec['출입근거'] = how
                rec['문제'].append('OSM 길이 닿지 않아 도면으로 추정')
            elif not cps:
                rec['문제'].append('20m 안에 길 없음')
            else:
                rec['문제'].append('길이 닿지 않아 가까운 길로 추정')
        else:
            # 길이 닿으면 그 점을 가장 가까운 도면 후보(6m 안)로 옮긴다
            moved = []
            for q, hw in cps:
                pq = to_plan(q, A0)
                near = min(cands, key=lambda c: math.dist(c['p'], pq), default=None)
                if near and math.dist(near['p'], pq) < 6:
                    moved.append((to_osm(near['p'], A0), hw))
                else:   # 후보가 멀면 도면 바깥벽에서 가장 가까운 점 (OSM 윤곽 위에 떠 있지 않게)
                    ring0 = aligns[g0][1].exterior
                    w = ring0.interpolate(ring0.project(Point(pq)))
                    moved.append((to_osm((w.x, w.y), A0), hw + ' (벽에 붙임)'))
            # 같은 곳으로 모인 점은 하나로
            cps = [m for k, m in enumerate(moved) if all(math.dist(m[0], n[0]) > 4 for n in moved[:k])]
        if code in DORM and cands:
            st = [c for c in cands if c['계단'] < 6]
            if st:
                cps = [(to_osm(st[0]['p'], A0), '도면 후보(계단 정면)')]
                rec['출입근거'] = '사용자 규칙: 문을 열면 정면에 계단. 계단 6m 안 후보 중 길에 가장 가까운 곳'
            else:
                # 공용 공간 후보가 계단에서 멀면: 계단에서 가장 가까운 바깥벽 지점 (도면 바닥 윤곽이 실제보다 넓게 잡힌 동)
                ring0 = aligns[g0][1].exterior
                stairs = fls[g0].get('계단', [])
                if stairs:
                    sp = min((ring0.interpolate(ring0.project(Point(x['위치']))) for x in stairs),
                             key=lambda q: min(math.dist((q.x, q.y), x['위치']) for x in stairs))
                    cps = [(to_osm((sp.x, sp.y), A0), '계단에서 가장 가까운 바깥벽')]
                    rec['출입근거'] = '사용자 규칙: 문을 열면 정면에 계단. 공용 후보가 없어 계단에서 가장 가까운 바깥벽'
                    rec['문제'].append('입구를 계단 기준으로만 잡음 (확인 그림 볼 것)')
                else:
                    rec['문제'].append('계단 옆 후보 없음 (사용자 규칙과 어긋남)')
        if code in DOOR_COUNT and cands:
            n = DOOR_COUNT[code]
            have = [to_plan(q, A0) for q, _ in cps]
            for c in cands:
                if len(have) >= n:
                    break
                if all(math.dist(c['p'], h) > 8 for h in have):
                    have.append(c['p'])
                    cps.append((to_osm(c['p'], A0), '도면 후보(문 수 채움)'))
            rec['문수'] = {'사용자 기억': n, '찾음': len(cps)}
            if len(cps) < n:
                rec['문제'].append(f'문 {n}개 중 {len(cps)}개만 찾음')
        ents = []
        for q, hw in cps:
            e = {'위경도': [round(v, 7) for v in unproj(*q)], '길': hw, '층별': {}}
            for lbl, (A, fp) in aligns.items():
                p = to_plan(q, A)
                c = fp.centroid
                e['층별'][lbl] = look(fls[lbl], p, (c.x, c.y))
            pick, why = None, None
            for lbl in sorted(e['층별'], key=floor_order):
                v = e['층별'][lbl]
                if '글자' in v:
                    pick, why = lbl, f"글자 '{v['글자']}'"
                    break
            if not pick:
                for lbl in sorted(e['층별'], key=floor_order):
                    if '바깥문거리' in e['층별'][lbl]:
                        pick, why = lbl, '방에 붙지 않은 문'
                        break
            if code in DORM:
                pick, why = g0, '사용자 확인: 생활관은 1층으로 들어간다 (대부분의 동)'
            if not pick:
                pick, why = g0, '단서 없음: 가장 낮은 지상층 [추정]'
            e['층'], e['층근거'] = pick, why
            e['도면좌표'] = [round(v, 2) for v in to_plan(q, aligns[pick][0])]
            ents.append(e)
        rec['출입'] = ents
        if ents and all('추정' in e['층근거'] for e in ents):
            rec['문제'].append('층 단서 없음')
        svg_check(code, name, aligns[g0][1], aligns[g0][0], O, fls[g0],
                  [dict(e, 도면좌표=[round(v, 2) for v in to_plan(_q, aligns[g0][0])]) for e, (_q, _) in zip(ents, cps)],
                  os.path.join(REF, 'floorplans', code, 'entrances.svg'))
        print(code, name, f"IoU {A0['IoU']} 각도 {A0['각도']} 면적비 {A0['면적비']} 출입 {len(ents)}",
              '/'.join(rec['문제']) or '', flush=True)


if __name__ == '__main__':
    main(set(sys.argv[1:]))
