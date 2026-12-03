import {componentGeometry, pageGeometry} from './source-net.mjs';
import {nearWireFlags, netLabelKey, sheetNetLabel} from './wiring-review.mjs';

const passiveSymbol = /^Device:(?:R(?:_Small|_US|_Small_US)?|C(?:_Small|_Polarized(?:_Small)?)?|D(?:_Small|_Schottky|_Zener)?|LED(?:_Small)?)$/i;
const passiveRef = /^[RCD]\d+$/i;
const isIC = c => /^U[A-Z0-9_]*\d+$/i.test(c.ref) || /^(?:74\w+|4\d{3}[A-Z]*)$/i.test(c.value);
const center = ([x0, y0, x1, y1]) => [(x0 + x1) / 2, (y0 + y1) / 2];
const area = ([x0, y0, x1, y1]) => (x1 - x0) * (y1 - y0);
const inside = ([x, y], [x0, y0, x1, y1]) => x > x0 && x < x1 && y > y0 && y < y1;
const overlap = (a, b) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) *
  Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));

export function reviewFlags(circuit, geometry, page, packageLimits = {}) {
  const flags = [], seen = new Set();
  const add = (kind, item, text) => {
    const id = JSON.stringify([kind, item.ref, item.pin, item.net, text, ...(item.sourcePair ? [page, item.sourcePair] : [])]);
    if (seen.has(id) || circuit.image_metadata?.accepted_review_flags?.includes(id)) return;
    seen.add(id);
    flags.push({id, kind, ...item, text});
  };
  const pageData = pageGeometry(circuit, page);
  const pages = circuit.image_metadata?.pages;
  const parts = new Map(geometry.parts.map(p => [p.ref, p.at]));
  const anchors = new Map(geometry.pins.map(p => [JSON.stringify([p.ref, p.pin]), p.at]));
  const knownOnPage = new Set(Object.values(pages?.find(p => p.page === page)?.references || {}));
  const anchorsByRef = new Set(geometry.pins.map(p => p.ref));
  const bodies = componentGeometry(circuit, page);
  const nearBody = new Map();
  for (const {component,bounds} of bodies) {
    const {ref}=component;
    nearBody.set(ref, [...(nearBody.get(ref) || []), bounds]);
    if (!parts.has(ref)) parts.set(ref, center(bounds));
  }
  const belongsHere = ref => !pages || anchorsByRef.has(ref) || knownOnPage.has(ref) || nearBody.has(ref);
  const pins = new Map();
  const addPin = ({ref, pin}, net) => {
    if (!pins.has(ref)) pins.set(ref, new Map());
    const number = String(pin), entries = pins.get(ref);
    if (net !== undefined || !entries.has(number)) entries.set(number, net);
  };
  for (const pin of circuit.physical_pins || []) addPin(pin);
  for (const pin of geometry.pins) addPin(pin);
  for (const net of circuit.nets) for (const pin of net.nodes) addPin(pin, net.name);

  for (const component of circuit.components) {
    const {ref, library, footprint, value} = component;
    if (!belongsHere(ref)) continue;
    const observed = pins.get(ref) || new Map();
    const simple = passiveSymbol.test(library || '') ||
      (!library && passiveRef.test(ref) && !/(?:ARRAY|NETWORK)/i.test(value));
    for (const [pin, net] of observed) {
      if (simple && !['1', '2'].includes(pin)) add('passive-pin',
        {ref, pin, net, at: anchors.get(JSON.stringify([ref, pin])) || parts.get(ref)},
        `${ref} has pin ${pin}. This two-terminal part uses pins 1 and 2.`);
    }
    const footprintCount = /(?:^|:)(?:DIP|SOIC|SSOP|TSSOP|QFN|LQFP|TQFP|PLCC|BGA)-(\d+)(?=[_-]|$)/i.exec(footprint || '');
    const capacity = footprintCount ? Number(footprintCount[1]) :
      packageLimits[(library || '').toUpperCase()] ?? packageLimits[value.trim().toUpperCase()];
    if (capacity > 0 && observed.size >= capacity + Math.max(2, Math.ceil(capacity * .15))) {
      add('package-pins', {ref, at: parts.get(ref)},
        `${ref} owns ${observed.size} distinct pins. Its package allows at most ${capacity}; check for merged parts.`);
    }
  }

  for (const host of bodies.filter(body => isIC(body.component))) {
    const owner = host.component.ref;
    for (const [ref, at] of parts) {
      if (ref === owner || !belongsHere(ref)) continue;
      const boxes = nearBody.get(ref) || [];
      if (!boxes.some(box => overlap(box, host.bounds) / Math.min(area(box), area(host.bounds)) >= .5) &&
          !inside(at, host.bounds)) continue;
      // When two complete IC boxes coincide, flag the weaker claim only.
      if (boxes.some(box => overlap(box, host.bounds) / Math.max(area(box), area(host.bounds)) >= .9) &&
          isIC(circuit.components.find(c => c.ref === ref))) {
        const size = pins.get(ref)?.size || 0, ownerSize = pins.get(owner)?.size || 0;
        if (size > ownerSize || (size === ownerSize && ref < owner)) continue;
      }
      add('overlap', {ref, at}, `${ref} overlaps the body of ${owner}. Check whether ${ref} is a real part.`);
    }
  }

  const labels = new Map();
  for (const label of pageData?.meta.external_labels || []) {
    const text = label.text?.trim();
    const bounds = pageData.box(label.bbox);
    if (!text || !bounds) continue;
    const key = netLabelKey(text), locations = labels.get(key) || new Map();
    locations.set(bounds.join(','), {text, at: center(bounds)});
    labels.set(key, locations);
  }
  const nets = new Map(circuit.nets.map(n => [netLabelKey(sheetNetLabel(circuit, n.name, page)), n]));
  for (const [label, locations] of labels) {
    if (locations.size !== 1) continue;
    const {text, at} = locations.values().next().value;
    add('single-label', {net: nets.get(label)?.name, at},
      `“${text}” was read once on this sheet. Check the spelling or off-page connection.`);
  }
  for (const net of circuit.nets) {
    if (net.nodes.length !== 1) continue;
    const {ref, pin} = net.nodes[0];
    if (!belongsHere(ref)) continue;
    add('single-pin-net', {ref, pin, net: net.name, at: anchors.get(JSON.stringify([ref, String(pin)])) || parts.get(ref)},
      `${net.name} has only one connected pin (${ref}.${pin}). Check where the wire goes.`);
  }
  for (const {at, pair, endNet, wireNet} of nearWireFlags(circuit, geometry, pageData, page)) {
    const end = endNet ? `A wire end on ${endNet}` : 'An unassigned wire end';
    const wire = wireNet ? `a wire on ${wireNet}` : 'an unassigned wire';
    add('near-wire', {net: endNet ?? wireNet, at, sourcePair: pair}, `${end} is near ${wire}. Check whether they meet.`);
  }
  return flags;
}
