"""Presentation of recognition refusals and catalog facts used during review."""
import re

from .recognition_catalog import pin_tables


def review_refusal(message: str) -> str:
    """Describe the failed read without assuming a sharper scan will fix it."""
    match = re.search(r'no part references with part numbers were readable\.', message, re.I)
    if not match:
        return message
    fallback = re.search(r'The analog/discrete reader could not read it either:', message[match.end():], re.I)
    reason = 'The printed-schematic reader could not match component references to part numbers.'
    if fallback:
        reason += ' The analog/discrete reader also failed to recover a circuit.'
    return (reason + ' Check for location-style references or part numbers printed apart from their symbols. '
            'Try cropping to one circuit region, or provide a reviewed netlist.')


def package_limits(names: list[str]) -> dict[str, int]:
    """Use the largest exact catalog alternative, since the package can be ambiguous."""
    limits = {}
    for name in {name.strip().upper() for name in names if name.strip()}:
        counts = [len(table['pins']) for table in pin_tables(name) if table['pins']]
        if counts:
            limits[name] = max(counts)
    return limits
