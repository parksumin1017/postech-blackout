// @ts-check
// 게임이 읽는 데이터 파일 목록. 브라우저와 Node가 같은 목록을 쓴다.
export const FILES = {
  registry: 'data/registry.json', items: 'data/items.json', traits: 'data/traits.json',
  loot: 'data/loot_tables.json', world: 'data/world_init.json', graph: 'data/campus_graph.json',
  places: 'data/places.json', actions: 'data/actions.json',
  city: 'data/events/city.json', proto: 'data/events/prototype.json', labgate: 'data/events/lab_gate.json',
};
/** @param {(path:string)=>Promise<any>} read JSON을 읽는 함수 */
export async function loadData(read) {
  /** @type {any} */
  const D = {};
  for (const [k, p] of Object.entries(FILES)) D[k] = await read(p);
  D.events = [...D.city.사건, ...D.proto.사건, ...D.labgate.사건];
  return D;
}
