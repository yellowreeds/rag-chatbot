"""Resolve explicit file references before ranking passage content."""
from pathlib import Path
import re
import unicodedata


def normalized(text):
    return unicodedata.normalize('NFC',text).casefold()


def referenced_documents(text, documents):
    found=set()
    normalized_text=normalized(text)
    for identifier,document in documents.items():
        names={document['name'],document.get('original_name',document['name'])}
        for name in names:
            # DWG questions commonly omit the suffix but keep the full drawing ID.
            aliases={name}
            if Path(name).suffix.casefold()=='.dwg':
                aliases.add(Path(name).stem)
            if any(re.search(r'(?<![a-z0-9_.-])'+re.escape(normalized(alias))+r'(?![a-z0-9_-]|\.[a-z0-9])',
                             normalized_text) for alias in aliases):
                found.add(identifier)
    return found


def scope_index(question, rewritten, index, documents):
    explicit_ids=referenced_documents(question,documents)
    has_filename=bool(re.search(r'\.(?:pdf|docx|xlsx|hwpx|hwp|txt|png|jpe?g|dwg)\b',question,re.I))
    if not explicit_ids and has_filename:
        return {**index,'records':[]},{},'',{'mode':'unresolved_file','document_ids':[]}
    ids=explicit_ids or referenced_documents(rewritten,documents)
    if not ids:
        return index,documents,rewritten,{'mode':'all_documents','document_ids':[]}
    scoped={identifier:documents[identifier] for identifier in ids}
    records=[record for record in index['records'] if record['document_id'] in ids]
    content_query=rewritten
    # File names select documents; their incidental words should not dominate BM25.
    for document in scoped.values():
        for name in {document['name'],document.get('original_name',document['name'])}:
            content_query=re.sub(re.escape(name),' ',content_query,flags=re.I)
    content_query=' '.join(content_query.split()) or question
    return {**index,'records':records},scoped,content_query,{
        'mode':'named_files','document_ids':sorted(ids),'names':[scoped[key]['name'] for key in sorted(ids)]}


def title_sources(question, index, documents):
    if not re.search(r'\btitle\b|제목',question,re.I):
        return []
    first={}
    for record in index['records']:
        identifier=record['document_id']
        if identifier not in first or record['chunk']<first[identifier]['chunk']:
            first[identifier]=record
    return [{**{key:value for key,value in record.items() if key!='embedding'},
             'name':documents[identifier]['name'],'score':0.0,'selection_reason':'Opening passage for title question'}
            for identifier,record in first.items()]
