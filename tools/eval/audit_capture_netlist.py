"""Compare a reviewed Circuit JSON with an independently saved Capture PCB netlist."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'backend'))
from app.capture_netlist import audit_native,read_pstxnet


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('review',type=Path)
    parser.add_argument('pstxnet',type=Path)
    parser.add_argument('--dsn-readback',type=Path,help='Optional netlist.json with the saved native DSN names')
    args=parser.parse_args()
    graph=json.loads(args.review.read_bytes())
    native=read_pstxnet(args.pstxnet.read_text(encoding='utf-8',errors='replace'))
    physical=json.loads(args.dsn_readback.read_bytes())['nets'] if args.dsn_readback else None
    result=audit_native(graph['nets'],native,physical)
    print(json.dumps(result,indent=2))
    return 0 if result['passed'] else 1


if __name__=='__main__':
    sys.exit(main())
