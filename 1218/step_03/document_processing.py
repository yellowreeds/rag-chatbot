"""Prepare every supported file in one library, then refresh the existing RAG index."""
import base64
import hashlib
from pathlib import Path

import storage
import indexing
from chunking import chunk_document
from ocr import extract_pages
from drawing_common import inspect_dwg, read_json, write_json
from drawing_store import DATA as DRAWINGS, drawing_folder
from drawing_vision import process_drawing
from diagnostics import log_event, log_error
from material_capture import capture
from text_quality import CHUNK_VERSION


def drawing_record(document):
    content=base64.b64decode(document['content'],validate=True)
    folder=drawing_folder(document['id'])
    with storage.write_lock():
        folder.mkdir(parents=True,exist_ok=True)
        source=folder/'source.dwg'
        if not source.exists():
            source.write_bytes(content)
        info=inspect_dwg(source)
        if info['sha256']!=hashlib.sha256(content).hexdigest():
            raise ValueError('The saved drawing original differs from this document. Upload it again.')
        record={'id':document['id'],'name':document['name'],'source':str(source),'sha256':info['sha256']}
        write_json(folder/'drawing.json',record)
    return record


def drawing_pages(result, identifier):
    if result.get('status')!='completed':
        raise ValueError('The drawing has not finished processing.')
    pages=[]
    for layout in result['pages']:
        for tile in layout['tiles']:
            text='\n'.join(row['text'] for row in tile['readings'] if row['text'].strip())
            if not text:
                continue
            pages.append({'page':None,'sheet':f"{layout['layout']} · tile {tile['tile']}",
                          'text':text,'method':'Qwen vision','drawing_id':identifier,
                          'tile':tile['tile'],'tile_image':tile['image'],'tiles':[tile],
                          'review_status':'UNREVIEWED'})
    return pages


def save_prepared(document, pages, size=150, overlap=30, **extra):
    updated={**document,**extra,'pages':pages,'text':'\n\n'.join(page['text'] for page in pages),
             'chunk_size':size,'overlap':overlap,'chunk_version':CHUNK_VERSION}
    updated['chunks']=chunk_document(updated,size,overlap)
    storage.write_document(updated,document)
    log_event('document_prepared',document_id=document['id'],name=document['name'],chunks=len(updated['chunks']))
    capture('prepared_document',{key:updated[key] for key in
        ('id','name','original_name','text','pages','chunks','chunk_size','overlap') if key in updated})
    return updated


def prepare_document(document, force_vision=False, size=150, overlap=30):
    if not 0<=overlap<size:
        raise ValueError('Overlapping words must be fewer than words per passage.')
    if Path(document['original_name']).suffix.lower()=='.dwg':
        record=drawing_record(document)
        result=process_drawing(record)
        pages=drawing_pages(result,record['id'])
        return save_prepared(document,pages,size,overlap,drawing_id=record['id'])
    pages=extract_pages(document['original_name'],base64.b64decode(document['content'],validate=True),force_vision)
    return save_prepared(document,pages,size,overlap)


def refresh_search():
    documents=indexing.current_documents()
    if not any(doc['chunks'] for doc in documents):
        with storage.write_lock():
            indexing.INDEX_FILE.unlink(missing_ok=True)
        return False
    try:
        indexing.load_index()
    except (ValueError,OSError,KeyError,TypeError):
        indexing.build_index()
    return True


def process_library(progress=None):
    report={'processed':0,'failed':[],'indexed':False,'search_error':False}
    paths=sorted(storage.DATA.glob('*.json'))
    for number,path in enumerate(paths,1):
        name=path.stem
        try:
            document=storage.read_document(path.stem)
            name=document['name']
            if not document['chunks']:
                if progress:
                    progress(name,number,len(paths))
                prepare_document(document)
                report['processed']+=1
            elif document.get('chunk_version') != CHUNK_VERSION:
                # Reuse the saved extraction; no Qwen request is needed.
                pages = document.get('pages')
                if pages is None:
                    pages = [{'page':None,'text':document['text'],'method':'Saved text'}]
                save_prepared(document,pages,document.get('chunk_size') or 150,
                              document.get('overlap') if document.get('overlap') is not None else 30)
                report['processed']+=1
        except Exception as error:
            log_error('document_processing',error,document=name)
            report['failed'].append(name)
    try:
        if progress:
            progress('Updating search',len(paths),len(paths))
        report['indexed']=refresh_search()
    except Exception as error:
        log_error('automatic_index',error)
        report['search_error']=True
    documents=[]
    for path in paths:
        try:
            documents.append(storage.read_document(path.stem))
        except (OSError,ValueError,KeyError,TypeError):
            continue
    capture('processing',{**report,'files':len(documents),
        'documents':[{'name':doc['name'],'passages':len(doc['chunks'])} for doc in documents]})
    return report


def delete_from_library(document):
    storage.delete_document(document)
    try:
        refresh_search()
    except Exception as error:
        log_error('index_after_delete',error,document_id=document['id'])


def import_saved_drawings():
    """One-time copy into the unified library; keep originals and prior extraction artifacts."""
    known={hashlib.sha256(base64.b64decode(doc['content'],validate=True)).hexdigest()
           for doc in indexing.current_documents() if Path(doc['original_name']).suffix.lower()=='.dwg'}
    imported=0
    for path in sorted(DRAWINGS.glob('*/drawing.json')):
        try:
            record=read_json(path)
            source=path.parent/'source.dwg'
            info=inspect_dwg(source)
            if info['sha256']!=record['sha256']:
                raise ValueError('The saved original changed.')
            if storage.record_path(record['id']).exists() or info['sha256'] in known:
                continue
            document={'id':record['id'],'name':record['name'],'original_name':record['name'],
                      'content':base64.b64encode(source.read_bytes()).decode(),
                      'text':'','chunks':[],'chunk_size':None,'overlap':None}
            storage.write_document(document)
            imported+=1
            known.add(info['sha256'])
            previous=path.parent/'vision_result.json'
            if previous.exists():
                result=read_json(previous)
                if result.get('status')=='completed' and result.get('source_sha256')==info['sha256']:
                    save_prepared(document,drawing_pages(result,record['id']),drawing_id=record['id'])
        except Exception as error:
            log_error('drawing_library_import',error,drawing_folder=path.parent.name)
    return imported
