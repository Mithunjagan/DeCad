import {connectPins, deleteWire, disconnectPin, generatedNet, movePin, netOfPin, renameNet, sheetGeometry, traceGroups} from './quick-fix.mjs';
import {mergeNets, splitPin} from './review-model.mjs';
import {pageGeometry} from './source-net.mjs';

const pinKey = ({ref, pin}) => JSON.stringify([ref, String(pin)]);
export const netLabelKey = text => String(text ?? '').trim().toUpperCase();
const pagePrefix = (circuit, page) => circuit.image_metadata?.pages ? `PAGE${page}_` : '';

export function sheetNetLabel(circuit, name, page) {
  const prefix = pagePrefix(circuit, page);
  return name.toUpperCase().startsWith(prefix) ? name.slice(prefix.length) : null;
}

function labelsByRoot(meta) {
  const labels = new Map();
  for (const anchor of meta?.label_anchors || []) {
    const key = netLabelKey(meta.external_labels?.[anchor.index]?.text);
    if (!key || anchor.physical_net == null) continue;
    if (!labels.has(anchor.physical_net)) labels.set(anchor.physical_net, new Set());
    labels.get(anchor.physical_net).add(key);
  }
  return labels;
}

export function netByPhysicalRoot(circuit, pins, meta, page = 1) {
  const netOfPin = new Map();
  circuit.nets.forEach((net, i) => net.nodes.forEach(pin => netOfPin.set(pinKey(pin), i)));
  const roots = new Map();
  for (const pin of pins) {
    const index = netOfPin.get(pinKey(pin));
    if (pin.physical == null || index === undefined) continue;
    if (!roots.has(pin.physical)) roots.set(pin.physical, index);
    else if (roots.get(pin.physical) !== index) roots.set(pin.physical, null);
  }
  if (meta) {
    const named = new Map();
    circuit.nets.forEach((net, index) => {
      const label = netLabelKey(sheetNetLabel(circuit, net.name, page));
      named.set(label, named.has(label) || net.metadata?.evidence_stale ? null : index);
    });
    const pinned = new Set(pins.map(pin => pin.physical));
    for (const [root, labels] of labelsByRoot(meta)) {
      if (pinned.has(root) || labels.size !== 1) continue;
      const index = named.get(labels.values().next().value);
      if (index != null) roots.set(root, index);
    }
  }
  return roots;
}

export function wireNetIndexes(geometry, roots, pinNet) {
  const indexes = new Map();
  const mixed = new Map();
  for (const wire of geometry.wires) {
    const index = roots.get(wire.physical);
    indexes.set(wire.id, index);
    if (index !== null && !geometry.cutRoots?.has(wire.physical)) continue;
    if (!mixed.has(wire.physical)) mixed.set(wire.physical, []);
    mixed.get(wire.physical).push(wire);
  }
  for (const [root, wires] of mixed) {
    const {groupOf, groupAt} = traceGroups(wires);
    const owners = new Map();
    for (const pin of geometry.pins) {
      if (pin.physical !== root) continue;
      const index = pinNet(pin), group = groupAt(pin.at);
      if (index < 0 || group < 0) continue;
      if (!owners.has(group)) owners.set(group, index);
      else if (owners.get(group) !== index) owners.set(group, null);
    }
    wires.forEach((wire, i) => indexes.set(wire.id, owners.get(groupOf(i))));
  }
  return indexes;
}

export function recordWiringEdit(circuit, next) {
  if (next === circuit || next.image_metadata?.manual_wiring) return next;
  return {...next, image_metadata:{...next.image_metadata, manual_wiring:true}};
}

export function connectSheetPins(circuit, page, a, b) {
  const next = connectPins(circuit, a, b);
  if (next === circuit) return circuit;
  const endpoint = pin => ({ref:pin.ref, pin:String(pin.pin)});
  const meta = circuit.image_metadata || {};
  return recordWiringEdit(circuit, {...next, image_metadata:{...meta, manual_links:[...(meta.manual_links || []),
    {page, a:endpoint(a), b:endpoint(b)}]}});
}

