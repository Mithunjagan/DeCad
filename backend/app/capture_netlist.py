"""Read and compare the nets in Capture's native pstxnet.dat output."""
import re
import xml.etree.ElementTree as ET

from .engine import OperationError


def read_pstxnet(text):
    lines=iter(text.splitlines())
    header=next(lines,'')
    if not re.fullmatch(r'\s*FILE_TYPE\s*=\s*EXPANDEDNETLIST\s*;\s*',header,re.I):
        raise OperationError('Capture returned an unrecognized pstxnet.dat header.')
    nets=[];names=set();pins=set()
    for raw in lines:
        line=raw.strip()
        if line=='NET_NAME':
            name=re.fullmatch(r"\s*'(.+)'\s*",next(lines,''))
            if not name or name[1].casefold() in names:
                raise OperationError('Capture returned a missing or duplicate PCB net name.')
            names.add(name[1].casefold())
            nets.append({'name':name[1],'nodes':[]})
        elif re.match(r'^NODE_NAME\b',line):
            node=re.fullmatch(r'NODE_NAME\s+(\S+)\s+(.+)',line)
            if not node or not nets:
                raise OperationError('Capture returned a PCB pin without a readable net, reference or number.')
            key=node[1],node[2]
            if key in pins:
                raise OperationError(f'Capture assigned {key[0]}.{key[1]} more than once in the PCB netlist.')
            pins.add(key)
            nets[-1]['nodes'].append({'ref':key[0],'pin':key[1]})
    if any(not net['nodes'] for net in nets):
        raise OperationError('Capture returned a PCB net without any pin records.')
    return nets


def _groups(nets):
    return {frozenset((p['ref'],str(p['pin'])) for p in net['nodes']):net['name'] for net in nets if net['nodes']}


def diff_nets(expected,actual,*,check_names=False):
    """Compare the complete pin partition and optionally require the saved DSN names."""
    expected_groups,actual_groups=_groups(expected),_groups(actual)
    expected_pins={pin:group for group in expected_groups for pin in group}
    actual_pins={pin:group for group in actual_groups for pin in group}
    common=expected_groups.keys()&actual_groups.keys()
    renamed=sorted((expected_groups[g],actual_groups[g]) for g in common
                   if check_names and expected_groups[g].casefold()!=actual_groups[g].casefold())
    missing=sorted(expected_pins.keys()-actual_pins.keys())
    extra=sorted(actual_pins.keys()-expected_pins.keys())
    moved=sorted(pin for pin in expected_pins.keys()&actual_pins.keys() if expected_pins[pin]!=actual_pins[pin])
    return {'passed':not any((missing,extra,moved,renamed)),
            'expected_nets':len(expected_groups),'actual_nets':len(actual_groups),'matched_nets':len(common),
            'expected_pins':len(expected_pins),'actual_pins':len(actual_pins),'matched_pins':sum(map(len,common)),
            'missing_pins':missing,'extra_pins':extra,'regrouped_pins':moved,'renamed_nets':renamed,
            'missing_nets':sorted(expected_groups[g] for g in expected_groups.keys()-common),
            'extra_nets':sorted(actual_groups[g] for g in actual_groups.keys()-common)}


def connected_nets(nets):
    """NC is Capture's bucket of individual open pins, not a shared connection."""
    return [net for net in nets if net['name'].upper()!='NC']


def audit_native(reviewed,native,physical=None):
    """Verify assignment against review, and spelling against the native DSN readback."""
    audit=diff_nets(reviewed,connected_nets(native))
    if physical is not None:
        audit['name_readback']=diff_nets(physical,connected_nets(native),check_names=True)
        audit['passed']&=audit['name_readback']['passed']
    return audit


def kicad_xml(source,nets,part_text,chip_text):
    """Serialize the Capture snapshot's component and connectivity data in KiCad XML format."""
    parts={};package=None
    for raw in chip_text.splitlines():
        line=raw.strip()
        if match:=re.fullmatch(r"primitive\s+'(.+)';",line,re.I):
            package=parts.setdefault(match[1],{})
        elif line.lower()=='end_primitive;':
            package=None
        elif package is not None and (match:=re.fullmatch(r"(VALUE|JEDEC_TYPE)='(.*)';",line,re.I)):
            package[match[1].upper()]=match[2]

    root=ET.Element('export',version='D')
    design=ET.SubElement(root,'design')
    ET.SubElement(design,'source').text=source
    ET.SubElement(design,'tool').text='DeCad (OrCAD Capture PCB netlist)'
    components=ET.SubElement(root,'components')
    refs=set()
    lines=iter(part_text.splitlines())
    for raw in lines:
        if raw.strip()!='PART_NAME':
            continue
        match=re.fullmatch(r"\s*(\S+)\s+'(.+)':;\s*",next(lines,''))
        if not match or match[1] in refs or match[2] not in parts:
            raise OperationError('Capture’s part records could not be matched to the PCB netlist. Download pstxnet.dat or regenerate the Capture netlist.')
        ref,package_name=match.groups()
        refs.add(ref)
        fields=parts[package_name]
        component=ET.SubElement(components,'comp',ref=ref)
        ET.SubElement(component,'value').text=fields.get('VALUE','')
        if fields.get('JEDEC_TYPE'):
            ET.SubElement(component,'footprint').text=fields['JEDEC_TYPE']
    for section in ('libparts','libraries'):
        ET.SubElement(root,section)
    connections=ET.SubElement(root,'nets')
    for code,net in enumerate(connected_nets(nets),1):
        element=ET.SubElement(connections,'net',code=str(code),name=net['name'])
        for node in net['nodes']:
            if node['ref'] not in refs:
                raise OperationError(f"Capture's part records do not contain {node['ref']}. Regenerate the Capture netlist.")
            ET.SubElement(element,'node',ref=node['ref'],pin=node['pin'])
    ET.indent(root)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)
