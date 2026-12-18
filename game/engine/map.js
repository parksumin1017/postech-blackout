// @ts-check
// 캠퍼스 그래프(OSM)에서 걷는 경로와 시간을 찾는다.

/** @param {any} graph */
export function makeMap(graph) {
  /** @type {Map<string, {to:string, e:any}[]>} */
  const adj = new Map();
  const names = new Map();
  for (const n of graph.nodes) { adj.set(n.id, []); names.set(n.id, n.name); }
  for (const e of graph.edges) {
    adj.get(e.a)?.push({ to: e.b, e });
    adj.get(e.b)?.push({ to: e.a, e });
  }
  /**
   * @param {string} from @param {string} to
   * @param {{power?:boolean}} [opt]
   * @returns {{minutes:number, edges:any[]}|null}
   */
  const memo = new Map();
  function route(from, to, opt = {}) {
    const key = `${from}|${to}|${!!opt.power}`;
    if (!memo.has(key)) memo.set(key, search(from, to, opt));
    return memo.get(key);
  }
  /** @param {string} from @param {string} to @param {{power?:boolean}} opt */
  function search(from, to, opt) {
    const dist = new Map([[from, 0]]);
    const prev = new Map();
    const done = new Set();
    while (true) {
      let u = null, best = Infinity;
      for (const [k, d] of dist) if (!done.has(k) && d < best) { best = d; u = k; }
      if (u === null) return null;
      if (u === to) break;
      done.add(u);
      for (const { to: v, e } of adj.get(u) || []) {
        if (e.needs_power && !opt.power) continue;
        const nd = best + e.minutes;
        if (nd < (dist.get(v) ?? Infinity)) { dist.set(v, nd); prev.set(v, { u, e }); }
      }
    }
    const edges = [];
    for (let v = to; v !== from; v = prev.get(v).u) edges.unshift(prev.get(v).e);
    return { minutes: dist.get(to) || 0, edges };
  }
  return { route, name: (/** @type {string} */ id) => names.get(id) || id };
}
