"""캠퍼스 연결 지도 생성기.

아래 NODES와 EDGES를 고친 뒤 이 스크립트를 다시 실행하면
data/campus_graph.json (게임 데이터)과 mockup/map_viewer.html (확인용 화면)이 새로 만들어진다.

좌표는 ref/campus_map_2023.jpg (가로 1400px) 위의 픽셀 위치다.
이동 시간은 그림 위 거리로 계산한 추정치다 (PX_PER_MIN).
"""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# 그림 가로 1400px을 캠퍼스 긴 축 약 2km, 도보 분당 약 80m로 잡은 추정치.
PX_PER_MIN = 55

# id: (이름, 종류, x, y, 구역)
# 종류: building 건물 / outdoor 야외 장소 / junction 길목 / exit 캠퍼스 밖으로 나가는 길
NODES = {
    # 교사지역
    "M-01": ("대학본부", "building", 390, 593, "교사지역"),
    "M-02": ("제1공학관", "building", 441, 560, "교사지역"),
    "M-03": ("무은재기념관", "building", 493, 531, "교사지역"),
    "M-04": ("제2공학관", "building", 530, 497, "교사지역"),
    "M-05": ("제4공학관", "building", 562, 457, "교사지역"),
    "M-06": ("학생회관", "building", 533, 408, "교사지역"),
    "M-07": ("제5공학관", "building", 464, 426, "교사지역"),
    "M-08": ("제3공학관", "building", 430, 455, "교사지역"),
    "M-09": ("대강당", "building", 397, 484, "교사지역"),
    "M-10": ("수리과학관", "building", 359, 526, "교사지역"),
    "M-11": ("노벨동산", "outdoor", 236, 585, "교사지역"),
    "M-12": ("정보통신연구소", "building", 265, 497, "교사지역"),
    "M-13": ("LG연구동", "building", 326, 415, "교사지역"),
    "M-14": ("환경공학동", "building", 392, 339, "교사지역"),
    "M-15": ("운동장", "outdoor", 569, 328, "교사지역"),
    "M-16": ("POSCO 국제관", "building", 673, 386, "교사지역"),
    "M-17": ("설립이사장 동상", "outdoor", 257, 595, "교사지역"),
    # 기숙사 및 생활지역
    "D-01": ("지곡회관", "building", 909, 455, "생활지역"),
    "D-02": ("기숙사", "building", 854, 422, "생활지역"),
    "D-03": ("기숙대학(RC)", "building", 923, 342, "생활지역"),
    "D-04": ("대학원아파트", "building", 1048, 313, "생활지역"),
    "D-05": ("교수아파트", "building", 1282, 411, "생활지역"),
    "D-06": ("체육관", "building", 1112, 431, "생활지역"),
    "D-07": ("포스플렉스", "building", 1166, 513, "생활지역"),
    "D-08": ("테니스·풋살장", "outdoor", 1047, 538, "생활지역"),
    "D-09": ("연구원숙소(포스빌)", "building", 1010, 636, "생활지역"),
    "D-10": ("통나무집", "building", 1063, 497, "생활지역"),
    # 실험동지역
    "E-01": ("포항가속기연구소", "building", 1190, 132, "실험동지역"),
    "E-02": ("나노융합기술원", "building", 1199, 225, "실험동지역"),
    "E-03": ("생명과학관", "building", 1141, 277, "실험동지역"),
    "E-05": ("기계실험동", "building", 1203, 281, "실험동지역"),
    "E-07": ("화공실험동", "building", 1181, 352, "실험동지역"),
    "E-09": ("화학관", "building", 1112, 348, "실험동지역"),
    "E-10": ("POSCO/RIST 연구동", "building", 1079, 252, "실험동지역"),
    # 도서관 및 연구소지역
    "S-01": ("청암학술정보관", "building", 666, 725, "연구소지역"),
    "S-02": ("C5 (체인지업그라운드)", "building", 530, 625, "교사지역"),
    "S-03": ("지곡연구동", "building", 700, 830, "연구소지역"),
    "S-04": ("생명공학연구센터", "building", 555, 818, "연구소지역"),
    "S-05": ("포항금속소재산업진흥원", "building", 595, 921, "연구소지역"),
    "S-06": ("한국로봇융합연구원", "building", 423, 906, "연구소지역"),
    "S-07": ("철강대학원", "building", 475, 974, "연구소지역"),
    # RIST
    "R-01": ("RIST 행정관", "building", 332, 645, "RIST"),
    "R-02": ("RIST 연구1동", "building", 299, 682, "RIST"),
    "R-03": ("RIST 연구2동", "building", 265, 725, "RIST"),
    "R-04": ("RIST 연구3동", "building", 227, 770, "RIST"),
    "R-05": ("RIST 연구4동", "building", 159, 607, "RIST"),
    "R-06": ("RIST 카페테리아", "building", 96, 702, "RIST"),
    # 길목 (안내도 그림에서 읽은 위치, 이름은 임시)
    "J-gate": ("정문", "junction", 150, 950, "길목"),
    "J-west-s": ("서쪽 외곽도로 남쪽", "junction", 110, 790, "길목"),
    "J-west-n": ("서쪽 외곽도로 북쪽", "junction", 240, 450, "길목"),
    "J-north": ("교사지역 북쪽 도로", "junction", 470, 330, "길목"),
    "J-hq": ("본부 앞", "junction", 350, 615, "길목"),
    "J-core": ("공학관 안마당", "junction", 465, 500, "길목"),
    "J-mueunjae": ("무은재길 동쪽 끝", "junction", 590, 585, "길목"),
    "J-field-n": ("폭풍의언덕 북쪽 가로수길", "junction", 690, 425, "길목"),
    "J-lawn": ("폭풍의언덕", "outdoor", 700, 510, "길목"),
    "J-field-s": ("폭풍의언덕 남쪽 곡선길", "junction", 700, 610, "길목"),
    "J-lib-5f": ("도서관 5층 쪽 길", "junction", 560, 700, "길목"),
    "J-lib-1f": ("도서관 1층 쪽 길", "junction", 700, 765, "길목"),
    "J-pond": ("연못 로터리", "junction", 860, 475, "길목"),
    "J-dorm-hill": ("기숙사 언덕길", "junction", 975, 385, "길목"),
    "J-east-gate": ("동문 앞", "junction", 990, 610, "길목"),
    "J-accel": ("가속기로", "junction", 1090, 465, "길목"),
    "J-east": ("실험동 입구", "junction", 1120, 300, "길목"),
    "J-blvd-w": ("지곡대로 서쪽", "junction", 520, 905, "길목"),
    "J-blvd-m": ("지곡대로 가운데", "junction", 735, 790, "길목"),
    "J-blvd-e": ("지곡대로 동쪽", "junction", 880, 705, "길목"),
    # 캠퍼스 밖으로 나가는 길 (봉쇄선)
    "X-gate": ("정문 밖", "exit", 130, 1040, "밖"),
    "X-south": ("지곡대로 남서쪽 밖", "exit", 330, 1060, "밖"),
    "X-east": ("동문 밖", "exit", 1050, 700, "밖"),
}

