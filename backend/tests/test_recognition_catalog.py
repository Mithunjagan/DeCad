from pathlib import Path
import pytest
import json
import sqlite3
from app.recognition_catalog import correct_literal, pin_tables


def catalog(path, names):
    with sqlite3.connect(path) as connection:
        connection.executescript('CREATE TABLE metadata(key TEXT,value TEXT);'
                                 "INSERT INTO metadata VALUES('complete','1');"
                                 'CREATE TABLE names(normalized TEXT,package INTEGER);'
                                 'CREATE TABLE packages(id INTEGER,source TEXT,name TEXT,pins TEXT,parent TEXT);')
        for name in names:
            connection.execute('INSERT INTO names VALUES(?,1)',(name.upper(),))


def test_spelling_requires_one_unique_full_library_name(tmp_path):
    path=tmp_path/'catalog.sqlite';catalog(path,['LM317_TO-220','Wio-SX1262'])
    assert correct_literal('LM317_T0-220',path)=='LM317_TO-220'
    assert correct_literal('Wio-SX1262',path)=='Wio-SX1262'
    assert correct_literal('NewPart345',path)=='NewPart345'
    with sqlite3.connect(path) as connection:
        connection.execute('INSERT INTO names VALUES(?,1)',('LM3I7_T0-220',))
    assert correct_literal('LM317_T0-220',path)=='LM317_T0-220'
    assert correct_literal('LM318_TO-220',path)=='LM318_TO-220'


def test_pin_inheritance_preserves_numbers_and_does_not_choose_packages(tmp_path):
    path=tmp_path/'catalog.sqlite';catalog(path,['Child'])
    with sqlite3.connect(path) as connection:
        connection.execute('INSERT INTO packages VALUES(1,?,?,?,?)',('source','Child',json.dumps({'2':['OUT']}),'Parent'))
        connection.execute('INSERT INTO packages VALUES(2,?,?,?,?)',('source','Parent',json.dumps({'1':['IN']}),None))
    assert pin_tables('Child',path)[0]['pins']=={'1':['IN'],'2':['OUT']}
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE metadata SET value='0'")
    assert not pin_tables('Child',path)
    assert correct_literal('Ch1ld',path)=='Ch1ld'


def test_marking_snap_removes_one_extra_character_only_when_unique_and_package_fits(tmp_path):
    from app.recognition_catalog import snap_marking
    path = tmp_path / 'catalog.sqlite'
    with sqlite3.connect(path) as connection:
        connection.executescript('CREATE TABLE metadata(key TEXT,value TEXT);'
                                 "INSERT INTO metadata VALUES('complete','1');"
                                 'CREATE TABLE names(normalized TEXT,package INTEGER);'
                                 'CREATE TABLE packages(id INTEGER,source TEXT,name TEXT,pins TEXT,parent TEXT);')
        pins14 = json.dumps({str(i): ['x'] for i in range(1, 15)})
        connection.execute("INSERT INTO packages VALUES(1,'lib','74F10',?,NULL)", (pins14,))
        connection.execute("INSERT INTO packages VALUES(2,'lib','74F181',?,NULL)", (json.dumps({str(i): ['x'] for i in range(1, 25)}),))
        connection.executemany('INSERT INTO names VALUES(?,?)', [('74F10', 1), ('74F181', 2)])
    assert snap_marking('74F103', 6, path) == '74F10'          # extra digit removed
    assert snap_marking('74F103', 20, path) is None            # 14-pin package cannot hold pin 20
    assert snap_marking('74F161', 16, path) is None            # substitution (161 -> 181) is never made
    assert snap_marking('74F10', 6, path) is None              # exact names stay


def test_substitution_snap_needs_a_unique_fitting_name(tmp_path):
    from app.recognition_catalog import snap_marking
    path = tmp_path / 'catalog.sqlite'
    with sqlite3.connect(path) as connection:
        connection.executescript('CREATE TABLE metadata(key TEXT,value TEXT);'
                                 "INSERT INTO metadata VALUES('complete','1');"
                                 'CREATE TABLE names(normalized TEXT,package INTEGER);'
                                 'CREATE TABLE packages(id INTEGER,source TEXT,name TEXT,pins TEXT,parent TEXT);')
        pins = lambda n: json.dumps({str(i): ['x'] for i in range(1, n + 1)})
        connection.execute("INSERT INTO packages VALUES(1,'lib','74BCT2244',?,NULL)", (pins(20),))
        connection.execute("INSERT INTO packages VALUES(2,'lib','74F181',?,NULL)", (pins(24),))
        connection.execute("INSERT INTO packages VALUES(3,'lib','74F191',?,NULL)", (pins(16),))
        connection.executemany('INSERT INTO names VALUES(?,?)', [('74BCT2244', 1), ('74F181', 2), ('74F191', 3)])
    assert snap_marking('74BCI2244', 19, path) is None                                  # off unless asked
    assert snap_marking('74BCI2244', 19, path, substitutions=True) == '74BCT2244'
    assert snap_marking('74BCI2244', 24, path, substitutions=True) is None               # package cannot hold pin 24
    assert snap_marking('74F161', 16, path, substitutions=True) is None                  # two fitting names: ambiguous


def test_alias_snapshot_adds_names_to_existing_packages_without_touching_the_base(tmp_path):
    import importlib.util, hashlib
    spec = importlib.util.spec_from_file_location('build_alias_catalog', Path(__file__).resolve().parents[2] / 'tools/build_alias_catalog.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    base = tmp_path / 'base.sqlite'
    library = tmp_path / 'Counter.olb'; library.write_text('x')
    with sqlite3.connect(base) as connection:
        connection.executescript('CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);'
                                 "INSERT INTO metadata VALUES('complete','1');"
                                 'CREATE TABLE names(normalized TEXT,package INTEGER,UNIQUE(normalized,package));'
                                 'CREATE TABLE packages(id INTEGER PRIMARY KEY,source TEXT,name TEXT,pins TEXT,parent TEXT);')
        connection.execute('INSERT INTO packages VALUES(1,?,?,?,NULL)', (str(library.resolve()), '74F161A', '{"1": ["CLR"]}'))
        connection.execute("INSERT INTO names VALUES('74F161A',1)")
    before = hashlib.sha256(base.read_bytes()).hexdigest()
    aliases = tmp_path / 'aliases.tsv'
    aliases.write_text(f'{library}\t74F161A\t74F161\n{library}\tMISSING\t74X1\n')
    output = tmp_path / 'snapshot.sqlite'
    module.build(base, output, aliases)
    assert hashlib.sha256(base.read_bytes()).hexdigest() == before
    with sqlite3.connect(output) as connection:
        assert connection.execute("SELECT package FROM names WHERE normalized='74F161'").fetchall() == [(1,)]
        assert connection.execute("SELECT COUNT(*) FROM names WHERE normalized='74X1'").fetchone() == (0,)
    with pytest.raises(ValueError):
        module.build(base, output, aliases)                                              # never overwrites a snapshot
