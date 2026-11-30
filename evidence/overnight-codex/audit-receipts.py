"""Audit the retained DSN and native PCB receipts without launching Capture."""
import argparse
import json
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT/'backend'))
from app.capture_netlist import audit_native,connected_nets,diff_nets,kicad_xml,read_pstxnet


def load(path):return json.loads(path.read_bytes())


def plan_routing(baseline):
    from app import orcad_capture,orcad_route
    from app.orcad_source_wires import named_nets
    result={}
    for sample in ('S1','S3','S4','S5'):
        folder=baseline/'dsn'/sample/'orcad'
        graph=load(folder/'circuit.json');page=load(folder/'capture-drawing.json')[0]
        aliases={name:alias.upper() for name,alias in orcad_capture.net_aliases(graph).items()}
        expected={(pin['ref'],pin['pin']):aliases[net['name']] for net in graph['nets'] for pin in net['nodes']}
        names={aliases[name] for name in named_nets(graph,include_singletons=True)}
        singletons={aliases[net['name']] for net in graph['nets'] if len(net['nodes'])==1}
        started=time.perf_counter()
        wires,report=orcad_route.route(page,expected,orcad_capture._place,require_wires=True,named_aliases=names)
        seen={wire[4] for wire in wires if wire[4]}
        result[sample]={'passed':singletons<=seen,'singletons_planned':len(singletons&seen),'singleton_count':len(singletons),
                        'multi_pin_nets':report['wired_nets'],'free_ends':report['loose_wire_ends'],
                        'seconds':round(time.perf_counter()-started,3)}
        print(sample,result[sample],flush=True)
    (HERE/'routing-check.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan-routing',action='store_true',help='Also route archived layouts in memory.')
    args=parser.parse_args()
    baseline=ROOT/'evidence/fresh-20261130-step1'
    rows={}
    for sample in ('S1','S3','S4','S5'):
        original=baseline/'original'/sample/'recognized.json'
        dsn=baseline/'dsn'/sample/'orcad'
        rows[sample]={'review':original.relative_to(ROOT).as_posix(),
                      'dsn_readback':diff_nets(load(original)['nets'],load(dsn/'netlist.json')['nets'])}

    retained=ROOT/'tmp/netlist-qa-heNcTy/local'
    for sample in ('S2','S4'):
        dsn=retained/f'Netlist-QA-{sample}'/'orcad'
        files=next(dsn.glob('pcb-netlist/*/pstxnet.dat')).parent
        pcb=read_pstxnet((files/'pstxnet.dat').read_text(encoding='utf-8'))
        expected=load(dsn/'circuit.json')['nets']
        physical=load(dsn/'netlist.json')['nets']
        xml=kicad_xml(sample,pcb,(files/'pstxprt.dat').read_text(encoding='utf-8'),(files/'pstchip.dat').read_text(encoding='utf-8'))
        xml_root=ET.fromstring(xml)
        xml_nets=[{'name':entry.attrib['name'],'nodes':[node.attrib for node in entry]}
                  for entry in xml_root.findall('./nets/net')]
        rows.setdefault(sample,{}).update(
            native_receipt=(files/'pstxnet.dat').relative_to(ROOT).as_posix(),
            native_pcb=audit_native(expected,pcb,physical),
            as_kicad_xml=diff_nets(connected_nets(pcb),xml_nets,check_names=True),
            open_pins=sum(len(net['nodes']) for net in pcb if net['name'].upper()=='NC'),
            xml_parts=len(xml_root.findall('./components/comp')))

    (HERE/'audit-before.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
    for sample,data in rows.items():
        for key in ('dsn_readback','native_pcb','as_kicad_xml'):
            if key in data:
                a=data[key]
                print(f"{sample} {key} {a['matched_nets']}/{a['expected_nets']} nets, {a['matched_pins']}/{a['expected_pins']} pins")
    if args.plan_routing:plan_routing(baseline)


if __name__=='__main__':main()