# (a, b, 노출, 메모[, 이동 시간(분)])  시간을 적으면 그림 위 거리 대신 그 값을 쓴다.
# 노출: open 탁 트임 / partial 일부 가려짐 / cover 건물 사이라 잘 안 보임
EDGES = [
    # 외곽과 정문
    ("J-gate", "X-gate", "open", "정문"),
    ("J-gate", "J-west-s", "open", "서쪽 외곽도로"),
    ("J-west-s", "J-west-n", "partial", "서쪽 외곽도로 (익양로·영성로 일대)"),
    ("J-west-n", "J-north", "partial", "교사지역 북쪽을 도는 길"),
    ("J-west-s", "R-06", "partial", ""),
    ("J-west-s", "R-04", "partial", ""),
    ("J-west-n", "R-05", "partial", ""),
    ("J-west-n", "M-12", "cover", ""),
    ("J-west-n", "M-13", "cover", ""),
    ("J-west-n", "J-hq", "partial", "노벨동산길"),
    # RIST
    ("R-01", "R-02", "cover", ""),
    ("R-02", "R-03", "cover", ""),
    ("R-03", "R-04", "cover", ""),
    ("R-01", "J-hq", "partial", ""),
    ("R-05", "M-11", "partial", ""),
    # 본부 앞
    ("J-hq", "M-01", "partial", ""),
    ("J-hq", "M-17", "open", ""),
    ("J-hq", "M-11", "open", ""),
    ("J-hq", "M-10", "partial", ""),
    ("J-hq", "J-lib-5f", "partial", "본부길에서 청암로로"),
    # 공학관 군집
    ("J-core", "M-02", "cover", ""),
    ("J-core", "M-03", "cover", ""),
    ("J-core", "M-04", "cover", ""),
    ("J-core", "M-05", "cover", ""),
    ("J-core", "M-07", "cover", ""),
    ("J-core", "M-08", "cover", ""),
    ("J-core", "M-09", "cover", ""),
    ("J-core", "M-10", "cover", ""),
    ("J-core", "M-06", "cover", ""),
    ("J-core", "M-13", "cover", ""),
    ("J-core", "J-hq", "partial", ""),
    ("J-core", "J-mueunjae", "partial", "무은재길"),
    ("J-north", "M-14", "partial", ""),
    ("J-north", "M-15", "open", ""),
    ("J-north", "M-06", "partial", ""),
    ("J-north", "M-07", "partial", ""),
    # 폭풍의언덕 일대
    ("M-15", "J-field-n", "open", ""),
    ("M-06", "J-field-n", "partial", ""),
    ("M-16", "J-field-n", "partial", ""),
    ("M-05", "J-mueunjae", "partial", ""),
    ("J-mueunjae", "J-field-s", "partial", ""),
    ("J-mueunjae", "J-lib-5f", "partial", ""),
    ("J-field-n", "J-lawn", "open", "폭풍의언덕 가로지르기"),
    ("J-lawn", "J-field-s", "open", "폭풍의언덕 가로지르기"),
    ("J-field-n", "J-pond", "partial", "가로수길"),
    ("J-field-s", "J-pond", "partial", ""),
    ("J-field-s", "J-lib-5f", "partial", ""),
    ("J-field-s", "J-east-gate", "partial", "폭풍의언덕 남쪽 곡선길"),
    # 생활지역
    ("J-pond", "D-01", "open", ""),
    ("J-pond", "D-02", "open", ""),
    ("J-pond", "J-dorm-hill", "partial", ""),
    ("J-pond", "J-east-gate", "partial", "테니스장 옆"),
    ("J-dorm-hill", "D-02", "partial", ""),
    ("J-dorm-hill", "D-03", "partial", ""),
    ("J-dorm-hill", "D-04", "partial", ""),
    ("J-dorm-hill", "J-accel", "partial", ""),
    ("J-east-gate", "D-08", "open", ""),
    ("J-east-gate", "D-09", "partial", ""),
    ("J-east-gate", "D-10", "partial", ""),
    ("J-east-gate", "X-east", "open", "동문"),
    ("J-east-gate", "J-accel", "partial", "가속기로 아래쪽"),
    ("J-east-gate", "J-blvd-e", "open", ""),
    ("D-08", "D-10", "open", ""),
    ("J-accel", "D-06", "partial", ""),
    ("J-accel", "D-07", "partial", ""),
    ("J-accel", "D-10", "partial", ""),
    ("J-accel", "D-05", "open", "길 건너편"),
    ("J-accel", "J-east", "partial", "가속기로"),
    ("D-06", "D-07", "partial", ""),
    # 실험동
    ("J-east", "E-03", "cover", ""),
    ("J-east", "E-05", "cover", ""),
    ("J-east", "E-07", "cover", ""),
    ("J-east", "E-09", "cover", ""),
    ("J-east", "E-10", "partial", ""),
    ("J-east", "E-02", "partial", ""),
    ("J-east", "D-04", "partial", ""),
    ("E-02", "E-01", "open", "가속기연구소는 조금 떨어져 있음"),
    ("E-03", "E-05", "cover", ""),
    ("E-07", "E-09", "cover", ""),
    # 도서관과 연구소지역
    ("J-lib-5f", "S-01", "partial", "5층 입구", 1),
    ("M-03", "S-02", "cover", "무은재기념관과 C5는 바로 붙어 있음", 1),
    ("S-02", "J-lib-5f", "partial", "C5에서 도서관 5층 쪽으로", 1),
    ("J-lib-1f", "S-01", "partial", "1층 입구"),
    ("J-lib-5f", "S-04", "open", "108계단"),
    ("J-lib-5f", "J-lib-1f", "partial", "도서관 옆 비탈길 (추정)"),
    ("J-lib-1f", "J-blvd-m", "partial", ""),
    ("J-blvd-m", "S-03", "partial", ""),
    ("J-blvd-m", "J-blvd-w", "open", "지곡대로"),
    ("J-blvd-m", "J-blvd-e", "open", "지곡대로"),
    ("J-blvd-w", "S-04", "partial", ""),
    ("J-blvd-w", "S-05", "partial", ""),
    ("J-blvd-w", "S-06", "partial", ""),
    ("J-blvd-w", "S-07", "partial", ""),
    ("J-blvd-w", "X-south", "open", "지곡대로 남서쪽 끝"),
]


