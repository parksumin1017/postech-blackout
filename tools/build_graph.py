"""캠퍼스 연결 그래프 생성기 (실제 지도 기준, 2판).

자료: OpenStreetMap (ref/osm/*.json, © OpenStreetMap contributors, ODbL)
  - buildings.json: 건물 이름과 위치
  - ways.json: 도로, 보도, 계단 (계단 칸 수 포함)
  - features.json: 운동장, 연못, 동상, 출입문 같은 야외 장소

하는 일 (3판: 길 중심)
1. PLACES에 적힌 장소를 실제 위치에 놓는다.
2. 실제 길(보도·차도·계단)을 간선으로 쓴다. 장소는 가장 가까운 길에 붙는다.
   그래서 건물끼리 바로 이어지는 연결은 없고, 늘 길을 거쳐 간다.
3. 장소가 없는 막다른 길은 걷어내고, 갈림길 사이 길은 간선 하나로 합친다.
4. 간선마다 실제 길이, 계단 칸 수, 계단·도로 이름, 이동 시간(추정)을 붙인다.
5. 건물 안 통로처럼 OSM에 없는 연결은 EXTRA_EDGES에 직접 적는다.
6. data/campus_graph.json (게임 데이터)과 mockup/map_viewer.html (확인 화면)을 만든다.

실행: python tools/build_graph.py
"""
import heapq
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAT0, LON0 = 36.0140, 129.3220
KX, KY = math.cos(math.radians(LAT0)) * 111320, 110540   # 위경도 → 미터

WALK_M_PER_MIN = 75      # 조심해서 걷는 속도 (추정)
STEPS_PER_MIN = 80       # 계단 칸 수당 추가 시간 (추정)
BOX_MARGIN_M = 150       # 장소들을 감싸는 범위 밖의 길은 버린다
MERGE_M = 15             # 이보다 짧은 간선으로 붙은 갈림길은 하나로 합친다
DOOR_R = 2               # 건물 윤곽에서 이 거리 안에 끝나는 길은 그 건물 출입 지점으로 본다
CORRIDOR_M = 20          # 두 길이 서로 이 거리 안에 붙어 있으면 '같은 통로'로 본다
FAR_M = 100              # 안 쓰이는 갈림길 중 장소에서 이보다 먼 것은 지운다
REDUNDANT = 1.15         # 다른 길로 이 배수(+10m) 안에 갈 수 있으면 그 간선은 지운다
NO_SERVICE = set()   # 진입로·주차장 통로도 사람이 걷는 길이므로 빼지 않는다
NO_WALK = set()   # 아포칼립스: 법적 통행 금지와 무관하게 몸으로 지나갈 수 있는 길은 모두 넣는다
FOOT = {"footway", "steps", "pedestrian", "path", "cycleway", "corridor", "elevator"}
# 78계단 옆 육교형 보도 = 해동78타워 승강기로 이어지는 길 (OSM bridge=yes, 2019년 기사로 타워 존재 확인)
TOWER_WAYS = {717499462, 1531570227, 1531570228}
TOWER_NAME = "해동78타워"

