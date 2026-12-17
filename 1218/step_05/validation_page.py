"""Readable final checks; detailed diagnostics remain in local JSON reports."""
import json
from pathlib import Path

import streamlit as st

from diagnostics import log_error
from final_validation import read_questions, run_validation, save_report
from workspace import library_state

BASE=Path(__file__).resolve().parent


def result_rows(report):
    rows=[]
    for result in report.get('results',[]):
        terms=result.get('evidence_term_presence',{})
        evidence=('Not configured' if not terms else 'All expected terms found' if all(terms.values())
                  else 'Missing: '+', '.join(term for term,found in terms.items() if not found))
        failed=result.get('status')=='error'
        method=result.get('answer_checks',{}).get('method')
        outcome=('Could not complete' if failed else 'Could not verify' if method=='unverified_answer' else 'Insufficient evidence' if method in {
            'missing_evidence','insufficient_dimension_evidence','no_sources'} else 'Answer recorded')
        rows.append({'Question':result['question'],'Answer':result.get('answer','No answer was recorded.'),
                     'Result':outcome,'Sources':len(result.get('sources',[])),
                     'Time (s)':result.get('seconds',0),'Evidence check':evidence})
    return rows


def latest_report():
    paths=sorted((BASE/'data'/'validation').glob('final_*.json'),reverse=True)
    if not paths:
        return None
    try:
        report=json.loads(paths[0].read_text(encoding='utf-8'))
        if not isinstance(report,dict) or not isinstance(report.get('results'),list):
            raise ValueError('Invalid saved report.')
        return report
    except (OSError,ValueError) as error:
        log_error('validation_report_read',error)
        st.warning('The last report could not be opened. Run validation to record a new one.')
        return None


def validation_page():
    st.title('Validation')
    st.write('Run the same questions and review how the chatbot answers with your current documents.')
    st.caption('This checks answers using prepared files. It does not re-read documents or change your saved chat.')
    state=library_state()
    ready=bool(state['index']) and not state['errors']
    if not ready:
        st.info('Prepare your files in Documents before running validation.')
    if st.button('Run validation',type='primary',disabled=not ready):
        try:
            questions=read_questions(BASE/'validation_questions.json')
            bar=st.progress(0,text='Starting validation…')
            def update(done,total,question):
                bar.progress(done/total if total else 0,text=f'{done}/{total} questions completed · {question}')
            with st.spinner('Checking document answers. This may take a few minutes…',show_time=True):
                report=run_validation(questions,progress=update)
                save_report(report)
            st.session_state.final_validation_report=report
            bar.empty()
        except Exception as error:
            log_error('validation_ui',error)
            st.error('Validation could not finish or be saved. Check Ollama and the question file, then try again.')
    report=st.session_state.get('final_validation_report')
    if report is None:
        report=latest_report()
    if report is None:
        st.info('Choose Run validation to see the answers and results here.')
        return
    st.subheader('Latest results')
    st.caption(f"Recorded: {report.get('created_utc','Unknown time')} · Detailed results are saved locally as JSON.")
    results=report.get('results',[])
    if report.get('status')=='not_ready':
        st.warning('This run could not start because document search was not ready.')
    if report.get('pending_files'):
        st.warning('Some files were not prepared in this run. Process them in Documents and run validation again.')
    if not results:
        st.info('This report contains a readiness check only. Run validation to record answers.')
        return
    complete=sum(row.get('status')=='completed' for row in results)
    a,b,c=st.columns(3)
    a.metric('Questions completed',f'{complete}/{len(results)}')
    b.metric('Errors',len(results)-complete)
    c.metric('Total time',f"{sum(row.get('seconds',0) for row in results):.1f} s")
    st.dataframe(result_rows(report),hide_index=True,width='stretch',
                 column_config={'Question':st.column_config.TextColumn(width='large'),
                                'Answer':st.column_config.TextColumn(width='large')})
    st.caption('“Answer recorded” means execution completed. It is not a correctness score. Evidence checks only look for configured terms in retrieved passages.')
    st.subheader('Review answers and sources')
    from ui import show_transcript
    for row in results:
        with st.expander(row['question']):
            if row.get('status')=='error':
                st.warning('This question could not be completed. Check Ollama and retry validation. Technical details were saved in the report.')
            else:
                show_transcript([{'role':'assistant','content':row.get('answer',''),
                                  'sources':row.get('sources',[])}])
            st.caption('Review: '+row.get('review_guidance','Compare this answer with the original source.'))
