"""Inspect the exact broad tiles that will be sent to Qwen."""
import streamlit as st
from drawing_store import saved_step
from vision_store import execute, state
from vision_tiles import prepare_tiles


def render(record):
    st.header('02 · Prepare broad image tiles')
    st.write('Split the verified rendering at 300 DPI into 1600-pixel tiles with 200-pixel overlap. '
             'Each original tile will be one Qwen request. No tight-region detection or extra rotations are used.')
    if st.button('Prepare and verify tiles', type='primary'):
        with st.spinner('Preparing identical source tiles…'):
            execute(record, 2, lambda folder: {'crops': prepare_tiles(
                saved_step(record, 3)['data'], state(record, 1)['data']['ocr'], folder)})
    saved = state(record, 2)
    if saved['status'] != 'completed':
        return
    crops = saved['data']['crops']
    st.success(f'{len(crops)} tiles prepared. All original image hashes match the OCR baseline.')
    st.caption('The demonstration drawing produces 21 tiles. Other drawing sizes can produce different counts.')
    index = st.selectbox('Preview vision input', range(len(crops)), format_func=lambda i: f'Tile {i+1}')
    crop = crops[index]
    st.image(crop['image'], caption=f"{crop['layout']} · tile {crop['tile_number']}", width='stretch')
    st.caption('Overlap helps preserve labels near boundaries, but can also produce duplicate readings.')
