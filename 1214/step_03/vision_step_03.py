"""Independent Qwen extraction with a checkpoint after every request."""
from pathlib import Path
import streamlit as st
import ollama
import vision_llm
from vision_llm import transcribe, PROMPT
from vision_store import begin, finish, state, digest
from drawing_common import write_json

MODEL = 'qwen3-vl:8b-instruct'


def model_client():
    client = ollama.Client(timeout=600)
    models = client.list().model_dump(mode='json')['models']
    model = next((item for item in models if item.get('model') == MODEL), None)
    if not model:
        raise ValueError(f'Install the vision model first: ollama pull {MODEL}')
    if 'vision' not in client.show(MODEL).model_dump(mode='json').get('capabilities', []):
        raise ValueError('The selected Ollama model does not support images.')
    return client, model


def extract(record, client, model, progress=None):
    crops = state(record, 2)['data']['crops']
    config = {'model': MODEL, 'model_digest': model.get('digest'), 'answer_tokens': 2048,
              'prompt': PROMPT, 'code_sha256': digest(vision_llm.__file__),
              'images': {crop['id']: digest(crop['image']) for crop in crops}}
    value = begin(record, 3, config, resume=True)
    folder, results = Path(value['folder']), []
    try:
        for number, crop in enumerate(crops, 1):
            results.append(transcribe(client, crop, folder/'responses'/crop['id'], config))
            data = {'model': MODEL, 'results': results, 'total_tiles': len(crops),
                    'request_seconds': round(sum(row.get('seconds', 0) for row in results), 3)}
            write_json(folder/'results.json', data)
            complete = len(results) == len(crops) and all(r['status'] == 'completed' for r in results)
            finish(record, value, data, 'completed' if complete else 'partial')
            if progress:
                progress(number, len(crops))
    except Exception as error:
        finish(record, value, {'results': results, 'error': str(error)}, 'failed')
        raise
    return state(record, 3)


def render(record):
    st.header('03 · Read tiles with Qwen vision')
    st.write(f'{MODEL} transcribes each original tile independently. EasyOCR text is never included in its prompt. '
             'A request and raw response are saved for every tile.')
    st.caption('This can take several minutes. Retry resumes successful requests when the inputs, model and prompt match.')
    with st.expander('Transcription instruction'):
        st.text(PROMPT)
    if st.button('Run / resume vision extraction', type='primary'):
        client, model = model_client()
        bar = st.progress(0, text='Starting vision extraction…')
        extract(record, client, model, lambda done,total: bar.progress(done/total, text=f'Tile {done}/{total}'))
    saved = state(record, 3)
    if saved['status'] in {'pending', 'stale'}:
        return
    data = saved.get('data', {})
    results = data.get('results', [])
    completed = sum(row['status'] == 'completed' for row in results)
    st.write(f"{completed}/{data.get('total_tiles', len(results))} tiles completed · {saved['status']}")
    if data.get('error'):
        st.error(data['error'])
    if saved['status'] != 'completed':
        st.warning('Some requests are unfinished or failed. Use Run / resume to retry. Step 04 requires all tiles.')
    st.caption('Completion means valid output was received. It does not certify transcription accuracy.')
    for row in results:
        with st.expander(f"Tile {row['tile_number']} · {row['status']}"):
            st.image(row['image'], width='stretch')
            if row['status'] == 'completed':
                st.json(row['transcription'])
            else:
                st.error(row.get('error', 'Incomplete request'))
