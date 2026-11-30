"""Generate Capture's native PCB netlist for the project's saved .DSN."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from .engine import OperationError
from .orcad_capture import orcad_root
from .capture_netlist import audit_native,read_pstxnet


ARTIFACTS = ('pstchip.dat', 'pstxprt.dat', 'pstxnet.dat')
ERROR_ENTRY = re.compile(r'\b(?:ERROR|FATAL)\s*[:(]', re.I)
ERROR_COUNT = re.compile(r'(\d+)\s+errors?\b', re.I)


def generate(dsn,review=None):
    root = orcad_root()
    if root is None:
        raise OperationError('Set ORCAD_ROOT to an installed OrCAD Capture before generating the PCB netlist.')
    tools = root / 'tools' / 'bin'
    executable = tools / 'pstswp.exe'
    configuration = root / 'tools' / 'capture' / 'allegro.cfg'
    if not executable.is_file() or not configuration.is_file():
        raise OperationError('Capture PCB netlisting requires pstswp.exe and allegro.cfg in ORCAD_ROOT.')
    dsn = dsn.resolve()
    started = time.monotonic()
    environment = {**os.environ, 'CDSROOT': str(root),
                   'PATH': str(tools) + os.pathsep + os.environ.get('PATH', '')}

    # pstswp can write back to its input DSN. Give it the exact saved bytes in
    # a private directory, away from the live project and its Capture lock.
    try:
        saved_design = dsn.read_bytes()
    except OSError as exc:
        raise OperationError('Could not read the saved Capture design. Save it in Capture and try again.') from exc
    revision = hashlib.sha256(saved_design).hexdigest()

    with tempfile.TemporaryDirectory(prefix='.capture-pcb-', dir=dsn.parent.parent) as temp:
        workspace = Path(temp)
        snapshot = workspace / dsn.name
        snapshot.write_bytes(saved_design)
        output = workspace / 'netlist'
        output.mkdir()
        command = [str(executable), '-pst', '-d', str(snapshot), '-n', str(output),
                   '-c', str(configuration), '-v', '3', '-l', '31', '-s', '',
                   '-j', 'PCB Footprint', '-hpath', 'HPathForCollision']
        try:
            process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                     timeout=180, env=environment, cwd=str(workspace))
        except subprocess.TimeoutExpired as exc:
            raise OperationError('Capture PCB netlisting timed out. Close other Capture exports and try again.') from exc
        except OSError as exc:
            raise OperationError('Could not start the Capture PCB netlister. Check the OrCAD installation.') from exc

        report_file = output / 'netlist.log'
        log = report_file.read_text(encoding='utf-8', errors='replace') if report_file.is_file() else ''
        errors = [line.strip() for line in log.splitlines() if ERROR_ENTRY.search(line)]
        missing = [name for name in ARTIFACTS if not (output / name).is_file() or not (output / name).stat().st_size]
        if process.returncode or not report_file.is_file() or errors or any(int(n) for n in ERROR_COUNT.findall(log)) or missing:
            details = '\n'.join(errors) or (log or (process.stderr + process.stdout).decode('utf-8', 'replace')).strip()
            if not details and missing:
                details = 'Missing ' + ', '.join(missing) + '.'
            raise OperationError('Capture PCB netlisting failed. ' + (details or 'Review footprint properties and try again.')[-1600:])
        text=(output/'pstxnet.dat').read_text(encoding='utf-8',errors='replace')
        nets=read_pstxnet(text)
        warnings=[line.strip() for line in log.splitlines() if re.search(r'\bWARNING\s*[:(]',line,re.I)]
        fidelity=None
        if review and revision==review['revision']:
            fidelity=audit_native(review['nets'],nets,review['physical_nets'])
            if not fidelity['passed']:
                affected=fidelity['missing_pins']+fidelity['extra_pins']+fidelity['regrouped_pins']
                examples=', '.join(f'{ref}.{pin}' for ref,pin in affected[:8])
                if not examples:
                    examples=', '.join(a+' → '+b for a,b in fidelity['name_readback']['renamed_nets'][:8])
                raise OperationError('Capture PCB netlist differs from the reviewed design'+(f' ({examples})' if examples else '')+'. Regenerate the exact-pin OrCAD design from the saved review.')
        elif review:
            warnings.insert(0,'Capture saved a newer design revision. This netlist describes that saved revision. Review any changes made in Capture.')
        # A verified output set refers to one exact saved design revision.
        destination = dsn.parent / 'pcb-netlist' / revision
        destination.mkdir(parents=True, exist_ok=True)
        for name in (*ARTIFACTS, 'netlist.log'):
            os.replace(output / name, destination / name)
        return {'filename':'pstxnet.dat','text':text,'nets':nets,'warnings':warnings,'fidelity':fidelity,
                'revision':revision,'files':list(ARTIFACTS),'seconds':round(time.monotonic()-started,3)}