export function detachSheetPin(circuit, pin, split = false) {
  const index = netOfPin(circuit, pin.ref, pin.pin);
  if (index < 0) return circuit;
  const pinIndex = circuit.nets[index].nodes.findIndex(node => pinKey(node) === pinKey(pin));
  const next = split ? splitPin(circuit, index, pinIndex) : disconnectPin(circuit, pin.ref, pin.pin);
  if (next === circuit) return circuit;
  const meta = next.image_metadata || {};
  const links = (meta.manual_links || []).filter(link => ![link.a, link.b].some(p => pinKey(p) === pinKey(pin)));
  let physicalPins = next.physical_pins || [];
  if (!split) {
    const open = terminal => ({...terminal, metadata:{...terminal.metadata, manual_disconnect:true}});
    if (physicalPins.some(p => pinKey(p) === pinKey(pin))) {
      physicalPins = physicalPins.map(p => pinKey(p) === pinKey(pin) ? open(p) : p);
    } else {
      physicalPins = [...physicalPins, open({ref:pin.ref, pin:String(pin.pin)})];
    }
  }
  return recordWiringEdit(circuit, {...next, physical_pins:physicalPins, image_metadata:{...meta, manual_links:links}});
}

export function hiddenWireIds(circuit, page) {
  const meta = circuit.image_metadata || {};
  return new Set([...(meta.deleted_wires || []), ...(meta.deleted_wires_by_page?.[page] || [])]);
}

export function splitSheetWire(circuit, geometry, page, wireId, index, hideUnsplit = false) {
  const hidden = hiddenWireIds(circuit, page);
  if (hidden.has(wireId) || !geometry.wires.some(wire => wire.id === wireId)) return circuit;
  const visible = geometry.wires.filter(wire => !hidden.has(wire.id));
  const next = deleteWire(circuit, {...geometry, wires:visible}, wireId, undefined, index);
  if (next === circuit && !hideUnsplit) return circuit;
  const meta = next.image_metadata || {}, deleted = meta.deleted_wires_by_page || {};
  return recordWiringEdit(circuit, {...next, image_metadata:{...meta, deleted_wires_by_page:{...deleted,
    [page]:[...(deleted[page] || []), wireId]}}});
}

export function renameSheetNet(circuit, index, name) {
  return recordWiringEdit(circuit, renameNet(circuit, index, name));
}

export function mergeLabelPins(circuit, requestedLabel, page = 1) {
  const prefix = pagePrefix(circuit, page);
  const entered = requestedLabel.trim();
  const clean = sheetNetLabel(circuit, entered, page) ?? entered;
  const name = prefix + clean, label = netLabelKey(name);
  if (!clean || name.length > 100 || /[\r\n"\\]/.test(name)) return circuit;
  const keyToNet = new Map();
  circuit.nets.forEach((net, i) => net.nodes.forEach(pin => keyToNet.set(pinKey(pin), i)));
  const candidates = new Set(circuit.nets.filter(net => netLabelKey(net.name) === label));
  const loose = new Map();
  const meta = pageGeometry(circuit, page)?.meta;
  const labels = labelsByRoot(meta);
  const {pins} = sheetGeometry(circuit, page);
  const netByRoot = netByPhysicalRoot(circuit, pins);
  for (const pin of pins) {
    const names = labels.get(pin.physical);
    if (names?.size !== 1 || !names.has(netLabelKey(clean)) || netByRoot.get(pin.physical) === null) continue;
    const index = keyToNet.get(pinKey(pin));
    const owner = circuit.nets[index ?? netByRoot.get(pin.physical)];
    const local = owner && sheetNetLabel(circuit, owner.name, page);
    // A trace must not override an explicitly edited net or a different literal name.
    const inferred = local && !owner.metadata?.evidence_stale && generatedNet({...owner, name:local});
    if (owner && !candidates.has(owner) && !inferred) continue;
    if (index === undefined) loose.set(pinKey(pin), pin);
    else candidates.add(owner);
  }
  let next = circuit;
  const preferred = [...candidates].find(net => net.name === name) ||
    [...candidates].find(net => netLabelKey(net.name) === label) || candidates.values().next().value;
  if (preferred) {
    let keep = next.nets.indexOf(preferred);
    for (const net of candidates) {
      if (net === preferred) continue;
      const drop = next.nets.indexOf(net);
      next = mergeNets(next, drop, keep);
      if (drop < keep) keep--;
    }
    if (netLabelKey(preferred.name) !== label) next = renameNet(next, keep, name);
  }
  const destination = preferred && netLabelKey(preferred.name) === label ? preferred.name : name;
  for (const pin of loose.values()) next = movePin(next, pin.ref, pin.pin, destination);
  return recordWiringEdit(circuit, next);
}

function segmentDistance([x,y], {a:[ax,ay], b:[bx,by]}) {
  const dx = bx - ax, dy = by - ay;
  const sq = dx * dx + dy * dy;
  const t = sq ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / sq)) : 0;
  return Math.hypot(x - (ax + t * dx), y - (ay + t * dy));
}

