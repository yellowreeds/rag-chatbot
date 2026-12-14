"""The selected workshop stage survives widget reruns."""
from importlib import import_module
import streamlit as st
from drawing_store import drawings, read_drawing
from vision_store import source_key, state

TITLES = {1: 'Preserve the OCR baseline', 2: 'Prepare broad image tiles',
          3: 'Read tiles with Qwen vision', 4: 'Compare OCR and vision', 5: 'Use the text in RAG'}


def vision_page(checkpoint):
    st.title('Vision comparison')
    st.write('Use the same drawing to compare last week’s OCR with independent vision extraction.')
    items, errors = drawings()
    for error in errors:
        st.warning(error)
    if not items:
        st.info('Add a DWG in Drawings first. Convert it, render its layouts, and confirm the preview.')
        return
    options = {item['id']: item for item in items}
    if st.session_state.get('vision_drawing') not in options:
        st.session_state.vision_drawing = next(iter(options))
    identifier = st.selectbox('Drawing to compare', list(options), key='vision_drawing',
                              format_func=lambda key: options[key]['name'])
    record = read_drawing(identifier)
    stages = list(range(1, checkpoint+1))
    if st.session_state.get('vision_stage') not in stages:
        st.session_state.vision_stage = 1
    selected = st.radio('Workshop step', stages, horizontal=True, key='vision_stage',
                         format_func=lambda number: f'{number:02} · {TITLES[number]}')
    try:
        source_key(record)
        if selected > 1 and state(record, selected-1)['status'] != 'completed':
            st.info(f'Finish this week’s Step {selected-1:02} first.')
            return
        import_module(f'vision_step_{selected:02}').render(record)
    except Exception as error:
        st.error(f'This step could not finish: {error}')
        st.caption('Saved originals and earlier artifact folders have been kept. Correct the issue, then retry.')
