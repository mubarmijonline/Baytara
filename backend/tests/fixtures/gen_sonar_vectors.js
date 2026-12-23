// Regenerate: node backend/tests/fixtures/gen_sonar_vectors.js docs/reference/Baytara_sonar_v7_2.html backend/tests/fixtures/sonar_vectors.json
// Runs the client's original calculator script against a stub DOM and records what it
// computed: the age per measurement and the averaged age, both read from the case it saves
// to localStorage.
const fs = require('fs');
const html = fs.readFileSync(process.argv[2], 'utf8');
const script = html.split('<script>')[1].split('</script>')[0];
const fields = {};
const el = (id) => fields[id] || (fields[id] = { id, value: '', textContent: '', innerHTML: '', style: {} });
const store = {};
global.document = { getElementById: el, createElement: () => ({}), body: { appendChild() {}, removeChild() {} } };
global.localStorage = {
  getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: (k) => { delete store[k]; },
};
global.window = {};
global.alert = (m) => { throw new Error(m); };
new Function(script)();
const ids = { vesicle: 'bt-vesicle', eye_orbit: 'bt-eyeOrbit', crl: 'bt-crl', bpd: 'bt-bpd', hl: 'bt-hl', trunk: 'bt-trunk', placentome: 'bt-placentome' };
const values = [0.5, 1, 2.5, 3, 7.5, 10, 12.3, 18, 24, 25, 27.5, 28, 29, 30, 33, 40, 55, 80, 120, 250];
const out = [];
// What each species measures in the source (V7.2): the rest are hidden and ignored there.
const SMALL = ['canine_small', 'canine_large', 'feline'];
const uses = (species, m) => !(['equine', 'camelid'].includes(species) && m === 'placentome')
  && !(SMALL.includes(species) && ['eye_orbit', 'hl', 'placentome'].includes(m));
function run(species, measures) {
  Object.values(ids).forEach((x) => { el(x).value = ''; });
  el('bt-species').value = species;
  el('bt-animalId').value = 'x';
  Object.entries(measures).forEach(([m, v]) => { el(ids[m]).value = String(v); });
  Object.keys(store).forEach((k) => delete store[k]);
  window.BaytaraUS.calculateAndSave();
  const saved = JSON.parse(Object.values(store)[0])[0];
  out.push({ species, measures, ages: saved.details.map((d) => d.age), age: saved.averageAge });
}
for (const species of ['bovine', 'buffalo', 'equine', 'camelid', 'ovine', 'caprine', ...SMALL]) {
  const used = Object.keys(ids).filter((m) => uses(species, m));
  for (const m of used) for (const v of values) run(species, { [m]: v });
  // all measures together, to check the averaging
  for (const v of [3, 9.5, 21, 44]) run(species, Object.fromEntries(used.map((m) => [m, v])));
}
fs.writeFileSync(process.argv[3], JSON.stringify(out, null, 1));
console.log(out.length, 'vectors');
