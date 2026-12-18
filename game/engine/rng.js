// @ts-check
// 판 상태 안에 씨앗을 두는 난수. 저장하면 같은 흐름이 이어진다.

/** @param {{rng:number}} S */
export function rand(S) {
  let t = (S.rng = (S.rng + 0x6d2b79f5) | 0);
  t = Math.imul(t ^ (t >>> 15), t | 1);
  t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}
/** @param {{rng:number}} S @param {number} a @param {number} b */
export const randInt = (S, a, b) => a + Math.floor(rand(S) * (b - a + 1));
/** @param {{rng:number}} S @param {number} a @param {number} b */
export const randRange = (S, a, b) => a + rand(S) * (b - a);
/** 범위 [a,b] 또는 수 하나 @param {{rng:number}} S @param {any} v */
export function rollRange(S, v) {
  if (Array.isArray(v)) {
    const [a, b] = v;
    if (Number.isInteger(a) && Number.isInteger(b)) return randInt(S, a, b);
    return Math.round(randRange(S, a, b) * 10) / 10;
  }
  return v;
}
/** @template T @param {{rng:number}} S @param {T[]} arr @param {(x:T)=>number} w @returns {T|undefined} */
export function pickWeighted(S, arr, w) {
  const tot = arr.reduce((s, x) => s + Math.max(0, w(x)), 0);
  if (tot <= 0) return undefined;
  let r = rand(S) * tot;
  for (const x of arr) { r -= Math.max(0, w(x)); if (r < 0) return x; }
  return arr[arr.length - 1];
}
