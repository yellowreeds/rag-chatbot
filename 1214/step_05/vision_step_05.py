"""Keep retrieval and the answer model fixed; switch the extracted evidence only."""
from pathlib import Path
from uuid import uuid4
import streamlit as st
from drawing_common import read_json, write_json
from indexing import build_index, load_index
from llm import MODEL
from vision_rag import activate, check_active
from vision_store import execute, state, root


def ask(record, prompt):
    from rag import answer_from_documents
    document = check_active(record)
    index, _ = load_index()
    if {r['document_id'] for r in index['records']} != {document['id']}:
        raise ValueError('For this controlled test, use a working folder containing only this drawing transcription '
                         'in Documents. General Chat can still search your full library.')
    request = [{'role': 'system', 'content': 'Answer using the supplied evidence. Do not infer drawing dimensions.'},
               {'role': 'user', 'content': prompt}]
    answer, actual_request, sources = answer_from_documents(request, prompt)
    result = {'question': prompt, 'answer': answer, 'sources': sources,
              'request': actual_request, 'trace': st.session_state.get('retrieval_trace'),
              'method': document['extraction_method'], 'answer_model': MODEL,
              'index_fingerprint': index['fingerprint'], 'review_status': 'UNREVIEWED'}
    path = root(record)/'rag_tests'/f'{uuid4().hex}.json'
    write_json(path, result)
    return str(path)


def render(record):
    st.header('05 · Use the extracted text in RAG')
    st.write('Activate one transcription, build the index, and ask a question. Repeat with the other method using '
             'the same question. The answer model, embedding model and retrieval pipeline stay unchanged.')
    st.warning('These are unreviewed readings. RAG can repeat extraction errors; it cannot establish that a dimension is correct.')
    method = st.radio('Extraction to activate', ['EasyOCR', 'Qwen'], horizontal=True, key='rag_extraction_method')
    st.caption('One library document is reused per drawing. Switching replaces its active text; both original extraction results are kept.')
    if st.button('Activate transcription', type='primary'):
        execute(record, 5, lambda folder: activate(record, method))
        st.success('Transcription prepared. Build the index next.')
    saved = state(record, 5)
    if saved['status'] != 'completed':
        return
    document = check_active(record)
    st.write('Active extraction: **' + document['extraction_method'] + '**')
    if method != document['extraction_method']:
        st.info('Changing the selection alone does not activate it. Choose Activate transcription to switch.')
    if st.button('Build index for active documents'):
        with st.spinner('Building the existing bge-m3 index…', show_time=True):
            build_index()
        st.success('Index ready. You can use Chat or the fresh-question test below.')
    st.caption('Only text labels are indexed. The model does not inspect the source images during RAG answering. '
               'Tile images remain available for human verification. Native CAD text is not mixed into this OCR/vision experiment.')
    with st.form('vision_rag_test'):
        prompt = st.text_input('Same question for both methods', value='List the diameter labels shown in the drawing.')
        submitted = st.form_submit_button('Ask with a fresh context')
    if submitted:
        if not prompt.strip():
            st.warning('Enter a question first.')
        else:
            with st.spinner('Retrieving passages and answering…', show_time=True):
                st.session_state[f'vision_rag_result_{record["id"]}'] = ask(record, prompt.strip())
    st.caption('Suggested tests: diameter labels; radius labels containing Max; an unsupported material question. '
               'The controlled test requires only this transcription in the document library and never uses conversation memory.')
    result_path = st.session_state.get(f'vision_rag_result_{record["id"]}')
    if result_path and Path(result_path).exists():
        result = read_json(result_path)
        st.caption(f"Saved result · {result['method']} · answer model {result['answer_model']}")
        from ui import show_transcript
        show_transcript([{'role': 'user', 'content': result['question']},
                         {'role': 'assistant', 'content': result['answer'], 'sources': result['sources']}])
        st.download_button('Download this answer and evidence', Path(result_path).read_bytes(), 'drawing-rag-test.json')
    with st.expander('Saved before / after answers'):
        paths = sorted((root(record)/'rag_tests').glob('*.json'), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in paths[:20]:
            result = read_json(path)
            st.write(f"**{result['method']}** · {result['question']}")
            st.text(result['answer'])
            st.download_button('Download result JSON', path.read_bytes(), path.name, key=f'answer_{path.stem}')
