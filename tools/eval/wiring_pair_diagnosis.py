"""Attribute each discrepant pin pair using saved post-recognition evidence.

Categories are diagnostic hypotheses. A pair without sufficient evidence is
recorded as unresolved. Pixel coordinates refer to the original source page.
"""
from collections import Counter, defaultdict
from functools import lru_cache
import json
import math
import re
import sys
from pathlib import Path

CATEGORIES = (
    'label_not_merged', 'bus_member', 'offpage_or_power', 'wire_trace',
    'junction_or_crossing', 'pin_number', 'reference', 'identity_mismatch', 'unresolved',
)
MEMBER = re.compile(r'^(.+?)(?:\[(\d+)\]|<(\d+)>|(\d+))$')
RANGE = re.compile(r'^(.+?)[\[<]\d+\s*(?::|\.\.|-)\s*\d+[\]>]$')
POWER = re.compile(r'^(?:GND\w*|V(?:CC|DD|SS|EE)\w*|[+-]\d+(?:\.\d+)?V(?:_.*)?)$')
CONNECTOR = re.compile(r'^(?:CONNECTOR|HEADER|JUMPER|DB\d+\w*)$')


def label(text):
    # Keep punctuation that can distinguish different buses and active-low names.
    return re.sub(r'\s+', '', text.upper())


def bus_member(name):
    match = MEMBER.fullmatch(name)
    if match and match[1][-1].isalpha():
        return match[1], int(next(n for n in match.groups()[1:] if n is not None))
    return None


class Evidence:
    def __init__(self, circuit, key):
        meta = circuit.get('image_metadata') or {}
        self.ch = float(meta.get('character_height') or 20)
        self.anchors = {}
        self.anchor_aliases = defaultdict(list)
        self.segments = defaultdict(list)
        self.label_roots = defaultdict(dict)
        self.junctions = defaultdict(list)
        self.ranges = set()
        self.electrical = {key(p['ref'], p['pin']):n['name'] for n in circuit['nets'] for p in n['nodes']}
        self.affine = meta.get('source_affine') or [[1, 0, 0], [0, 1, 0]]
        self.source_size = meta.get('source_size') or [meta.get('width'), meta.get('height')]
        for row in meta.get('terminal_observations') or []:
            if row.get('ref') and row.get('pin') is not None and row.get('x') is not None and row.get('y') is not None:
                self.anchor_aliases[row['ref'].upper()].append(row)
        for row in meta.get('pin_anchors') or []:
            if row.get('ref') and row.get('pin') is not None and row.get('x') is not None and row.get('y') is not None:
                self.anchors[key(row['ref'], row['pin'])] = row
        for pin in circuit.get('physical_pins') or []:
            anchor = (pin.get('metadata') or {}).get('observed_anchor')
            if anchor and anchor.get('x') is not None and anchor.get('y') is not None:
                self.anchors.setdefault(key(pin['ref'], pin['pin']), anchor)
        for wire in meta.get('wires') or []:
            root = wire.get('traced_physical_net')
            if root is not None and not wire.get('bus') and wire.get('p0') and wire.get('p1'):
                self.segments[root].append((wire['p0'], wire['p1']))
        for point in meta.get('wire_nodes') or []:
            if point.get('physical_net') is not None and (point.get('degree') or 0) >= 3:
                self.junctions[point['physical_net']].append((point['x'], point['y']))
        label_roots = {a['index']:a.get('physical_net') for a in meta.get('label_anchors') or [] if 'index' in a}
        for index, obs in enumerate(meta.get('external_labels') or []):
            name = label(str(obs.get('text') or ''))
            match = RANGE.fullmatch(name)
            if match:
                self.ranges.add(match[1])
            root = label_roots.get(index)
            if root is not None and name and len(obs.get('bbox') or []) == 4:
                l,t,r,b = obs['bbox']
                self.label_roots[root][name] = ((l+r)/2,(t+b)/2)

    def original(self, point):
        if point is None:
            return None
        try:
            ((a,b,c),(d,e,f)) = self.affine
            x,y = point
            width,height = self.source_size
            det = a*e-b*d
            x,y = round((e*(x-c)-b*(y-f))/det), round((-d*(x-c)+a*(y-f))/det)
            if (width is None or 0 <= x < width) and (height is None or 0 <= y < height):
                return [x,y]
        except (TypeError, ValueError, ZeroDivisionError, OverflowError):
            pass
        return None

    def pin_point(self, pin):
        a = self.anchors.get(pin)
        return self.original((a['x'],a['y'])) if a else None

    def root(self, pin):
        return self.anchors.get(pin,{}).get('physical_net')

    def names(self, pin):
        names = set(self.label_roots[self.root(pin)])
        if pin in self.electrical:
            names.add(label(self.electrical[pin]))
        return names

    def contact(self, r1, r2):
        # Search saved straight segments for a small collinear gap or a crossing/T.
        limit=max(2, self.ch*0.6)
        gap=None
        for a,b in self.segments[r1]:
            for c,d in self.segments[r2]:
                if (max(a[0],b[0])+limit < min(c[0],d[0]) or max(c[0],d[0])+limit < min(a[0],b[0]) or
                    max(a[1],b[1])+limit < min(c[1],d[1]) or max(c[1],d[1])+limit < min(a[1],b[1])):
                    continue
                h1=abs(a[0]-b[0])>=abs(a[1]-b[1])
                h2=abs(c[0]-d[0])>=abs(c[1]-d[1])
                if h1!=h2:
                    horizontal,vertical=((a,b),(c,d)) if h1 else ((c,d),(a,b))
                    x=sum(p[0] for p in vertical)/2
                    y=sum(p[1] for p in horizontal)/2
                    if (min(p[0] for p in horizontal)-limit <= x <= max(p[0] for p in horizontal)+limit and
                        min(p[1] for p in vertical)-limit <= y <= max(p[1] for p in vertical)+limit):
                        return 'junction_or_crossing',(x,y)
                else:
                    delta,u,v=min((math.dist(u,v),u,v) for u in (a,b) for v in (c,d))
                    if delta<=limit:
                        gap=tuple((x+y)/2 for x,y in zip(u,v))
        return 'wire_trace',gap if gap else None