# 위치 지정 방법
#   ("osm", [건물 이름...])        OSM 건물 중심 (여러 개면 평균)
#   ("ll", 위도, 경도)              OSM 야외 장소 등 좌표 직접
#   ("inferred", 위도, 경도)        OSM 위치이지만 그게 그 장소라는 건 추정 (이름이 OSM에 없음)
#   ("off", 기준 id, 동쪽 m, 북쪽 m) 다른 장소에서 떨어진 위치 (추정)
# (id, 이름, 종류, 구역, 위치, 메모)
PLACES = [
    # 교사지역
    ("M-01", "대학본부", "building", "교사지역", ("osm", ["대학본부 (Administration Building)"]), ""),
    ("M-02", "제1공학관", "building", "교사지역", ("osm", ["제1공학관"]), ""),
    ("M-03", "무은재기념관", "building", "교사지역", ("osm", ["무은재기념관"]), ""),
    ("M-04", "제2공학관", "building", "교사지역", ("osm", ["제2공학관"]), ""),
    ("M-05", "제4공학관", "building", "교사지역", ("osm", ["제4공학관"]), ""),
    ("M-06", "학생회관", "building", "교사지역", ("osm", ["학생회관"]), ""),
    ("M-07", "제5공학관", "building", "교사지역", ("osm", ["제5공학관"]), ""),
    ("M-08", "제3공학관", "building", "교사지역", ("osm", ["제3공학관"]), ""),
    ("M-09", "대강당", "building", "교사지역", ("osm", ["대강당"]), ""),
    ("M-10", "수리과학관", "building", "교사지역", ("osm", ["수리과학관"]), ""),
    ("M-11", "노벨동산", "outdoor", "교사지역", ("ll", 36.01017, 129.32208), ""),
    ("M-13", "LG연구동", "building", "교사지역", ("osm", ["LG연구동"]), ""),
    ("M-14", "환경공학동", "building", "교사지역", ("osm", ["환경공학동"]), ""),
    ("M-15", "운동장", "outdoor", "교사지역", ("ll", 36.01301, 129.31948), ""),
    ("M-16", "POSCO 국제관", "building", "교사지역", ("osm", ["포스코국제관"]), ""),
    ("M-17", "박태준 동상", "outdoor", "교사지역", ("ll", 36.01011, 129.32195), ""),
    ("M-18", "인공지능연구원", "building", "교사지역", ("osm", ["인공지능연구원"]), ""),
    ("M-19", "체인지업그라운드", "building", "교사지역", ("osm", ["체인지업그라운드"]), ""),
    ("M-20", "중앙분수대", "outdoor", "교사지역", ("ll", 36.01076, 129.32292), ""),
    ("O-plaza", "공학관 중앙 광장", "outdoor", "교사지역", ("inferred", 36.01173, 129.32184),
     "OSM 보행자 광장 구역(약 2,600㎡). 대강당·무은재기념관·수리과학관 사이. 이름은 OSM에 없음"),
    ("O-storm", "폭풍의언덕", "outdoor", "교사지역", ("inferred", 36.01392, 129.32236),
     "큰 잔디밭 (지형). OSM 잔디밭 구역 중 캠퍼스에서 가장 큰 곳(약 3.3만㎡). 이게 폭풍의언덕이라는 건 추정"),
    ("O-78", "78계단", "stairs", "교사지역", ("steps", "78계단"), "교사지역과 기숙사지역을 잇는 계단"),
    # 기숙사
    *[(f"DM-{i:02d}", f"기숙사 {i}동", "building", "기숙사", ("osm", [f"남자 기숙사 {i}"]), "")
      for i in range(1, 20) if i not in (14, 16)],
    ("DM-14", "기숙사 14동 (24커뮤니티센터)", "building", "기숙사", ("osm", ["남자 기숙사 14"]),
     "1·2층 공용공간, 3·4층 1인실 (생활관 안내서)"),
    ("DM-16", "기숙사 16동", "building", "기숙사", ("osm", ["기숙사 16 DICE"]), ""),
    ("DM-20", "기숙사 20동", "building", "기숙사", ("osm", ["기숙사 20동 (LG 상남관)"]), "LG 상남관"),
    ("DF-1", "여학생 기숙사 1", "building", "기숙사", ("osm", ["여자 기숙사 1"]), ""),
    ("DF-2", "여학생 기숙사 2", "building", "기숙사", ("osm", ["여자 기숙사 2"]), ""),
    ("DF-3", "여학생 기숙사 3", "building", "기숙사", ("osm", ["여자 기숙사 3"]), ""),
    ("D-03", "RC (기숙사 21동)", "building", "기숙사", ("osm", ["기숙사 21동"]), "1학년 의무 입사"),
    # 생활지역
    ("D-01", "지곡회관", "building", "생활지역", ("osm", ["지곡회관 (Jigok Community Center)"]), "식당"),
    ("D-04", "대학원아파트", "building", "생활지역",
     ("osm", [f"대학원생 아파트 {i}동" for i in range(1, 5)]), "4개 동"),
    ("D-05", "교수아파트", "building", "생활지역", ("ll", 36.02171, 129.32467),
     "OSM '포항공대교수아파트' 구역 중심"),
    ("D-06", "체육관", "building", "생활지역", ("osm", ["대학체육관"]), ""),
    ("D-07", "포스플렉스", "building", "생활지역", ("osm", ["POSPLEX"]), ""),
    ("D-08", "테니스·풋살장", "outdoor", "생활지역", ("ll", 36.01688, 129.32417), ""),
    ("D-09", "연구원숙소 (포스빌)", "building", "생활지역",
     ("osm", [f"posville {i}" for i in range(1, 7)]), "여러 동"),
    ("D-10", "통나무집", "building", "생활지역", ("ll", 36.01798, 129.32267), ""),
    ("O-pond", "지곡 연못", "outdoor", "생활지역", ("ll", 36.01513, 129.32256), ""),
    # 실험동지역
    ("E-01", "포항가속기연구소", "building", "실험동지역", ("osm", ["Pohang Accelerator Lab"]), ""),
    ("E-02", "나노융합기술원", "building", "실험동지역", ("osm", ["나노융합기술원"]), ""),
    ("E-03", "생명과학관", "building", "실험동지역", ("osm", ["생명과학관"]), ""),
    ("E-04", "기기공작동", "building", "실험동지역", ("osm", ["기계공작동"]), ""),
    ("E-05", "기계실험동", "building", "실험동지역", ("osm", ["기계실험동"]), ""),
    ("E-06", "풍동동", "building", "실험동지역", ("osm", ["풍동동"]), ""),
    ("E-08", "제1실험동", "building", "실험동지역", ("osm", ["제1실험동"]), ""),
    ("E-09", "화학관", "building", "실험동지역", ("osm", ["화학관"]), ""),
    ("E-11", "제2실험동", "building", "실험동지역", ("osm", ["제2실험동"]), ""),
    # 도서관 및 연구소지역
    ("S-01", "청암학술정보관", "building", "연구소지역", ("osm", ["박태준학술정보관"]),
     "도서관. 총 6층, 입구는 1층과 5층 (사용자 교정)"),
    ("S-02", "C5", "building", "연구소지역", ("osm", ["C5"]), ""),
    ("S-03", "지곡연구동", "building", "연구소지역", ("osm", ["지곡연구동"]), ""),
    ("S-04", "생명공학연구센터", "building", "연구소지역", ("osm", ["생명공학연구센터"]), ""),
    ("S-05", "포항금속소재산업진흥원", "building", "연구소지역", ("osm", ["포항금속소재산업진흥원"]), ""),
    ("S-06", "한국로봇융합연구원", "building", "연구소지역", ("osm", ["한국로봇융합연구원"]), ""),
    ("S-07", "철강대학원", "building", "연구소지역", ("osm", ["포스텍 철강대학원"]), ""),
    ("S-08", "바이오오픈이노베이션센터", "building", "연구소지역", ("osm", ["바이오오픈이노베이션센터"]), ""),
    ("O-108", "108계단", "stairs", "연구소지역", ("stairs_on_path", (36.01275, 129.32474), "S-04"),
     "도서관 5층 입구 쪽에서 생명공학연구센터로 내려가는 계단 (사용자 교정). 지도상 위치는 경로 위 계단으로 추정"),
    # RIST
    ("R-01", "RIST 관리동", "building", "RIST", ("osm", ["포항산업과학연구원 관리동"]), ""),
    ("R-02", "RIST 연구1동", "building", "RIST", ("osm", ["포항산업과학연구원 연구1동"]), ""),
    ("R-03", "RIST 연구2동", "building", "RIST", ("osm", ["포항산업과학연구원 연구2동"]), ""),
    ("R-04", "RIST 연구3동", "building", "RIST", ("osm", ["포항산업과학연구원 연구3동"]), ""),
    ("R-05", "RIST 연구4동", "building", "RIST", ("osm", ["포항산업과학연구원 연구4동"]), ""),
    ("R-06", "RIST 식당", "building", "RIST", ("osm", ["포항산업과학연구원 식당"]), ""),
    # 출구 (봉쇄선)
    ("X-main", "정문", "exit", "밖", ("ll", 36.0072579, 129.326777), "청암로가 캠퍼스를 나가는 지점 (OSM 청암로 끝, 위치는 사용자 지정)"),
    ("X-side", "샛문", "exit", "밖", ("ll", 36.0068375, 129.3236773), "OSM 출입문 (barrier=gate, 이름 없음). 이름은 사용자"),
    ("X-east", "동문", "exit", "밖", ("ll", 36.01559, 129.32430), ""),
]