def build():
    ids = set(NODES)
    for a, b, *_ in EDGES:
        assert a in ids and b in ids, (a, b)
    nodes = [
        {"id": k, "name": n, "kind": kind, "x": x, "y": y, "zone": z}
        for k, (n, kind, x, y, z) in NODES.items()
    ]
    edges = []
    for a, b, exposure, note, *fixed in EDGES:
        (_, _, ax, ay, _), (_, _, bx, by, _) = NODES[a], NODES[b]
        minutes = fixed[0] if fixed else max(1, round(math.hypot(ax - bx, ay - by) / PX_PER_MIN))
        edges.append({"a": a, "b": b, "minutes": minutes, "exposure": exposure, "note": note})

    # 고립된 노드 검사
    deg = {k: 0 for k in NODES}
    for e in edges:
        deg[e["a"]] += 1
        deg[e["b"]] += 1
    lonely = [k for k, d in deg.items() if d == 0]

    # 모든 노드가 하나로 이어져 있는지 검사
    adj = {k: [] for k in NODES}
    for e in edges:
        adj[e["a"]].append(e["b"])
        adj[e["b"]].append(e["a"])
    seen, stack = set(), ["J-gate"]
    while stack:
        n = stack.pop()
        if n not in seen:
            seen.add(n)
            stack.extend(adj[n])
    unreachable = sorted(set(NODES) - seen)

    graph = {
        "source": "POSTECH Campus Map 2023-06 (공개 안내도). 연결과 시간은 추정.",
        "image": "ref/campus_map_2023.jpg",
        "px_per_min": PX_PER_MIN,
        "nodes": nodes,
        "edges": edges,
    }
    data = os.path.join(ROOT, "data")
    with open(os.path.join(data, "campus_graph.json"), "w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False, indent=1)
    # 확인용 화면: 템플릿에 데이터를 직접 넣어 파일 하나로 열리게 한다.
    with open(os.path.join(ROOT, "tools", "viewer_template.html"), encoding="utf-8") as f:
        html = f.read()
    js = "window.CAMPUS_GRAPH = " + json.dumps(graph, ensure_ascii=False) + ";"
    with open(os.path.join(ROOT, "mockup", "map_viewer.html"), "w", encoding="utf-8") as f:
        f.write(html.replace("/*GRAPH_DATA*/", js))
    print(f"nodes {len(nodes)}, edges {len(edges)}")
    print("isolated:", lonely or "none")
    print("unreachable from 정문:", unreachable or "none")


if __name__ == "__main__":
    build()
