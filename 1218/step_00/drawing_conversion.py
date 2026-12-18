"""Drawing workshop functions shared in behavior with the CLI probe."""
from collections import Counter
from pathlib import Path
import shutil
import subprocess
import tempfile

def execute(command, log):
    with log.open('w', encoding='utf-8') as output:
        try:
            result = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, timeout=300)
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(f'Converter exceeded five minutes. See {log}') from error
    if result.returncode:
        raise RuntimeError(f'Converter exited with code {result.returncode}. See {log}')

def convert_dwg(source, folder, args):
    destination = folder / 'drawing.dxf'
    log = folder / 'conversion.log'
    oda = args.oda_exe or shutil.which('ODAFileConverter')
    if not oda:
        candidates = list(Path('/Applications').glob('ODAFileConverter*.app/Contents/MacOS/ODAFileConverter'))
        oda = str(candidates[0]) if candidates else None
    if args.converter != 'libredwg' and oda:
        with tempfile.TemporaryDirectory(prefix='dwg-convert-') as temporary:
            incoming, outgoing = Path(temporary)/'in', Path(temporary)/'out'
            incoming.mkdir(); outgoing.mkdir()
            shutil.copy2(source, incoming/'source.dwg')
            execute([oda, str(incoming), str(outgoing), 'ACAD2018', 'DXF', '0', '1', '*.dwg'], log)
            outputs = [p for p in outgoing.iterdir() if p.suffix.lower() == '.dxf']
            if len(outputs) != 1:
                raise RuntimeError(f'ODA did not create one DXF. See {log}')
            shutil.copy2(outputs[0], destination)
        converter = 'ODA File Converter'
    else:
        if args.converter == 'oda':
            raise RuntimeError('Install ODA File Converter and pass --oda-exe /path/to/ODAFileConverter.')
        executable = shutil.which('dwg2dxf')
        if not executable:
            raise RuntimeError('Install ODA File Converter or LibreDWG (dwg2dxf).')
        execute([executable, '--as', 'r2018', '-y', '-o', str(destination), str(source)], log)
        converter = 'LibreDWG'
    if not destination.exists() or destination.stat().st_size < 10:
        raise RuntimeError(f'Conversion did not create a usable DXF. See {log}')
    return destination, converter

def load_dxf(path):
    try:
        import ezdxf
    except ImportError as error:
        raise RuntimeError('DXF saved, but ezdxf is missing. Install: python -m pip install "ezdxf>=1.3,<2"; then resume this run.') from error
    document = ezdxf.readfile(path)
    audit = document.audit()
    if audit.has_errors:
        raise ValueError('Converted DXF has unresolved structural errors. Check conversion.log or try ODA.')
    return document, [str(fix) for fix in audit.fixes]

def native_text(document):
    records = []
    visited = 0

    def visit(entity, name, path, depth=0):
        nonlocal visited
        visited += 1
        if visited > 1_000_000 or depth > 32:
            raise ValueError('Drawing exceeds the entity or nested-block limit.')
        kind = entity.dxftype()
        identity = path + '/' + (entity.dxf.get('handle') or str(visited))
        if kind == 'INSERT':
            for attribute in entity.attribs:
                visit(attribute, name, identity, depth + 1)
            # Resolve placed blocks, rather than extracting unused block definitions.
            for child in entity.virtual_entities():
                visit(child, name, identity, depth + 1)
        elif kind in {'TEXT', 'MTEXT', 'ATTRIB'}:
            text = entity.plain_text() if kind == 'MTEXT' else entity.dxf.get('text', '')
            if text.strip():
                records.append({'text': text.strip(), 'method': 'native', 'layout': name,
                                'entity_type': kind, 'entity_path': identity,
                                'layer': entity.dxf.get('layer', '0'),
                                'position': list(entity.dxf.get('insert', (0, 0, 0))),
                                'coordinate_system': 'DXF layout coordinates'})

    layouts = []
    for space in document.layouts:
        counts = Counter(e.dxftype() for e in space)
        layouts.append({'name': space.name, 'entities': sum(counts.values()), 'types': dict(counts)})
        for entity in space:
            visit(entity, space.name, space.name)
    return {'layouts': layouts, 'units_code': document.units, 'records': records,
            'warnings': ['Invisible, missing-font, external-reference, and proxy content may need CAD review.']}
