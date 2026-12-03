"""Literal bus ranges and indexed member labels."""
import re


_PREFIX = r'[A-Z][A-Z0-9_]{0,15}(?:\.[A-Z][A-Z0-9_]{0,15})?'
_INDEX = r'\d{1,3}'
_SEPARATOR = r'(?:\.\.|:|[-–])'
_RANGES = tuple(re.compile(p) for p in (
    rf'(?P<prefix>{_PREFIX})\[(?P<first>{_INDEX}){_SEPARATOR}(?P<last>{_INDEX})\]',
    rf'(?P<prefix>{_PREFIX})<(?P<first>{_INDEX}){_SEPARATOR}(?P<last>{_INDEX})>',
    rf'(?P<prefix>{_PREFIX}?)(?P<first>{_INDEX}){_SEPARATOR}(?P=prefix)(?P<last>{_INDEX})',
))
_BITS = tuple(re.compile(p) for p in (
    rf'(?P<prefix>{_PREFIX})\[(?P<index>{_INDEX})\](?::\d{{1,2}})?',
    rf'(?P<prefix>{_PREFIX})<(?P<index>{_INDEX})>',
))


def expand_bus_range(text):
    """Members in printed order. Reject mismatched prefixes and malformed delimiters."""
    text = re.sub(r'\s+', '', text.upper())
    if '[' in text:
        text = text.lstrip('<').rstrip('>')
    for pattern in _RANGES:
        match = pattern.fullmatch(text)
        if match:
            first, last = int(match['first']), int(match['last'])
            if abs(last - first) > 255:
                return ()
            step = 1 if first <= last else -1
            return tuple(f"{match['prefix']}{index}" for index in range(first, last + step, step))
    return ()


def explicit_bus_member(text):
    """Normalize the index of a printed bit. Preserve the name and sheet prefix."""
    text = re.sub(r'\s+', '', text.upper())
    if '[' in text:
        text = text.lstrip('<').rstrip('>')
    for pattern in _BITS:
        match = pattern.fullmatch(text)
        if match:
            return f"{match['prefix']}{int(match['index'])}"
    return None


_NARROW_GLYPHS = str.maketrans({'L': 'I'})
_INDEXED_NAME = re.compile(r'([A-Z][A-Z0-9_.]*?)(\d{1,3})')


def apply_declared_bus_names(graph, tokens):
    """Join a read bus tap to the unique declared member with the same index."""
    members = {member for token in tokens if token.conf >= .8 for member in expand_bus_range(token.text)}
    if not members:
        return graph
    options = {}
    for name in members:
        options.setdefault(name.translate(_NARROW_GLYPHS), set()).add(name)

    observed = {}
    for net in graph['nets']:
        match = _INDEXED_NAME.fullmatch(net['name'])
        if match:
            observed.setdefault(match[1], set()).add(match[2])
    actions = {}
    for net in graph['nets']:
        name = net['name']
        match = _INDEXED_NAME.fullmatch(name)
        choices = options.get(name.translate(_NARROW_GLYPHS), ())
        if match and name not in members and len(observed[match[1]]) == 1 and len(choices) == 1:
            target = next(iter(choices))
            if sum(a != b for a, b in zip(name, target)) == 1:
                actions[name] = target
    if not actions:
        return graph

    merged = {net['name']: dict(net) for net in graph['nets'] if net['name'] not in actions}
    for net in graph['nets']:
        if (name := actions.get(net['name'])) is not None:
            if name not in merged:
                merged[name] = {**net, 'name': name}
            else:
                merged[name]['nodes'] = merged[name]['nodes'] + net['nodes']
    return {**graph, 'nets': list(merged.values()),
            'warnings': [*graph.get('warnings', ()), f'{len(actions)} bus-member spellings joined declared nets. Check them.']}
