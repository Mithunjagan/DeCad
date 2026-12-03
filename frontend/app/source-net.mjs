// Convert working geometry to the original page without assuming image scale.
const metadataList = items => Array.isArray(items) ? items.filter(Boolean) : [];
const pinKey = (ref, pin) => JSON.stringify([ref, String(pin)]);
const validPoint = point => point.every(value => Number.isFinite(value) && value >= 0 && value <= 100);
const boxArray = box => Array.isArray(box) && box.length === 4 && box.every(Number.isFinite) &&
  box[0] < box[2] && box[1] < box[3];

export function pageGeometry(circuit, page) {
  const root = circuit.image_metadata || {};
  const entry = metadataList(root.pages).find(item => item.page === page);
  if (root.pages && !entry) return null;
  const meta = entry?.metadata || root;
  const size = meta.source_size || [meta.width, meta.height];
  const matrix = meta.source_affine || [[1, 0, 0], [0, 1, 0]];
  if (!Array.isArray(size) || size.length !== 2 || !size.every(v => Number.isFinite(v) && v > 0) ||
      !Array.isArray(matrix) || matrix.length !== 2 ||
      matrix.some(row => !Array.isArray(row) || row.length !== 3 || !row.every(Number.isFinite))) return null;
  const [[a, b, c], [d, e, f]] = matrix;
  const det = a * e - b * d;
  if (!Number.isFinite(det) || Math.abs(det) < 1e-12) return null;
  const point = ([x, y]) => [
    ((e * (x - c) - b * (y - f)) / det) / size[0] * 100,
    ((-d * (x - c) + a * (y - f)) / det) / size[1] * 100,
  ];
  const toWorking = ([x,y]) => {
    const sx=x*size[0]/100, sy=y*size[1]/100;
    return [a*sx+b*sy+c,d*sx+e*sy+f];
  };
  const box = bounds => {
    if (!boxArray(bounds)) return null;
    const [left, top, right, bottom] = bounds;
    const corners = [[left, top], [left, bottom], [right, top], [right, bottom]].map(point);
    const xs = corners.map(at => at[0]), ys = corners.map(at => at[1]);
    const clipped = [Math.max(0, Math.min(...xs)), Math.max(0, Math.min(...ys)),
                     Math.min(100, Math.max(...xs)), Math.min(100, Math.max(...ys))];
    return boxArray(clipped) ? clipped : null;
  };
  return {meta, point, toWorking, box, refOnPage: ref => entry?.references?.[ref] || ref};
}

export function netGeometry(circuit, net, page = 1) {
  return tracedNetGeometry(circuit, net ? [net] : [], page);
}

export function tracedNetGeometry(circuit, nets, page = 1) {
  const geometry = pageGeometry(circuit, page);
  const wanted = new Set(nets.filter(net => !net.metadata?.evidence_stale)
    .flatMap(net => net.nodes.map(pin => pinKey(pin.ref, pin.pin))));
  if (!geometry || !wanted.size) return {pins: [], segments: []};
  const {meta, point, refOnPage} = geometry;
  const roots = new Set(), pins = [];
  for (const anchor of metadataList(meta.pin_anchors)) {
    const ref = refOnPage(anchor.ref);
    if (!wanted.has(pinKey(ref, anchor.pin))) continue;
    const at = point([anchor.x, anchor.y]);
    if (!validPoint(at)) continue;
    pins.push({ref, pin: String(anchor.pin), at});
    if (anchor.physical_net != null) roots.add(anchor.physical_net);
  }
  const segments = (metadataList(meta.wires))
    .filter(w => !w.bus && w.traced_physical_net != null && roots.has(w.traced_physical_net) &&
      Array.isArray(w.p0) && w.p0.length === 2 && Array.isArray(w.p1) && w.p1.length === 2)
    .map(w => ({id: w.id, a: point(w.p0), b: point(w.p1)}))
    .filter(w => validPoint(w.a) && validPoint(w.b));
  return {pins, segments};
}

export function componentGeometry(circuit, page = 1) {
  const geometry = pageGeometry(circuit, page);
  if (!geometry) return [];
  const {meta, point, box, refOnPage} = geometry;
  const components = new Map(circuit.components.map(component => [component.ref, component]));
  const bodies = new Map(), pins = new Map(), occupied = new Set();
  const addBody = (ref, bounds) => {
    if (!components.has(ref) || !bounds) return;
    const key = bounds.join(',');
    if (!bodies.has(ref)) bodies.set(ref, new Map());
    bodies.get(ref).set(key, bounds);
    occupied.add(key);
  };
  const addPin = (ref, pin, data) => {
    if (!components.has(ref)) return;
    if (!pins.has(ref)) pins.set(ref, new Map());
    const entries = pins.get(ref), id = String(pin);
    entries.set(id, {...entries.get(id), pin: id, ...data});
  };

  for (const {ref, pin} of circuit.physical_pins || []) addPin(ref, pin);
  circuit.nets.forEach((net, index) => {
    for (const {ref, pin} of net.nodes) addPin(ref, pin, {net, index});
  });
  for (const anchor of metadataList(meta.pin_anchors)) {
    const ref = refOnPage(anchor.ref), at = point([anchor.x, anchor.y]);
    addBody(ref, box(anchor.body));
    if (validPoint(at)) addPin(ref, anchor.pin, {at});
  }
  for (const {ref, body} of metadataList(meta.passive_bodies)) addBody(refOnPage(ref), box(body));
  for (const {ref,bounds,page:sourcePage} of metadataList(circuit.image_metadata?.manual_bodies)) {
    if (sourcePage===page && boxArray(bounds)) addBody(ref,bounds);
  }
  for (const {ref,pin,at,page:sourcePage} of metadataList(circuit.image_metadata?.manual_anchors)) {
    if (sourcePage===page && validPoint(at)) addPin(ref,pin,{at});
  }

  // Anonymous boxes are usable only when one positioned, unassigned component
  // lies inside the box. Overlapping matches cannot identify a reference.
  const matched = new Map();
  for (const raw of metadataList(meta.component_bodies)) {
    const bounds = box(raw);
    if (!bounds || occupied.has(bounds.join(','))) continue;
    const [left, top, right, bottom] = bounds;
    const owners = [...components.values()].filter(({x, y}) =>
      Number.isFinite(x) && Number.isFinite(y) &&
      x * 100 >= left && x * 100 <= right && y * 100 >= top && y * 100 <= bottom);
    if (owners.length !== 1 || bodies.has(owners[0].ref)) continue;
    const {ref} = owners[0];
    if (!matched.has(ref)) matched.set(ref, new Map());
    matched.get(ref).set(bounds.join(','), bounds);
  }
  for (const [ref, boxes] of matched) {
    if (boxes.size === 1) addBody(ref, boxes.values().next().value);
  }

  return [...bodies].flatMap(([ref, boxes]) => {
    const observed = [...(pins.get(ref)?.values() || [])].sort((a, b) => a.pin.localeCompare(b.pin, undefined, {numeric: true}));
    return [...boxes].map(([key, bounds]) => ({id: ref + ':' + key, component: components.get(ref), bounds, pins: observed}));
  });
}
