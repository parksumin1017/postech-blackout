"""도면 건물을 같은 설계끼리 묶고, OSM 이름으로 짝이 없는 건물을 모양과 위치로 OSM 건물에 짝짓는다.

입력:  ref/floorplans/, ref/gsd/, ref/osm/buildings_geom.json, data/entrances.json, data/campus_graph.json
출력:  data/building_groups.json

사용:  python tools/group_buildings.py
"""
import os, sys, json, math, re
from itertools import combinations
from shapely.geometry import Polygon
from shapely import affinity

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from find_entrances import footprint, align, ALIAS, proj, load, REF, ROOT, floor_order, iou  # noqa: E402

# 짝 없는 건물 중 게임에 쓰일 것, 그리고 위치 힌트(그래프 장소 id 또는 위경도). 힌트가 없으면 캠퍼스 전체에서 찾는다.
WANTED = {
    'P184': 'D-05', 'P185': 'D-05', 'P186': 'D-05', 'P187': 'D-05', 'P188': 'D-05', 'P189': 'D-05',
    'P075': 'D-10', 'P090': None, 'P201': None, 'P202': None, 'P203': 'D-01', 'P204': None,
    'P207': 'X-main', 'P208': 'X-east',
}


def ground_floor(b):
    fl = [f for f in b['층'] if f.get('파일')]
    up = [f for f in fl if floor_order(f['층']) >= 1] or fl
    return min(up, key=lambda f: floor_order(f['층'])) if up else None


def sig(b):
    fl = [f for f in b['층'] if f.get('파일')]
    above = sorted((f for f in fl if floor_order(f['층']) >= 1), key=lambda f: floor_order(f['층']))
    return {'지상층수': len(above), '지하': any(floor_order(f['층']) < 0 for f in fl),
            '층별호실': [f.get('호실수', 0) for f in above]}


def main():
    fidx = load('ref/floorplans/index.json')
    gidx = load('ref/gsd/index.json')
    gsd_of = {}
    for f in gidx['floors']:
        lbl = f['FL_CD'].lstrip('0') if f['FL_CD'].isdigit() else f['FL_CD']
        if f['FILE_NM']:
            gsd_of.setdefault((f['BLD_CD'], lbl), os.path.join(REF, f['FILE_PATH'] + f['FILE_NM'] + '.gsd'))
    ents = load('data/entrances.json')['건물']
    fps, sigs, names = {}, {}, {}
    for b in fidx['건물']:
        g = ground_floor(b)
        if not g:
            continue
        code = b['건물코드']
        gp = gsd_of.get((code, g['층'].split('_')[0]))
        if not gp or not os.path.exists(gp):
            continue
        fl = load('ref/floorplans/' + g['파일'])
        try:
            fp, _ = footprint(gp, fl.get('호실', []))
        except Exception as ex:
            print(code, '윤곽 오류', ex)
            continue
        if fp is None:
            continue
        fps[code], sigs[code], names[code] = fp, sig(b), b['건물명']
    print('윤곽', len(fps), flush=True)

    # ---- 1. 같은 설계 묶기: 지상 층수가 같고, 1층 윤곽을 서로 맞췄을 때 겹침 0.85 이상 ----
    parent = {c: c for c in fps}
    def find(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c
    pair = {}
    for a, b in combinations(sorted(fps), 2):
        if sigs[a]['지상층수'] != sigs[b]['지상층수']:
            continue
        ra = fps[a].area / fps[b].area
        if not 0.85 <= ra <= 1.18:
            continue
        s = align(fps[a], fps[b])['IoU']
        if s >= 0.85:
            pair[(a, b)] = s
            parent[find(a)] = find(b)
    groups = {}
    for c in fps:
        groups.setdefault(find(c), []).append(c)
    multi = sorted((sorted(v) for v in groups.values() if len(v) > 1), key=lambda v: (-len(v), v))
    print('묶음', len(multi), flush=True)

    # ---- 2. 짝 없는 건물을 OSM 건물(이름 없는 것 + 아직 안 쓴 이름)과 모양·위치로 짝짓기 ----
    used = set(ALIAS.values())
    cands = []
    for w in load('ref/osm/buildings_geom.json')['elements']:
        nm = (w.get('tags') or {}).get('name')
        if nm in used or not w.get('geometry') or len(w['geometry']) < 4:
            continue
        pg = Polygon([proj(q['lat'], q['lon']) for q in w['geometry']]).buffer(0)
        cands.append({'osm_id': w['id'], '이름': nm, 'poly': pg})
    nodes = {n['id']: n for n in load('data/campus_graph.json')['nodes']}
    match = {}
    for code, hint in WANTED.items():
        if code not in fps:
            match[code] = {'건물명': names.get(code, code), '결과': '도면 윤곽 없음'}
            continue
        fp = fps[code]
        hp = None
        if hint and hint in nodes:
            hp = proj(nodes[hint]['lat'], nodes[hint]['lon'])
        scored = []
        for c in cands:
            ra = fp.area / c['poly'].area
            if not 0.6 <= ra <= 1.6:
                continue
            d = math.dist(hp, (c['poly'].centroid.x, c['poly'].centroid.y)) if hp else None
            if hp and d > 400:
                continue
            A = align(fp, c['poly'])
            scored.append((A['IoU'] - (d / 2000 if d else 0), A['IoU'], d, c, A))
        scored.sort(key=lambda t: -t[0])
        match[code] = {'건물명': names[code], '위치힌트': hint,
                       '후보': [{'osm_id': c['osm_id'], 'OSM이름': c['이름'], 'IoU': round(s, 3),
                                '힌트거리': round(d) if d is not None else None,
                                '면적비': round(fp.area / c['poly'].area, 2)} for _, s, d, c, A in scored[:3]]}
    # 교수아파트처럼 같은 힌트를 공유하는 건물은 같은 OSM 건물을 두 번 갖지 않게 탐욕 배정
    taken = set()
    order = sorted((c for c in match if match[c].get('후보')), key=lambda c: -match[c]['후보'][0]['IoU'])
    for code in order:
        pick = next((h for h in match[code]['후보'] if h['osm_id'] not in taken), None)
        if pick and pick['IoU'] >= 0.7:
            taken.add(pick['osm_id'])
            match[code]['결과'] = '짝 찾음' + (' (확실)' if pick['IoU'] >= 0.85 else ' (검토)')
            match[code]['짝'] = pick
        else:
            match[code]['결과'] = '못 찾음'

    out = {'설명': {'묶음': '지상 층수가 같고 1층 윤곽 겹침(IoU) 0.85 이상인 건물끼리 이은 것',
                   '짝': '도면 1층 윤곽과 OSM 건물 윤곽의 겹침, 위치 힌트 400m 안, 면적비 0.6~1.6. IoU 0.85 이상 확실, 0.7~0.85 검토'},
           '묶음': [{'건물': [{'코드': c, '이름': names[c], '층별호실': sigs[c]['층별호실'],
                              '출입층': [e['층'] + ('?' if '추정' in e['층근거'] else '') for e in ents.get(c, {}).get('출입', [])]}
                             for c in g]} for g in multi],
           '짝짓기': match}
    with open(os.path.join(ROOT, 'data', 'building_groups.json'), 'w', encoding='utf-8') as fp:
        json.dump(out, fp, ensure_ascii=False, indent=1)
    for g in multi:
        print(' + '.join(names[c] for c in g))
    for c, m in match.items():
        print(c, m['건물명'], m.get('결과'), m.get('짝'))


if __name__ == '__main__':
    main()