# 자동으로 못 잡는 연결 (사용자 교정 등). (a, b, 메모, 건물 안 연결인지)
# OSM에는 건물 안 통로가 없어서, 건물끼리 안으로 이어진 곳은 여기에 직접 적는다.
EXTRA_EDGES = [
    # OSM에 없는 포스텍 내부인 샛길을 사용자가 알려주면 여기에만 넣는다.
]


def proj(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def unproj(x, y):
    return (LAT0 + y / KY, LON0 + x / KX)


def load(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return json.load(f)


class Net:
    """OSM 보행 길망."""

    def __init__(self, ways):
        self.vid, self.xy, self.adj = {}, [], []
        self.named_steps = {}
        for w in ways:
            hw = w["tags"].get("highway")
            if hw in NO_WALK:
                continue
            steps = int(w["tags"].get("step_count", 0) or 0) if hw == "steps" else 0
            name = w["tags"].get("name", "")
            g = w["geometry"]
            if hw == "steps" and name:
                self.named_steps.setdefault(name, []).extend(proj(p["lat"], p["lon"]) for p in g)
            for a, b in zip(g, g[1:]):
                u, v = self._v(a), self._v(b)
                d = math.dist(self.xy[u], self.xy[v])
                info = (hw, name, steps, w["id"])
                self.adj[u].append((v, d, info))
                self.adj[v].append((u, d, info))

    def _v(self, p):
        k = (round(p["lat"], 6), round(p["lon"], 6))
        if k not in self.vid:
            self.vid[k] = len(self.xy)
            self.xy.append(proj(p["lat"], p["lon"]))
            self.adj.append([])
        return self.vid[k]

    def nearest(self, p):
        return min(range(len(self.xy)), key=lambda i: (self.xy[i][0] - p[0]) ** 2 + (self.xy[i][1] - p[1]) ** 2)

    def tree(self, src):
        dist, prev = {src: 0.0}, {}
        q = [(0.0, src)]
        while q:
            d, u = heapq.heappop(q)
            if d > dist[u]:
                continue
            for v, w, info in self.adj[u]:
                if d + w < dist.get(v, 1e18):
                    dist[v], prev[v] = d + w, (u, w, info)
                    heapq.heappush(q, (d + w, v))
        return dist, prev

    @staticmethod
    def path(prev, t):
        """끝점 t까지의 (정점 목록, 구간 정보 목록)."""
        verts, segs, v = [t], [], t
        while v in prev:
            u, w, info = prev[v]
            segs.append((w, info))
            verts.append(u)
            v = u
        return verts[::-1], segs[::-1]


def _seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def same_corridor(p1, p2, r=None):
    """두 길(좌표 목록)이 서로 r m 안에 붙어 있으면 같은 통로."""
    r = CORRIDOR_M if r is None else r
    def far(ps, line):
        if len(line) < 2:
            return max((math.dist(p, line[0]) for p in ps), default=0)
        return max((min(_seg_dist(p, a, b) for a, b in zip(line, line[1:])) for p in ps), default=0)
    return bool(p1) and bool(p2) and far(p1, p2) <= r and far(p2, p1) <= r


def background(box):
    """확인 화면 배경용: 건물 윤곽과 모든 길 (미터 좌표). 게임 데이터에는 넣지 않는다."""
    inside = lambda p: box[0] < p[0] < box[2] and box[1] < p[1] < box[3]
    r = lambda p: [round(p[0], 1), round(p[1], 1)]
    blds, roads = [], []
    path = os.path.join(ROOT, "ref", "osm", "buildings_geom.json")
    if os.path.exists(path):
        for w in load("ref/osm/buildings_geom.json")["elements"]:
            pts = [proj(q["lat"], q["lon"]) for q in w.get("geometry", [])]
            if pts and any(inside(p) for p in pts):
                blds.append({"name": w.get("tags", {}).get("name", ""), "pts": [r(p) for p in pts]})
    for w in load("ref/osm/ways.json")["elements"]:
        pts = [proj(q["lat"], q["lon"]) for q in w["geometry"]]
        if any(inside(p) for p in pts):
            roads.append({"hw": w["tags"].get("highway", ""), "pts": [r(p) for p in pts]})
    return {"buildings": blds, "roads": roads}


def main():
    bld = load("ref/osm/buildings.json")["elements"]
    ways = load("ref/osm/ways.json")["elements"]
    net = Net(ways)

    # ---- 1. 장소 위치 ----
    by_name = {}
    for e in bld:
        nm = e.get("tags", {}).get("name")
        if nm and "center" in e:
            by_name.setdefault(nm, []).append(proj(e["center"]["lat"], e["center"]["lon"]))

    pos, src, info, deferred = {}, {}, {}, []
    stair_name = {}    # OSM 계단 길 id → 이름 (108계단처럼 OSM에 이름이 없는 계단)
    for pid, name, kind, zone, spec, note in PLACES:
        info[pid] = dict(name=name, kind=kind, zone=zone, note=note)
        t = spec[0]
        if t == "osm":
            pts = [p for nm in spec[1] for p in by_name.get(nm, [])]
            assert pts, (pid, spec)
            pos[pid] = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            src[pid] = "osm"
        elif t == "ll":
            pos[pid], src[pid] = proj(spec[1], spec[2]), "ll"
        elif t == "inferred":
            pos[pid], src[pid] = proj(spec[1], spec[2]), "inferred"
        elif t == "steps":
            pts = net.named_steps[spec[1]]
            pos[pid] = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
            src[pid] = "osm"
        else:
            deferred.append((pid, spec))
    for pid, spec in deferred:
        if spec[0] == "off":
            bx, by = pos[spec[1]]
            pos[pid], src[pid] = (bx + spec[2], by + spec[3]), "estimated"
    for pid, spec in deferred:   # 108계단: 두 장소 사이 경로 위 가장 큰 계단
        if spec[0] == "stairs_on_path":
            start = proj(*spec[1]) if isinstance(spec[1], tuple) else pos[spec[1]]   # 시작점: 육교 끝(OSM 좌표)
            dist, prev = net.tree(net.nearest(start))
            verts, segs = net.path(prev, net.nearest(pos[spec[2]]))
            best = max((st, k, wid) for k, (w, (hw, _, st, wid)) in enumerate(segs) if hw == "steps")
            stair_name[best[2]] = info[pid]["name"]
    # 계단은 장소가 아니라 길(간선)의 일부다. 이름만 해당 계단 구간에 붙이고 장소 목록에서는 뺀다.
    for pid in [p for p in info if info[p]["kind"] == "stairs"]:
        pos.pop(pid, None)
        src.pop(pid, None)

    # ---- 2. 캠퍼스 안의 길 구간 ----
    xs, ys = [p[0] for p in pos.values()], [p[1] for p in pos.values()]
    box = (min(xs) - BOX_MARGIN_M, min(ys) - BOX_MARGIN_M, max(xs) + BOX_MARGIN_M, max(ys) + BOX_MARGIN_M)
    inside = lambda p: box[0] < p[0] < box[2] and box[1] < p[1] < box[3]
    segs = []          # [a(x,y), b(x,y), (highway, name, steps)]
    for w in ways:
        hw = w["tags"].get("highway")
        if hw in NO_WALK or w["tags"].get("service") in NO_SERVICE:
            continue
        pts = [proj(p["lat"], p["lon"]) for p in w["geometry"]]
        steps_total = int(w["tags"].get("step_count", 0) or 0) if hw == "steps" else 0
        L = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])) or 1
        for a, b in zip(pts, pts[1:]):
            if inside(a) and inside(b):
                nm = stair_name.get(w["id"], w["tags"].get("name", ""))
                if w["id"] in TOWER_WAYS:
                    hw, nm = "elevator", TOWER_NAME
                segs.append([a, b, (hw, nm, steps_total * math.dist(a, b) / L)])

    # ---- 2-2. 가장 큰 길망에 이어진 구간만 남긴다 (따로 떨어진 고리 길에 장소가 붙지 않게) ----
    _k = lambda p: (round(p[0], 2), round(p[1], 2))
    _par = {}
    def _f(v):
        _par.setdefault(v, v)
        while _par[v] != v:
            _par[v] = _par[_par[v]]
            v = _par[v]
        return v
    for a, b, _ in segs:
        _par[_f(_k(a))] = _f(_k(b))
    _size = {}
    for a, b, _ in segs:
        r = _f(_k(a))
        _size[r] = _size.get(r, 0) + math.dist(a, b)
    _main = max(_size, key=_size.get)
    _n0 = len(segs)
    segs = [sg for sg in segs if _f(_k(sg[0])) == _main]
    print(f"큰 길망에 이어지지 않아 뺀 구간 {_n0 - len(segs)}개 (길망 조각 {len(_size)}개)")

    # ---- 3. 장소를 길에 붙인다 ----
    key = lambda p: (round(p[0], 2), round(p[1], 2))
    def closest(p, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L2 = dx * dx + dy * dy
        t = 0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
        q = (a[0] + t * dx, a[1] + t * dy)
        return t, q, math.dist(p, q)

    # 건물 윤곽 (OSM). 윤곽에 닿거나 안으로 들어가는 길 끝점은 모두 그 건물의 출입 지점으로 본다.
    polys_by_name = {}
    for w in load("ref/osm/buildings_geom.json")["elements"]:
        nm = w.get("tags", {}).get("name")
        if nm and w.get("geometry"):
            polys_by_name.setdefault(nm, []).append([proj(q["lat"], q["lon"]) for q in w["geometry"]])
    polys = {}
    for pid, name, kind, zone, spec, note in PLACES:
        if spec[0] == "osm":
            polys[pid] = [pg for nm in spec[1] for pg in polys_by_name.get(nm, [])]

    def in_poly(p, pg):
        x, y, c = p[0], p[1], False
        for (x1, y1), (x2, y2) in zip(pg, pg[1:] + pg[:1]):
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1:
                c = not c
        return c

    def poly_dist(p, pgs):
        best = 1e18
        for pg in pgs:
            if in_poly(p, pg):
                return 0.0
            best = min(best, min(_seg_dist(p, a, b) for a, b in zip(pg, pg[1:] + pg[:1])))
        return best

    fallback = set()   # 윤곽에 닿는 길이 없어 가장 가까운 길로 근사한 장소
    cuts = {}          # 구간 번호 → [(t, 점, 장소)]
    door = {}          # 장소 → [붙는 점, ...]
    for pid, p in pos.items():
        doors = []
        if polys.get(pid):
            seen = []
            for a, b, _ in segs:
                for q in (a, b):
                    if poly_dist(q, polys[pid]) <= DOOR_R and all(math.dist(q, r) > 3 for r in seen):
                        seen.append(q)
            doors = seen
        if not doors:
            # 윤곽에 닿는 길이 없으면 건물 윤곽(없으면 장소 점)에서 가장 가까운 길 구간에 붙인다
            srcs = [v for pg in polys.get(pid, []) for v in pg] or [p]
            k, (t, q, d) = min(((k, closest(c, s_[0], s_[1])) for c in srcs for k, s_ in enumerate(segs)),
                               key=lambda x: x[1][2])
            cuts.setdefault(k, []).append((t, q, pid))
            doors = [q]
            fallback.add(pid)
        door[pid] = doors

    adj = {}           # 점 → {이웃 점: (길이, 정보)}
    def link(a, b, inf):
        L = math.dist(a, b)
        if L < 1e-6:
            return
        adj.setdefault(key(a), {})[key(b)] = (L, inf)
        adj.setdefault(key(b), {})[key(a)] = (L, inf)
    xy = {}
    for k, (a, b, inf) in enumerate(segs):
        pts = [(0.0, a)] + sorted((t, q) for t, q, _ in cuts.get(k, [])) + [(1.0, b)]
        L = math.dist(a, b) or 1
        for (t1, p1), (t2, p2) in zip(pts, pts[1:]):
            xy[key(p1)], xy[key(p2)] = p1, p2
            link(p1, p2, (inf[0], inf[1], inf[2] * (t2 - t1)))
    door_pt = {pid: [key(q) for q in qs] for pid, qs in door.items()}
    for qs in door.values():
        for q in qs:
            xy[key(q)] = q
    anchor = {v for vs in door_pt.values() for v in vs}

    # ---- 4. 막다른 길(장소가 없는 끝) 걷어내기 ----
    changed = True
    while changed:
        changed = False
        for v in list(adj):
            if v not in anchor and len(adj[v]) <= 1:
                for u in adj[v]:
                    adj[u].pop(v, None)
                del adj[v]
                changed = True

    # ---- 5. 갈림길만 남기고 그 사이 길을 하나의 간선으로 합친다 ----
    keyv = {v for v in adj if v in anchor or len(adj[v]) != 2}
    gedges = {}        # (u, v, 길이) → 합친 정보
    for u in keyv:
        for v0 in adj[u]:
            L, foot, steps, stairs, roads = 0.0, 0.0, 0.0, [], []
            prev, cur = u, v0
            pts = [xy[u]]
            while True:
                l, (hw, nm, st) = adj[prev][cur]
                L += l
                steps += st
                if hw in FOOT:
                    foot += l
                if hw in ("steps", "elevator") and nm and nm not in stairs:
                    stairs.append(nm)
                if hw not in FOOT and nm and nm not in roads:
                    roads.append(nm)
                pts.append(xy[cur])
                if cur in keyv:
                    break
                nxt = [x for x in adj[cur] if x != prev][0]
                prev, cur = cur, nxt
            k2 = (min(u, cur), max(u, cur), round(L, 1), tuple(stairs))
            if u != cur and k2 not in gedges:
                if u > cur:
                    pts = pts[::-1]
                gedges[k2] = dict(L=L, foot=foot, steps=steps, stairs=stairs, roads=roads, pts=pts)

    # ---- 5-2. 아주 짧은 간선으로 붙은 갈림길은 하나로 합친다 ----
    parent = {v: v for v in keyv}
    def find(v):
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v
    for (u, v, *_), g in gedges.items():
        if g["L"] < MERGE_M and u not in anchor and v not in anchor:   # 출입 지점은 합치지 않는다
            parent[find(u)] = find(v)
    groups = {}
    for v in keyv:
        groups.setdefault(find(v), []).append(v)
    rep_of = {}
    for r, vs in groups.items():
        anchors = [v for v in vs if v in anchor]
        rv = anchors[0] if anchors else r
        cx = sum(xy[v][0] for v in vs) / len(vs)
        cy = sum(xy[v][1] for v in vs) / len(vs)
        if not anchors:
            xy[rv] = (cx, cy)
        for v in vs:
            rep_of[v] = rv
    merged = {}
    for (u, v, *_), g in gedges.items():
        a, b = rep_of[u], rep_of[v]
        if a == b:
            continue
        # 같은 두 갈림길 사이 길이 여럿이면, 같은 통로(CORRIDOR_M 안)를 지나는 것끼리만 짧은 하나로 합친다.
        # 이름 붙은 계단은 따로 남긴다.
        lst = merged.setdefault((min(a, b), max(a, b)), [])
        for k, h in enumerate(lst):
            if h["stairs"] == g["stairs"] and same_corridor(h["pts"], g["pts"]):
                if g["L"] < h["L"]:
                    lst[k] = g
                break
        else:
            lst.append(g)
    gedges = {}
    for (a, b), lst in merged.items():
        for g in lst:
            gedges[(a, b, len(gedges))] = g
    door_pt = {pid: sorted({rep_of[v] for v in vs}) for pid, vs in door_pt.items()}
    keyv = set(rep_of.values())

    # ---- 5-3. 쓸모없는 길 정리 ----
    # (가) 같은 두 점 사이 평행한 길은 하나만 (이름 붙은 계단은 따로 남김)
    # (나) 지워도 양끝 사이를 거의 같은 거리(REDUNDANT배 + 10m 이내)로 갈 수 있는 간선은 지운다 → 불필요한 순환 제거
    # (다) 장소가 없는 막다른 길을 걷어내고, 그냥 지나가기만 하는 점(연결 2개)은 없애고 앞뒤 길을 하나로 잇는다
    E = [dict(a=a, b=b, **g) for (a, b, *_), g in gedges.items()]
    protected = lambda e: bool(e["stairs"])

    def join(e1, e2, mid):
        a = e1["b"] if e1["a"] == mid else e1["a"]
        b = e2["b"] if e2["a"] == mid else e2["a"]
        p1 = e1["pts"] if e1["b"] == mid else e1["pts"][::-1]      # a → mid
        p2 = e2["pts"] if e2["a"] == mid else e2["pts"][::-1]      # mid → b
        return dict(a=a, b=b, pts=p1 + p2[1:], L=e1["L"] + e2["L"], foot=e1["foot"] + e2["foot"], steps=e1["steps"] + e2["steps"],
                    stairs=e1["stairs"] + [x for x in e2["stairs"] if x not in e1["stairs"]],
                    roads=e1["roads"] + [x for x in e2["roads"] if x not in e1["roads"]])

    def dedupe(E):
        out = {}
        for e in E:
            if e["a"] == e["b"]:
                continue
            lst = out.setdefault((min(e["a"], e["b"]), max(e["a"], e["b"])), [])
            for k, h in enumerate(lst):
                if h["stairs"] == e["stairs"] and same_corridor(h["pts"], e["pts"]):
                    if e["L"] < h["L"]:
                        lst[k] = e
                    break
            else:
                lst.append(e)
        return [e for lst in out.values() for e in lst]

    def alt_path(E, skip, s0, t0, limit):
        """간선 skip을 빼고 s0→t0 최단 경로의 (길이, 지나는 점들의 좌표)."""
        A = {}
        for i, e in enumerate(E):
            if i == skip:
                continue
            A.setdefault(e["a"], []).append((e["b"], i))
            A.setdefault(e["b"], []).append((e["a"], i))
        d, pv, q = {s0: 0.0}, {}, [(0.0, s0)]
        while q:
            c, u = heapq.heappop(q)
            if u == t0:
                pts, v = [], t0
                while v != s0:
                    u2, i = pv[v]
                    pts.extend(E[i]["pts"])
                    v = u2
                return c, pts
            if c > d[u] or c > limit:
                continue
            for v, i in A.get(u, ()):
                if c + E[i]["L"] < d.get(v, 1e18):
                    d[v], pv[v] = c + E[i]["L"], (u, i)
                    heapq.heappush(q, (d[v], v))
        return 1e18, []

    removed_cycle = removed_far = 0
    while True:
        E = dedupe(E)
        changed = False
        for i in sorted(range(len(E)), key=lambda i: -E[i]["L"]):
            e = E[i]
            if protected(e):
                continue
            limit = REDUNDANT * e["L"] + 10
            alt, apts = alt_path(E, i, e["a"], e["b"], limit)
            # 다른 길이 거의 같은 거리이고, 같은 통로를 지날 때만 중복으로 보고 지운다.
            # 다른 점을 거쳐 돌아가는 우회로(A-B-C 대신 A-C)는 남긴다.
            if alt <= limit and same_corridor(e["pts"], apts):
                E.pop(i)
                removed_cycle += 1
                changed = True
                break
        # 막다른 길, 지나가기만 하는 점
        while True:
            deg = {}
            for e in E:
                deg.setdefault(e["a"], []).append(e)
                deg.setdefault(e["b"], []).append(e)
            leaf = [v for v, es in deg.items() if v not in anchor and len(es) == 1]
            if leaf:
                E = [e for e in E if e["a"] not in leaf and e["b"] not in leaf]
                changed = True
                continue
            mid = next((v for v, es in deg.items() if v not in anchor and len(es) == 2
                        and es[0] is not es[1]), None)
            if mid is None:
                break
            e1, e2 = deg[mid]
            E = [e for e in E if e is not e1 and e is not e2] + [join(e1, e2, mid)]
            changed = True
        if not changed:
            # (라) 어떤 장소 쌍의 최단 경로에도 안 쓰이는 간선에만 닿고, 장소에서 FAR_M 넘게 떨어진 갈림길은 지운다
            #      (캠퍼스와 상관없는 바깥 고리). 캠퍼스 안 우회로는 남는다.
            used, A = set(), {}
            for i, e in enumerate(E):
                A.setdefault(e["a"], []).append((e["b"], i))
                A.setdefault(e["b"], []).append((e["a"], i))
            for s0 in anchor:
                if s0 not in A:
                    continue
                d, pv, q = {s0: 0.0}, {}, [(0.0, s0)]
                while q:
                    c, u = heapq.heappop(q)
                    if c > d[u]:
                        continue
                    for v, i in A[u]:
                        if c + E[i]["L"] < d.get(v, 1e18):
                            d[v], pv[v] = c + E[i]["L"], (u, i)
                            heapq.heappush(q, (d[v], v))
                for t0 in anchor:
                    v = t0
                    while v != s0 and v in pv:
                        u, i = pv[v]
                        used.add(i)
                        v = u
            place_xy = list(pos.values())
            dead = {v for v, es in A.items() if v not in anchor and all(i not in used for _, i in es)
                    and min(math.dist(xy[v], p) for p in place_xy) > FAR_M}
            if not dead:
                break
            removed_far += len(dead)
            E = [e for e in E if e["a"] not in dead and e["b"] not in dead]
    gedges = {(e["a"], e["b"], i): e for i, e in enumerate(E)}
    keyv = {e["a"] for e in E} | {e["b"] for e in E} | anchor

    # ---- 6. 노드와 간선 만들기 ----
    jid = {}
    for v in sorted(keyv, key=lambda v: (-v[1], v[0])):
        jid[v] = f"J-{len(jid) + 1:03d}"
    place_at = {}
    for pid, vs in door_pt.items():
        for v in vs:
            place_at.setdefault(v, []).append(pid)

    # 사용자가 확인해서 출입 근사가 문제없다고 한 장소 (추정 표시에서 뺀다)
    reviewed = {p for p in info if "기숙사" in info[p]["name"]}   # 2026-12-16 사용자: 기숙사는 문제 없음
    nodes_out, edges_out = [], []
    def add_node(i, name, kind, zone, p, position, note, est=()):
        lat, lon = unproj(*p)
        nodes_out.append({"id": i, "name": name, "kind": kind, "zone": zone, "x": round(p[0], 1), "y": round(p[1], 1),
                          "lat": round(lat, 6), "lon": round(lon, 6), "position": position, "note": note,
                          "estimate": list(est)})
    POS_EST = {"inferred": "OSM 지점이 그 장소라는 것은 추정", "ll": "OSM 좌표를 손으로 골라 넣음",
               "estimated": "위치 추정"}
    named_stairs = set(stair_name.values())   # 규칙으로 이름을 붙인 계단만 (OSM에 이름이 있는 78계단은 제외)
    def add_edge(a, b, L, steps=0.0, stairs=(), roads=(), exposure="open", note="", pts=None, est=()):
        est = list(est) + [f"계단 이름({n})을 어느 OSM 계단에 붙일지는 규칙으로 고름" for n in stairs if n in named_stairs]
        power = TOWER_NAME in stairs
        if stairs:
            note = (note + " " if note else "") + "·".join(stairs)
        if roads:
            note = (note + " " if note else "") + "(" + ", ".join(roads) + ")"
        edges_out.append({"a": a, "b": b, "walk_m": round(L), "steps": round(steps),
                          "minutes": round(max(0.1, L / WALK_M_PER_MIN + steps / STEPS_PER_MIN), 1),
                          "exposure": exposure, "note": note + (" [승강기: 전기 필요]" if power else ""),
                          "needs_power": power, "estimate": est,
                          "path": [[round(x, 1), round(y, 1)] for x, y in pts] if pts else None})

    for v, j in jid.items():
        here = place_at.get(v, [])
        name = (info[here[0]]["name"] + " 출입") if here else "갈림길"
        zone = info[here[0]]["zone"] if here else "길"
        fb = [info[p]["name"] for p in here if p in fallback and p not in reviewed]
        add_node(j, name, "junction", zone, xy[v], "osm", "",
                 [f"{n}: 벽에 닿는 길이 없어 가장 가까운 길 지점으로 근사한 출입" for n in fb])
    for pid in pos:
        n = info[pid]
        est = [POS_EST[src[pid]]] if src[pid] in POS_EST else []
        if pid in fallback and pid not in reviewed:
            est.append("출입 지점을 가장 가까운 길로 근사" if polys.get(pid) else "가장 가까운 길에 붙임")
        add_node(pid, n["name"], n["kind"], n["zone"], pos[pid], src[pid], n["note"], est)
        for v in door_pt[pid]:
            if v in jid:
                add_edge(pid, jid[v], math.dist(pos[pid], xy[v]), exposure="cover" if polys.get(pid) else "partial",
                         note="건물 안 (출입 지점까지)" if polys.get(pid) else "장소에서 가장 가까운 길까지",
                         est=["근사한 출입 지점까지"] if pid in fallback and pid not in reviewed else [])
    for (u, v, *_), g in gedges.items():
        exposure = "partial" if g["foot"] >= 0.6 * g["L"] else "open"
        add_edge(jid[u], jid[v], g["L"], g["steps"], g["stairs"], g["roads"], exposure, pts=g.get("pts"))
    for a, b, note, indoor in EXTRA_EDGES:
        L = 20 if "S-01" in (a, b) else math.dist(pos[a], pos[b]) * 1.25
        add_edge(a, b, L, exposure="cover" if indoor else "partial", note=note)

    # 이어지지 않은 장소 검사
    A = {}
    for e in edges_out:
        A.setdefault(e["a"], set()).add(e["b"])
        A.setdefault(e["b"], set()).add(e["a"])
    seen, stack = set(), ["S-01"]
    while stack:
        u = stack.pop()
        if u not in seen:
            seen.add(u)
            stack.extend(A.get(u, ()))
    lost = [info[p]["name"] for p in pos if p not in seen]

    graph = {
        "version": 3,
        "source": "OpenStreetMap (© OpenStreetMap contributors, ODbL) + 사용자 교정. "
                  "간선은 실제 길(보도·차도·계단), 장소는 가장 가까운 길에 붙는다. x는 동쪽, y는 북쪽 (미터). "
                  "이동 시간과 노출 정도는 추정.",
        "nodes": nodes_out,
        "edges": edges_out,
    }
    with open(os.path.join(ROOT, "data", "campus_graph.json"), "w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False, indent=1)
    with open(os.path.join(ROOT, "tools", "viewer_template.html"), encoding="utf-8") as f:
        html = f.read()
    with open(os.path.join(ROOT, "mockup", "map_viewer.html"), "w", encoding="utf-8") as f:
        f.write(html.replace("/*GRAPH_DATA*/", "window.CAMPUS_GRAPH = " + json.dumps(graph, ensure_ascii=False) + ";\n"
                             + "window.CAMPUS_BG = " + json.dumps(background(box), ensure_ascii=False) + ";"))

    far = {info[p]["name"]: round(min(math.dist(pos[p], q) for q in door[p])) for p in pos
           if not polys.get(p) and min(math.dist(pos[p], q) for q in door[p]) > 50}
    print("출입 지점 수:", {info[p]["name"]: len(door_pt[p]) for p in ("M-03", "M-04", "M-05", "S-01")})
    print("윤곽에 닿는 길이 없어 가장 가까운 길에 붙인 건물:",
          [info[p]["name"] for p in pos if polys.get(p) and len(door[p]) == 1 and poly_dist(door[p][0], polys[p]) > DOOR_R])
    print(f"장소 {len(pos)}, 갈림길 {len(jid)}, 간선 {len(edges_out)} (같은 통로 중복으로 지운 간선 {removed_cycle}, 바깥 고리로 지운 갈림길 {removed_far})")
    print("이어지지 않은 장소:", lost or "없음")
    print("위치나 이름이 추정인 장소:", [f'{info[p]["name"]}({src[p]})' for p in pos if src[p] != "osm"])
    print("길에서 50m 넘게 떨어진 장소:", far or "없음")


if __name__ == "__main__":
    main()
