"""Convert and render a DWG, then read its layouts through the shared Qwen service."""
from pathlib import Path
from types import SimpleNamespace

from drawing_common import inspect_dwg, read_json, write_json
from drawing_conversion import convert_dwg, load_dxf
from drawing_render import render_layouts
from drawing_store import drawing_folder
from vision_extraction import VisionExtractor, MODEL
from diagnostics import log_event


def process_drawing(record, extractor=None):
    import pymupdf
    # Use the current workspace copy, even if last week's metadata contains an old absolute path.
    source = drawing_folder(record['id'])/'source.dwg'
    info = inspect_dwg(source)
    if info['sha256'] != record['sha256']:
        raise ValueError('This drawing changed. Upload it again.')
    folder = source.parent/'qwen_extraction'/info['sha256']
    folder.mkdir(parents=True,exist_ok=True)
    converted = folder/'conversion'; converted.mkdir(exist_ok=True)
    previews = folder/'previews'; previews.mkdir(exist_ok=True)
    reader = extractor or VisionExtractor()
    result_path = source.parent/'vision_result.json'
    status_path = source.parent/'vision_status.json'
    write_json(status_path,{'status':'processing','source_sha256':info['sha256'],'model':MODEL})
    try:
        dxf = converted/'drawing.dxf'
        if not dxf.exists():
            dxf,tool = convert_dwg(source,converted,SimpleNamespace(converter='auto',oda_exe=None))
        document,fixes = load_dxf(dxf)
        render_path = previews/'renderings.json'
        rendered = read_json(render_path) if render_path.exists() else render_layouts(document,previews)
        write_json(render_path,rendered)
        pages=[]
        for item in rendered['layouts']:
            with pymupdf.open(item['pdf']) as pdf:
                extracted = reader.pdf_page(pdf[0],{'name':record['name'],'layout':item['layout']},tiled=True)
            pages.append({'layout':item['layout'],'preview':item['preview'],**extracted})
        result={'status':'completed','model':MODEL,'source_sha256':info['sha256'], 'pages':pages,
                'text':'\n\n'.join(f"[{p['layout']}]\n{p['text']}" for p in pages), 'review_status':'UNREVIEWED'}
        write_json(result_path,result)
        write_json(status_path,{'status':'completed'})
        log_event('drawing_processed', drawing_id=record['id'], layouts=len(pages), audit_fixes=fixes)
        from material_capture import capture
        capture('drawing_extraction',{'name':record['name'],**result})
        return result
    except Exception:
        write_json(status_path,{'status':'failed','source_sha256':info['sha256'],'model':MODEL})
        raise
    finally:
        # The converter and renderer write text logs; archive them as diagnostic JSON.
        for path in (converted/'conversion.log',previews/'render.log'):
            if path.exists():
                log_event('drawing_tool_output',drawing_id=record['id'],tool=path.stem,
                          output=path.read_text(encoding='utf-8',errors='replace'))
                path.unlink()
