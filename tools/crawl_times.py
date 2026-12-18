"""포항공대신문(times.postech.ac.kr) 기사 수집.

전체기사 목록을 최신부터 넘기며 SINCE 이후 기사를 모으고, 본문까지 받아 jsonl로 저장한다.
이미 받은 기사(idxno)는 건너뛴다. 게임 자료 조사용.

    python tools/crawl_times.py [SINCE=2022-01-01]
"""
import json, os, re, sys, time, html
import urllib.request

BASE = "https://times.postech.ac.kr"
UA = "Mozilla/5.0 (campus-research-script)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "ref", "news", "postech_times.jsonl")
SINCE = sys.argv[1] if len(sys.argv) > 1 else "2022-01-01"


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", errors="ignore")
        except Exception as e:
            time.sleep(2 + 3 * i)
    raise RuntimeError(url)


def strip(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S)
    s = re.sub(r"<br\s*/?>|</p>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def list_page(n):
    t = get(f"{BASE}/news/articleList.html?view_type=sm&page={n}")
    out = []
    for blk in re.findall(r'<div class="list-block">(.*?)<!--// group -->', t, flags=re.S):
        m = re.search(r'idxno=(\d+)".*?<strong>(.*?)</strong>', blk, flags=re.S)
        d = re.search(r'<div class="list-dated">(.*?)</div>', blk, flags=re.S)
        if not m or not d:
            continue
        parts = [p.strip() for p in strip(d.group(1)).split("|")]
        out.append({"idx": int(m.group(1)), "title": strip(m.group(2)),
                    "section": parts[0] if len(parts) > 2 else "", "date": parts[-1][:10]})
    return out


def body(idx):
    t = get(f"{BASE}/news/articleView.html?idxno={idx}")
    m = re.search(r'id="article-view-content-div"[^>]*>(.*?)</article>', t, flags=re.S)
    return strip(m.group(1)) if m else ""


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    have = set()
    if os.path.exists(OUT):
        for line in open(OUT, encoding="utf-8"):
            have.add(json.loads(line)["idx"])
    n, done, stop = 1, 0, False
    with open(OUT, "a", encoding="utf-8") as f:
        while not stop:
            items = list_page(n)
            if not items:
                break
            for it in items:
                if it["date"] < SINCE:
                    stop = True
                    break
                if it["idx"] in have:
                    continue
                it["body"] = body(it["idx"])
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
                f.flush()
                have.add(it["idx"])
                done += 1
                time.sleep(0.4)
            print(f"page {n}: last {items[-1]['date']}, saved {done}", flush=True)
            n += 1
            time.sleep(0.5)
    print("done", done)


if __name__ == "__main__":
    main()