def classify(reference, circuit, *, key, expected_pairs, predicted_pairs):
    truth_net = {key(p['ref'],p['pin']):n['name'] for n in reference['nets'] for p in n['nodes']}
    truth_parts = {c['ref'].upper():str(c.get('value') or '').upper() for c in reference.get('components',[]) }
    known_refs = set(truth_parts) | {p.rsplit('.',1)[0] for p in truth_net}
    found_refs = {c['ref'].upper() for c in circuit.get('components',[])}
    evidence = Evidence(circuit,key)
    contact = lru_cache(maxsize=2048)(evidence.contact)
    missing_pairs, wrong_pairs = expected_pairs-predicted_pairs, predicted_pairs-expected_pairs
    names = {label(n) for n in truth_net.values()}
    family_sizes=Counter(bit[0] for name in names if (bit:=bus_member(name)))
    expected_ids=defaultdict(set)
    found_ids=defaultdict(set)
    for pin in truth_net:
        expected_ids[pin.strip().upper()].add(pin)
    for pin in evidence.electrical:
        found_ids[pin.strip().upper()].add(pin)
    formatting = {b:a for token,options in expected_ids.items() if len(options)==len(found_ids[token])==1
                  for a in options for b in found_ids[token] if a!=b}
    reverse = {a:b for b,a in formatting.items()}
    remapped_pairs = {tuple(sorted(formatting.get(p,p) for p in pair)) for pair in predicted_pairs}
    repaired_pairs = remapped_pairs & missing_pairs
    false_id_pairs = {pair for pair in wrong_pairs if tuple(sorted(formatting.get(p,p) for p in pair)) in expected_pairs}

    def find(kind,pair):
        p,q = pair
        refs=[t.rsplit('.',1)[0] for t in pair]
        primary=truth_net.get(p,truth_net.get(q,''))
        name=label(primary)
        r1,r2=(evidence.root(t) for t in pair)
        if (kind=='missing' and pair in repaired_pairs) or (kind=='wrong' and pair in false_id_pairs):
            return 'identity_mismatch','Case or surrounding whitespace changes the identity of the same pin.',None
        absent = [r for r in refs if r not in (found_refs if kind=='missing' else known_refs)]
        if absent:
            return 'reference','Part reference absent on the opposite side of the comparison: '+', '.join(sorted(set(absent))),None
        power = any(POWER.fullmatch(label(truth_net.get(t,''))) for t in pair)
        connector = any(CONNECTOR.fullmatch(truth_parts.get(r,'')) for r in refs)
        bit=bus_member(name)
        distinct=r1 is not None and r2 is not None and r1!=r2
        if kind=='missing':
            same = evidence.names(p) & evidence.names(q) & {name}
            if distinct and same and not power and not connector:
                return 'label_not_merged','Two distinct traces carry the same literal truth label.',evidence.label_roots[r1].get(name) or evidence.label_roots[r2].get(name)
            if bit and (bit[0] in evidence.ranges or family_sizes[bit[0]]>=4) and (name in (evidence.names(p)|evidence.names(q)) or connector):
                return 'bus_member','Indexed truth member has a matching label or a connector tap.',evidence.label_roots[r1].get(name) or evidence.label_roots[r2].get(name)
            if (power or connector) and (distinct or any(t not in evidence.electrical for t in pair)):
                return 'offpage_or_power','Connector or power-net evidence spans an unassigned end or separate traces.',None
            if distinct:
                cause, point=contact(r1,r2)
                if point:
                    return cause,'Saved traces show a near contact of the corresponding geometry.',point
            for t,r in zip(pair,refs):
                # An observed alternate number on the same reference is only useful if
                # its root carries the intended net label.
                if t not in evidence.electrical:
                    alternate=next((a for a in evidence.anchor_aliases[r]
                                    if key(a['ref'],a['pin']) not in truth_net and name in
                                    evidence.label_roots[a.get('physical_net')]),None)
                    if alternate:
                        return 'pin_number','Alternate pin read on this part has the intended trace label.',(alternate['x'],alternate['y'])
                if t in evidence.anchors and t not in evidence.electrical:
                    return 'wire_trace','An anchored expected pin was left without a net assignment.',None
            if distinct and not same and all(t in evidence.anchors for t in pair):
                return 'wire_trace','The expected connection ends on separate saved traces.',None
        else:
            other=bus_member(label(truth_net.get(q,'')))
            if p in truth_net and q in truth_net and bit and other and bit[0]==other[0] and distinct:
                return 'bus_member','Different bits of the same indexed family were grouped across separate traces.',None
            if r1 is not None and r1==r2 and evidence.junctions[r1] and p in truth_net and q in truth_net:
                a=evidence.anchors[p]
                closest=min(evidence.junctions[r1],key=lambda node:math.dist(node,(a['x'],a['y'])))
                return 'junction_or_crossing','A shared traced conductor with a branch joins distinct truth nets.',closest
            unknown=[t for t in pair if t not in truth_net]
            if unknown and any(t in evidence.anchors for t in unknown):
                return 'pin_number','Anchored pin identifier is absent from the visible connected-pin truth of its part.',None
        return 'unresolved','Saved geometry and netlist do not identify a cause for this pair.',None

    counts = {k: dict.fromkeys(CATEGORIES,0) for k in ('missing','wrong')}
    examples = {k:[] for k in CATEGORIES}
    example_rank = defaultdict(list)
    fallback = defaultdict(list)
    for kind, items in (('missing',missing_pairs),('wrong',wrong_pairs)):
        for pair in sorted(items):
            category,reason,at = find(kind,pair)
            counts[kind][category]+=1
            points=[evidence.pin_point(reverse.get(p,p)) for p in pair]
            where=evidence.original(at)
            rank=(2*bool(where)+sum(p is not None for p in points), len({truth_net.get(p) for p in pair if p in truth_net}))
            item={'kind':kind,'pins':list(pair),'source_px':points,'evidence_px':where,'reason':reason}
            backups = fallback[category]
            backups.append((rank, item))
            backups.sort(key=lambda entry: entry[0], reverse=True)
            del backups[3:]
            candidates=example_rank[category]
            signature=tuple(sorted({truth_net.get(p, evidence.electrical.get(p,'')) for p in pair}))
            if all(rank > oldrank for oldrank,oldsignature,_ in candidates if oldsignature==signature):
                candidates[:]=[old for old in candidates if old[1]!=signature]
                candidates.append((rank,signature,item))
                candidates.sort(key=lambda x:x[0],reverse=True)
                del candidates[3:]
    for category, values in example_rank.items():
        chosen = [item for _, _, item in values]
        for _, item in fallback[category]:
            if len(chosen) == 3:
                break
            if item not in chosen:
                chosen.append(item)
        examples[category] = chosen
    return {'pair_counts':counts,'examples':examples,
            'identity_pairs_recovered':len(repaired_pairs),'identity_formatting_aliases':formatting,
            'scope':'Evidence-based attribution with unresolved pairs retained'}


def from_graphs(truth, recognized):
    from wiring_metric import pairs, partition, pin_key, truth_graph
    graph,_,mode=truth_graph(truth)
    if mode!='full':
        return None
    recognized=recognized.get('circuit',recognized)
    return classify(graph,recognized,key=pin_key,expected_pairs=pairs(partition(graph)),
                    predicted_pairs=pairs(partition(recognized)))


if __name__=='__main__':
    truth,prediction=(json.loads(Path(p).read_text(encoding='utf-8-sig')) for p in sys.argv[1:])
    print(json.dumps(from_graphs(truth,prediction),indent=2))