export function nearWireFlags(circuit, geometry, frame, page) {
  if (!frame || !geometry.wires?.length) return [];
  const roots = netByPhysicalRoot(circuit, geometry.pins, frame.meta, page);
  const limit = Math.max(2, (Number(frame.meta.character_height) || 12) * .55);
  const cellSize = limit * 6, cells = new Map();
  const cell = value => Math.floor(value / cellSize);
  const indexed = geometry.wires.filter(wire => wire.physical != null).map(wire => ({
    ...wire, a: frame.toWorking(wire.a), b: frame.toWorking(wire.b),
  }));
  for (const wire of indexed) {
    for (let x = cell(Math.min(wire.a[0], wire.b[0]) - limit); x <= cell(Math.max(wire.a[0], wire.b[0]) + limit); x++) {
      for (let y = cell(Math.min(wire.a[1], wire.b[1]) - limit); y <= cell(Math.max(wire.a[1], wire.b[1]) + limit); y++) {
        const id = `${x},${y}`;
        if (!cells.has(id)) cells.set(id, []);
        cells.get(id).push(wire);
      }
    }
  }
  const observed = (frame.meta.wire_nodes || []).filter(node => node.degree === 1 &&
    node.physical_net != null && Number.isFinite(node.x) && Number.isFinite(node.y));
  const ends = observed.length ? observed.map(node => ({root: node.physical_net, point: [node.x, node.y]})) :
    indexed.flatMap(wire => [wire.a, wire.b].map(point => ({root: wire.physical, point, wire})));
  const pairs = new Map();
  for (const {root, point, wire} of ends) {
    const a = roots.get(root);
    if (a === null) continue;
    const neighbors = cells.get(`${cell(point[0])},${cell(point[1])}`) || [];
    if (!wire && !neighbors.some(other => other.physical === root &&
      segmentDistance(point, other) <= limit)) continue;
    if (wire && neighbors.some(other => other !== wire && other.physical === root &&
      segmentDistance(point, other) <= 1)) continue;
    for (const other of neighbors) {
      const b = roots.get(other.physical);
      if (other.physical === root || b === null || a === b) continue;
      const distance = segmentDistance(point, other);
      if (distance > limit) continue;
      const pair = JSON.stringify([root, other.physical].sort());
      if ((pairs.get(pair)?.distance ?? Infinity) <= distance) continue;
      const at = frame.point(point);
      if (!at.every(value => Number.isFinite(value) && value >= 0 && value <= 100)) continue;
      pairs.set(pair, {at, distance, pair, endNet: circuit.nets[a]?.name, wireNet: circuit.nets[b]?.name});
    }
  }
  return [...pairs.values()].sort((a,b) => a.distance - b.distance);
}

const wiringPriority = {'single-pin-net': 0, 'single-label': 1, 'near-wire': 2};
export function wiringFlagOrder(flags) {
  return flags.filter(flag => Object.hasOwn(wiringPriority, flag.kind))
    .sort((a, b) => wiringPriority[a.kind] - wiringPriority[b.kind]);
}
