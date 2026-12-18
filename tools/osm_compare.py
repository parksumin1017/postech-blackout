"""그래프를 실제 지도(OpenStreetMap)와 대조한다.

1차 그래프(안내도 그림 기준)가 실제와 얼마나 어긋났는지 기록용으로 남겨 둔 스크립트다.
입력: data/campus_graph_v1_illustrated.json, ref/osm/buildings.json, ref/osm/ways.json
출력: data/osm_compare.json (대조 결과), 화면에 요약

하는 일
1. 그래프 장소를 실제 건물(이름으로 대응)에 맞춘다.
2. 안내도 그림 좌표 → 실제 좌표 변환식을 맞춰, 대응 건물이 없는 장소(길목 등)의 실제 위치를 추정한다.
   그림 위치와 실제 위치가 크게 어긋나는 장소를 찾는다.
3. 실제 보행 길망(도로, 보도, 계단)에서 연결마다 걷는 거리를 잰다.
4. 실제로는 가까운데 그래프에서는 멀리 돌아가는 장소 쌍을 찾는다 (빠진 연결 후보).
"""
import heapq
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAT0, LON0 = 36.0140, 129.3220
KX, KY = math.cos(math.radians(LAT0)) * 111320, 110540  # 도 → 미터

# 그래프 id → OSM 건물 이름 (여러 개면 중심점 평균)
MATCH = {
    "M-01": ["대학본부 (Administration Building)"],
    "M-02": ["제1공학관"], "M-03": ["무은재기념관"], "M-04": ["제2공학관"], "M-05": ["제4공학관"],
    "M-06": ["학생회관"], "M-07": ["제5공학관"], "M-08": ["제3공학관"], "M-09": ["대강당"],
    "M-10": ["수리과학관"], "M-13": ["LG연구동"], "M-14": ["환경공학동"], "M-16": ["포스코국제관"],
    "D-01": ["지곡회관 (Jigok Community Center)"],
    "D-03": ["기숙사 21동"],
    "D-04": ["대학원생 아파트 1동", "대학원생 아파트 2동", "대학원생 아파트 3동", "대학원생 아파트 4동"],
    "D-06": ["대학체육관"], "D-07": ["POSPLEX"],
    "D-09": ["posville 1", "posville 2", "posville 3", "posville 4", "posville 5", "posville 6"],
    "E-01": ["Pohang Accelerator Lab"], "E-02": ["나노융합기술원"], "E-03": ["생명과학관"],
    "E-05": ["기계실험동"], "E-09": ["화학관"],
    "S-01": ["박태준학술정보관"], "S-02": ["C5"], "S-03": ["지곡연구동"], "S-04": ["생명공학연구센터"],
    "S-05": ["포항금속소재산업진흥원"], "S-06": ["한국로봇융합연구원"], "S-07": ["포스텍 철강대학원"],
    "R-01": ["포항산업과학연구원 관리동"], "R-02": ["포항산업과학연구원 연구1동"],
    "R-03": ["포항산업과학연구원 연구2동"], "R-04": ["포항산업과학연구원 연구3동"],
    "R-05": ["포항산업과학연구원 연구4동"], "R-06": ["포항산업과학연구원 식당"],
}
# 그래프 id "D-02"(기숙사 하나로 뭉친 점)는 실제로 20개 동이라 위치 대조에서 뺀다.
SKIP_FIT = {"D-02"}
# 사람이 걸을 수 없는 도로
NO_WALK = {"trunk", "trunk_link", "motorway", "motorway_link"}


def proj(lat, lon):
    return ((lon - LON0) * KX, (lat - LAT0) * KY)


