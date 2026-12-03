// Keep the source overlay and CAD layout aligned with a manual terminal edit.
export function editSourceIdentities(circuit, oldRef, newRef, numbers = new Map()) {
  if (!circuit.image_metadata) return circuit;
  const root = circuit.image_metadata;
  const pin = value => numbers.get(String(value)) ?? value;
  const partEdit = oldRef !== newRef;
  const editRecords = (meta, aliases) => {
    let refs = aliases && {...aliases};
    const map = item => {
      if (newRef == null || numbers.get(String(item.pin)) === null) return null;
      if (refs && partEdit) refs[item.ref] = newRef;
      return {...item, ref: refs ? item.ref : newRef, ...('pin' in item ? {pin: pin(item.pin)} : {})};
    };
    // Match against the original aliases even when a page contains multiple records per pin.
    const scope = item => ((aliases?.[item.ref] ?? item.ref) === oldRef ? map(item) : item);
    const result = {...meta};
    for (const field of ['pin_anchors', 'terminal_observations', 'passive_bodies', 'manual_anchors', 'manual_bodies']) {
      if (Array.isArray(meta[field])) result[field] = meta[field].map(scope).filter(Boolean);
    }
    if (Array.isArray(meta.manual_links)) {
      result.manual_links = meta.manual_links.map(link => {
        const a = scope(link.a), b = scope(link.b);
        return a && b ? {...link, a, b} : null;
      }).filter(Boolean);
    }
    if (refs && partEdit) {
      for (const [local, ref] of Object.entries(aliases)) {
        if (ref !== oldRef) continue;
        if (newRef == null) delete refs[local];
        else refs[local] = newRef;
      }
    }
    return {result, refs};
  };
  const {result} = editRecords(root);
  if (Array.isArray(root.pages)) {
    result.pages = root.pages.map(page => {
      const {result: metadata, refs: references} = editRecords(page.metadata || {}, page.references || {});
      return {...page, metadata, references};
    });
  }
  return {...circuit, image_metadata: result};
}

export function editPinIdentity(pin, ref, number) {
  const previous = pin.metadata;
  const attributes = previous?.td9_attributes;
  const observed = previous?.observed_anchor;
  return {...pin, ref, pin:number, confidence:null, source:null,
    ...(previous ? {metadata: {...previous,
      ...(observed ? {observed_anchor:{...observed,ref,pin:number}} : {}),
      ...(attributes ? {td9_attributes: {...attributes, DeviceLocation:ref,
        NodeName:`${ref}_${number}`, NodeDisName:`${ref}_${number}`}} : {}),
    }} : {}),
  };
}
