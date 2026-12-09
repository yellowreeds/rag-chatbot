"""Checkpoint panels accumulated by copying each workshop overlay."""
import json
from pathlib import Path

import streamlit as st

from drawing_store import drawing_folder, run_step, saved_step


def step_01(record):
    st.subheader('Original file inspected')
    data = saved_step(record, 1)['data']
    a, b = st.columns(2)
    a.metric('DWG header', data['dwg_version'])
    b.metric('File size', f"{data['bytes'] / 1024:.1f} KB")
    st.caption('The file header identifies the DWG format. It does not establish text readability.')
    with st.expander('Inspection checkpoint'):
        st.json(data)
