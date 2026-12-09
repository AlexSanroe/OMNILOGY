"""Lightweight form and display helpers shared by page modules."""
from __future__ import annotations

import streamlit as st


def hidden_header(text: str) -> None:
    st.markdown(f'<div class="omni-kicker">{text}</div>', unsafe_allow_html=True)


def render_tags(tags) -> None:
    for tag in tags:
        st.markdown(f'<span class="omni-badge">#{tag.name}</span>', unsafe_allow_html=True)


def model_select(label: str, options: list, format_func, key: str, index: int = 0):
    return st.selectbox(label, options, format_func=format_func, key=key, index=index if options else None)


def confirm_action(label: str, key: str, warning: str = "") -> bool:
    if warning:
        st.warning(warning)
    return st.checkbox(label, key=key)