def load(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return json.load(f)


def fit_affine(src, dst):
    """최소제곱으로 (x, y) → (X, Y) 변환 [a b c; d e f]."""
    import itertools  # noqa: F401  (표준 라이브러리만 사용)
    n = len(src)
    # 정규방정식 직접 풀기 (3x3)
    def solve(target):
        A = [[0.0] * 3 for _ in range(3)]
        bvec = [0.0] * 3
        for (x, y), t in zip(src, target):
            row = (x, y, 1.0)
            for i in range(3):
                bvec[i] += row[i] * t
                for j in range(3):
                    A[i][j] += row[i] * row[j]
        # 가우스 소거
        M = [A[i] + [bvec[i]] for i in range(3)]
        for c in range(3):
            piv = max(range(c, 3), key=lambda r: abs(M[r][c]))
            M[c], M[piv] = M[piv], M[c]
            for r in range(3):
                if r != c:
                    f = M[r][c] / M[c][c]
                    M[r] = [a - f * b for a, b in zip(M[r], M[c])]
        return [M[i][3] / M[i][i] for i in range(3)]
    ax = solve([d[0] for d in dst])
    ay = solve([d[1] for d in dst])
    return lambda x, y: (ax[0] * x + ax[1] * y + ax[2], ay[0] * x + ay[1] * y + ay[2])


def main():
    graph = load("data/campus_graph_v1_illustrated.json")
    bld = load("ref/osm/buildings.json")["elements"]
    ways = load("ref/osm/ways.json")["elements"]

    by_name = {}
    for e in bld:
        nm = e.get("tags", {}).get("name")
        if nm and "center" in e:
            by_name.setdefault(nm, []).append(proj(e["center"]["lat"], e["center"]["lon"]))

    nodes = {n["id"]: n for n in graph["nodes"]}
    real, missing_names = {}, []
    for gid, names in MATCH.items():
        pts = []
        for nm in names:
            if nm in by_name:
                pts.extend(by_name[nm])
            else:
                missing_names.append(nm)
        if pts:
            real[gid] = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))

    fit_ids = [g for g in real if g not in SKIP_FIT]
    f = fit_affine([(nodes[g]["x"], nodes[g]["y"]) for g in fit_ids], [real[g] for g in fit_ids])
    residual = {g: math.dist(f(nodes[g]["x"], nodes[g]["y"]), real[g]) for g in fit_ids}

    pos, source = {}, {}
    for gid, n in nodes.items():
        if gid in real:
            pos[gid], source[gid] = real[gid], "osm"
        else:
            pos[gid], source[gid] = f(n["x"], n["y"]), "estimated"

    # ---- 보행 길망 ----
    vid, vxy, adj = {}, [], []

    def vertex(lat, lon):
        k = (round(lat, 6), round(lon, 6))
        if k not in vid:
            vid[k] = len(vxy)
            vxy.append(proj(lat, lon))
            adj.append([])
        return vid[k]

    for w in ways:
        hw = w["tags"].get("highway")
        if hw in NO_WALK:
            continue
        steps = int(w["tags"].get("step_count", 0) or 0) if hw == "steps" else 0
        name = w["tags"].get("name", "")
        g = w["geometry"]
        for a, b in zip(g, g[1:]):
            u, v = vertex(a["lat"], a["lon"]), vertex(b["lat"], b["lon"])
            d = math.dist(vxy[u], vxy[v])
            info = (hw, name, steps)
            adj[u].append((v, d, info))
            adj[v].append((u, d, info))

    def nearest(p):
        return min(range(len(vxy)), key=lambda i: (vxy[i][0] - p[0]) ** 2 + (vxy[i][1] - p[1]) ** 2)

    snap = {g: nearest(p) for g, p in pos.items()}
    snap_d = {g: math.dist(pos[g], vxy[snap[g]]) for g in pos}

    def dijkstra(src):
        dist, prev = {src: 0.0}, {}
        q = [(0.0, src)]
        while q:
            d, u = heapq.heappop(q)
            if d > dist[u]:
                continue
            for v, w, info in adj[u]:
                nd = d + w
                if nd < dist.get(v, 1e18):
                    dist[v], prev[v] = nd, (u, info)
                    heapq.heappush(q, (nd, v))
        return dist, prev

    trees = {g: dijkstra(snap[g]) for g in pos}

    def walk(a, b):
        dist, prev = trees[a]
        t = snap[b]
        if t not in dist:
            return None, 0, []
        steps, stair_names, v = 0, [], t
        while v in prev:
            u, (hw, name, st) = prev[v]
            if hw == "steps":
                steps += st
                if name and name not in stair_names:
                    stair_names.append(name)
            v = u
        return dist[t] + snap_d[a] + snap_d[b], steps, stair_names

    edges_out = []
    for e in graph["edges"]:
        d, steps, stairs = walk(e["a"], e["b"])
        straight = math.dist(pos[e["a"]], pos[e["b"]])
        edges_out.append({**e, "walk_m": None if d is None else round(d), "straight_m": round(straight),
                          "steps": steps, "stairs": stairs})

    # 빠진 연결 후보: 실제 걷는 거리는 짧은데 그래프에서는 멀리 돌아가는 쌍
    gadj = {g: [] for g in nodes}
    for e in edges_out:
        w = e["walk_m"] if e["walk_m"] is not None else e["straight_m"] * 1.5
        gadj[e["a"]].append((e["b"], w))
        gadj[e["b"]].append((e["a"], w))

    def gdist(src):
        dist = {src: 0.0}
        q = [(0.0, src)]
        while q:
            d, u = heapq.heappop(q)
            if d > dist[u]:
                continue
            for v, w in gadj[u]:
                if d + w < dist.get(v, 1e18):
                    dist[v] = d + w
                    heapq.heappush(q, (d + w, v))
        return dist

    places = [g for g in nodes if nodes[g]["kind"] != "junction"]
    cand = []
    for i, a in enumerate(places):
        gd = gdist(a)
        for b in places[i + 1:]:
            w, _, _ = walk(a, b)
            if w is None or w > 250:
                continue
            if gd.get(b, 1e18) > 2 * w + 80:
                cand.append({"a": a, "b": b, "walk_m": round(w), "graph_m": round(gd.get(b, -1))})
    cand.sort(key=lambda c: c["walk_m"])

    out = {
        "positions": {g: {"x": round(p[0], 1), "y": round(p[1], 1), "source": source[g]} for g, p in pos.items()},
        "residual_m": {g: round(r) for g, r in sorted(residual.items(), key=lambda kv: -kv[1])},
        "snap_m": {g: round(d) for g, d in snap_d.items()},
        "edges": edges_out,
        "missing_edge_candidates": cand,
        "missing_osm_names": missing_names,
    }
    with open(os.path.join(ROOT, "data", "osm_compare.json"), "w", encoding="utf-8") as fo:
        json.dump(out, fo, ensure_ascii=False, indent=1)

    nm = lambda g: nodes[g]["name"]
    print("OSM 이름 못 찾음:", missing_names or "없음")
    print("\n[그림 위치 vs 실제 위치 어긋남 상위 (m)]")
    for g, r in list(out["residual_m"].items())[:12]:
        print(f"  {nm(g)} ({g}): {r}")
    print("\n[연결: 실제 걷는 거리 / 직선 거리 (m), 계단]")
    for e in sorted(edges_out, key=lambda e: -(e["walk_m"] or 9999) / max(e["straight_m"], 1)):
        flag = ""
        if e["walk_m"] is None:
            flag = "  ← 길 없음"
        elif e["walk_m"] > 2.2 * e["straight_m"] + 60:
            flag = "  ← 크게 돌아감"
        print(f"  {nm(e['a'])} — {nm(e['b'])}: {e['walk_m']} / {e['straight_m']}  "
              f"계단 {e['steps']} {','.join(e['stairs'])}{flag}")
    print("\n[빠진 연결 후보: 실제 거리 / 그래프상 거리 (m)]")
    for c in cand:
        print(f"  {nm(c['a'])} — {nm(c['b'])}: {c['walk_m']} / {c['graph_m']}")
    far = {g: d for g, d in snap_d.items() if d > 60}
    print("\n[가장 가까운 길에서 60m 넘게 떨어진 장소]", {nm(g): round(d) for g, d in far.items()} or "없음")


if __name__ == "__main__":
    main()
