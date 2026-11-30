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


ARTIFACTS = ('pstchip.dat', 'pstxprt.dat', 'pstxnet.dat')
ERROR_ENTRY = re.compile(r'\b(?:ERROR|FATAL)\s*[:(]', re.I)
ERROR_COUNT = re.compile(r'(\d+)\s+errors?\b', re.I)


def generate(dsn):
    root = orcad_root()
    if root is None:
        raise OperationError('Set ORCAD_ROOT to an installed OrCAD Capture before generating the PCB netlist.')
    tools = root / 'tools' / 'bin'
    executable = tools / 'pstswp.exe'
    configuration = root / 'tools' / 'capture' / 'allegro.cfg'
    if not executable.is_file() or not configuration.is_file():
        raise OperationError('Capture PCB netlisting requires pstswp.exe and allegro.cfg in ORCAD_ROOT.')
    dsn = dsn.resolve()
    original_hash = hashlib.sha256(dsn.read_bytes()).hexdigest()
    started = time.monotonic()
    environment = {**os.environ, 'CDSROOT': str(root),
                   'PATH': str(tools) + os.pathsep + os.environ.get('PATH', '')}

    with tempfile.TemporaryDirectory(prefix='capture-pcb-', dir=dsn.parent) as temp:
        output = Path(temp)
        command = [str(executable), '-pst', '-d', str(dsn), '-n', str(output),
                   '-c', str(configuration), '-v', '3', '-l', '31', '-s', '',
                   '-j', 'PCB Footprint', '-hpath', 'HPathForCollision']
        try:
            process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                     timeout=180, env=environment, cwd=str(dsn.parent))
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
        if hashlib.sha256(dsn.read_bytes()).hexdigest() != original_hash:
            raise OperationError('The Capture design changed during netlisting. Save it and generate the netlist again.')

        # A verified output set refers to one exact saved design revision.
        destination = dsn.parent / 'pcb-netlist' / original_hash
        destination.mkdir(parents=True, exist_ok=True)
        for name in (*ARTIFACTS, 'netlist.log'):
            os.replace(output / name, destination / name)
        return {'filename': 'pstxnet.dat',
                'text': (destination / 'pstxnet.dat').read_text(encoding='utf-8', errors='replace'),
                'files': list(ARTIFACTS), 'seconds': round(time.monotonic() - started, 3)}
