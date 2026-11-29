import os, shutil, subprocess

if os.name == 'nt':
    # The Tesseract installer (winget UB-Mannheim.TesseractOCR) does not add itself to PATH.
    _program_dirs = [os.getenv(k, '') for k in ('ProgramFiles', 'ProgramFiles(x86)')]
    for _dir in (os.getenv('TESSERACT_DIR', ''), *(os.path.join(p, 'Tesseract-OCR') for p in _program_dirs if p)):
        if not shutil.which('tesseract') and _dir and os.path.isfile(os.path.join(_dir, 'tesseract.exe')):
            os.environ['PATH'] = _dir + os.pathsep + os.environ.get('PATH', '')

    # The server runs without a console (pythonw), so every console tool it calls (tclsh, tesseract,
    # kicad-cli, tasklist, ...) would otherwise pop up its own terminal window.
    _popen_init = subprocess.Popen.__init__

    def _no_console_window(self, *args, creationflags=0, **kwargs):
        _popen_init(self, *args, creationflags=creationflags | subprocess.CREATE_NO_WINDOW, **kwargs)

    subprocess.Popen.__init__ = _no_console_window
