"""Record repeatable document-answer checks outside the product UI."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter

from context_selection import build_request, INPUT_BUDGET
from diagnostics import log_error
from drawing_common import write_json
from grounded_answers import grounded_answer
from indexing import load_index
from llm import MODEL
from memory import estimate_tokens
from pipeline import retrieve
from workspace import library_state
from vision_extraction import MODEL as VISION_MODEL

BASE=Path(__file__).resolve().parent


def read_questions(path):
    data=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data,list) or not data:
        raise ValueError('The question file must contain a nonempty JSON list.')
    identifiers=set()
    for item in data:
        if not isinstance(item,dict) or not isinstance(item.get('id'),str) or not item['id'].strip():
            raise ValueError('Each check needs a nonempty string id.')
        if item['id'] in identifiers:
            raise ValueError('Question ids must be unique.')
        identifiers.add(item['id'])
        if not isinstance(item.get('question'),str) or not item['question'].strip():
            raise ValueError('Each check needs a question.')
        if 'conversation' in item and (not isinstance(item['conversation'],str) or not item['conversation'].strip()):
            raise ValueError('Conversation groups must be nonempty strings.')
        if not isinstance(item.get('evidence_terms',[]),list) or any(
                not isinstance(term,str) or not term.strip() for term in item.get('evidence_terms',[])):
            raise ValueError('Evidence terms must be nonempty strings in a list.')
    return data


def run_validation(questions=None, progress=None):
    state=library_state()
    report={'created_utc':datetime.now(timezone.utc).isoformat(),'chat_model':MODEL,'vision_model':VISION_MODEL,
            'readiness':{'files':len(state['documents']),'prepared':state['prepared'],
                         'searchable':len(state['ready_ids']),'library_errors':state['errors'],
                         'search_ready':bool(state['index'])},
            'questions_sha256':hashlib.sha256(json.dumps(questions or [],ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
            'results':[], 'manual_review':'PENDING',
            'note':'Evidence-term matches and source checks do not grade answer correctness.'}
    if not state['index'] or state['errors']:
        report['status']='not_ready'
        return report
    index,_=load_index()
    report['index_fingerprint']=index['fingerprint']
    report['embedding_model']=index['model']
    report['pending_files']=[doc['name'] for doc in state['documents'] if not doc['chunks']]
    histories={}
    for position,check in enumerate(questions or [],1):
        if progress:
            progress(position-1,len(questions),check['question'])
        started=perf_counter()
        row={'id':check['id'],'question':check['question'],'manual_review':'PENDING',
             'review_guidance':check.get('review','Verify answer and citations against the original source.')}
        group=check.get('conversation')
        history=histories.get(group,[]) if group else []
        request=[{'role':'system','content':'Use document evidence only.'},*history[-6:],
                 {'role':'user','content':check['question']}]
        try:
            matches,trace=retrieve(check['question'],request)
            grounded,sources=build_request(request,matches)
            if estimate_tokens(grounded)>INPUT_BUDGET:
                raise ValueError('The answer request exceeds its input budget.')
            if sources:
                answer,checks=grounded_answer(grounded,sources,check['question'],
                                             resolved_question=trace.get('search_query'))
            else:
                answer='No supporting passages were found.'
                checks={'method':'no_sources'}
            evidence='\n'.join(source['text'] for source in sources).casefold()
            row.update(answer=answer,sources=sources,answer_checks=checks,retrieval_trace=trace,
                       evidence_term_presence={term:term.casefold() in evidence for term in check.get('evidence_terms',[])},
                       status='completed')
            if group:
                histories[group]=history+[{'role':'user','content':check['question']},
                                          {'role':'assistant','content':answer}]
        except Exception as error:
            log_error('final_validation',error,check_id=check['id'])
            row.update(status='error',error_type=type(error).__name__,error=str(error))
        row['seconds']=round(perf_counter()-started,3)
        report['results'].append(row)
        if progress:
            progress(position,len(questions),check['question'])
    report['status']=('completed_with_errors' if any(row['status']=='error' for row in report['results'])
                      else 'completed_with_pending_files' if report['pending_files']
                      else 'recorded_for_review' if questions else 'ready')
    return report


def save_report(report):
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    destination=BASE/'data'/'validation'/f'final_{stamp}.json'
    write_json(destination,report)
    from material_capture import capture
    capture('validation',report,stage=5)
    return destination


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--questions',type=Path,default=BASE/'validation_questions.json')
    parser.add_argument('--check-only',action='store_true',help='Inspect local readiness without running questions or model calls.')
    args=parser.parse_args()
    questions=None if args.check_only else read_questions(args.questions)
    report=run_validation(questions)
    destination=save_report(report)
    print(f"Status: {report['status']}\nSaved: {destination}")
    return 1 if report['status'] in {'not_ready','completed_with_errors'} else 0


if __name__=='__main__':
    raise SystemExit(main())
