"""Keep real checkpoint outputs and their source images for later slide authoring."""
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import shutil
from uuid import uuid4

BASE=Path(__file__).resolve().parent
STAGE=None


def set_stage(stage):
    global STAGE
    STAGE=int(stage)


def _summary(kind, data):
    lines=[f'# {kind.replace("_"," ").title()}', '']
    if data.get('name'):
        lines.extend([f"File: {data['name']}",''])
    if data.get('question'):
        lines.extend(['## Question',str(data['question']),''])
    if data.get('answer'):
        lines.extend(['## Answer',str(data['answer']),''])
    if kind=='error':
        lines.extend(['## Recorded failure',str(data.get('event','')),str(data.get('error','')),''])
    if data.get('text'):
        lines.extend(['## Extracted text',str(data['text'])[:6000],''])
    if data.get('chunks'):
        lines.extend([f"Passages: {len(data['chunks'])}",''])
        for chunk in data['chunks'][:3]:
            lines.extend([f"### Passage {chunk.get('number','')}",chunk['text'],''])
    trace=data.get('trace',data)
    if isinstance(trace,dict) and trace.get('search_query'):
        lines.extend(['## Search query',trace['search_query'],''])
    sources=data.get('sources',trace.get('selected',[]) if isinstance(trace,dict) else [])
    for number,source in enumerate(sources,1):
        lines.extend([f"## Source {number}: {source.get('name','')}",
                      str(source.get('sheet') or source.get('page') or ''),source.get('text',''),''])
    for row in data.get('results',[]):
        lines.extend([f"## {row.get('id','Question')}",row.get('question',''),'',
                      row.get('answer',row.get('error','No answer recorded.')),'',
                      f"Execution: {row.get('status','')} | Seconds: {row.get('seconds','')}",''])
    if kind in {'processing','index'}:
        lines.extend(['## Processing summary','```json',json.dumps(data,ensure_ascii=False,indent=2),'```',''])
    return '\n'.join(lines)


def capture(kind, data, stage=None):
    """Best-effort export: capture failure must not lose prepared data or answers."""
    selected=stage if stage is not None else STAGE
    if selected not in range(1,6):
        return None
    folder=None
    try:
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        folder=BASE/'materials'/f'step_{selected:02}'/(stamp+'_'+kind+'_'+uuid4().hex[:8])
        folder.mkdir(parents=True)
        images={}
        def portable(value,key=''):
            if isinstance(value,dict):
                return {k:portable(v,k) for k,v in value.items() if k not in {'embedding','embeddings'}}
            if isinstance(value,list):
                return [portable(item,key) for item in value]
            if isinstance(value,Path):
                value=str(value)
            if isinstance(value,str) and key in {'image','tile_image','preview'}:
                source=Path(value).resolve()
                if source.is_relative_to((BASE/'data').resolve()) and source.suffix.lower() in {'.png','.jpg','.jpeg'} and source.is_file():
                    if str(source) not in images:
                        digest=hashlib.sha256(source.read_bytes()).hexdigest()
                        relative='images/'+digest+source.suffix.lower()
                        target=folder/relative;target.parent.mkdir(exist_ok=True)
                        if not target.exists():shutil.copy2(source,target)
                        images[str(source)]=relative
                    return images[str(source)]
            return value
        payload=portable(data)
        record={'step':selected,'kind':kind,'recorded_utc':datetime.now(timezone.utc).isoformat(),
                'provenance':'Captured from a real application action, not a generated example.',
                'data':payload,'source_images':sorted(set(images.values())),
                'code_sha256':{path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(BASE.glob('*.py'))}}
        (folder/'result.json').write_text(json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
        summary=_summary(kind,payload)
        if record['source_images']:
            summary+='\n## Source images\n\n'+'\n\n'.join(f'![Source image]({path})' for path in record['source_images'])+'\n'
        (folder/'summary.md').write_text(summary,encoding='utf-8')
        return folder
    except Exception:
        if folder is not None and folder.is_dir():
            shutil.rmtree(folder,ignore_errors=True)
        logging.getLogger(__name__).warning('Could not save slide material; the main action is unaffected.',exc_info=True)
        return None
