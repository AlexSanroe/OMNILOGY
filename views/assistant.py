"""Local retrieval-first research assistant."""
from __future__ import annotations

import streamlit as st

from components.cards import empty_state, esc, page_header, section_title
from database.connection import SessionLocal
from services.assistant_service import answer_question, get_provider


def render(user) -> None:
    page_header(
        "Research assistant",
        "Ask the indexed public corpus",
        "This assistant retrieves verbatim passages from public documents and selects relevant sentences. "
        "It does not train on your data, invent findings or create citations. Every passage links to its "
        "original repository.",
    )
    provider = get_provider()
    st.markdown(
        f'<div class="omni-nav-note">Active provider: <b>{esc(provider.name)}</b>. '
        'The default is fully local and extractive. Optional provider adapters can be configured by an '
        'administrator, but none are required.</div>',
        unsafe_allow_html=True,
    )
    examples = [
        "What stratigraphic layers are described in the demonstration survey?",
        "How is informed consent handled in oral history records?",
        "What fossil preparation fields are documented?",
    ]
    with st.form("assistant_form"):
        question = st.text_area(
            "Your question", height=110,
            placeholder="Ask about methods, evidence, provenance or documented observations…",
        )
        cols = st.columns([1, 3])
        with cols[0]:
            submitted = st.form_submit_button("Retrieve passages", type="primary",
                                               use_container_width=True)
        with cols[1]:
            st.caption("The assistant answers only from indexed public text. It may return no result.")
    if submitted:
        st.session_state["assistant_question"] = question.strip()
    if not st.session_state.get("assistant_question"):
        st.markdown("**Example questions**")
        for example in examples:
            st.markdown(f"- {example}")
        empty_state("Ask a question to begin",
                    "Nothing is sent anywhere. Retrieval runs on this computer against your local document index.",
                    "✦")
        return
    query = st.session_state["assistant_question"]
    if len(query) < 3:
        st.error("Enter a longer question.")
        return
    with st.spinner("Retrieving and scoring source passages…"):
        try:
            with SessionLocal() as session:
                response = answer_question(session, query)
                passages = [
                    {
                        "repository_id": passage.repository_id,
                        "repository_title": passage.repository_title,
                        "author": passage.author,
                        "document_id": passage.document_id,
                        "filename": passage.filename,
                        "text": passage.text,
                        "score": passage.score,
                    }
                    for passage in response.passages
                ]
        except Exception:
            st.error("The assistant could not complete retrieval. No answer was generated.")
            st.caption("Try a shorter question or fewer technical terms.")
            from core.logging_config import logger
            logger.exception("Assistant retrieval failed")
            return
    section_title("Retrieved answer", "Verbatim extract, not a generated conclusion")
    if response.answer_kind == "no_result":
        st.warning("No indexed public document passage matched this question. This is not a negative "
                   "research finding — the relevant material may be private, unpublished or not yet uploaded.")
    else:
        st.markdown(
            f'<div class="omni-source" style="font-size:.92rem;line-height:1.7">{esc(response.extract).replace(chr(10), "<br>")}</div>',
            unsafe_allow_html=True,
        )
    if passages:
        section_title("Source passages", f"{len(passages)} document(s) retrieved")
        for index, passage in enumerate(passages, start=1):
            with st.expander(f"[{index}] {passage['repository_title']} · {passage['filename']}"
                             f" · {passage['score']:.0%} relevance"):
                st.markdown(
                    f'<div class="omni-nav-note">Author / owner: <b>{esc(passage["author"])}</b></div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<div class="omni-source" style="max-height:340px;overflow:auto;white-space:pre-wrap">'
                    f'{esc(passage["text"][:5000])}</div>',
                    unsafe_allow_html=True,
                )
                st.markdown(
                    f'<a href="?page=repository&repo={passage["repository_id"]}" '
                    f'style="color:#F47721">Open source repository →</a>',
                    unsafe_allow_html=True,
                )
                st.caption("Relevance is a TF-IDF similarity score, not a confidence score or a citation count.")
    st.warning(response.disclaimer)
    section_title("How this answer was produced", "Transparent method")
    for note in response.notes:
        st.markdown(f"- {note}")
    st.caption("No external AI provider is called by default. Provider adapters, if configured, receive only "
               "the question text and retrieved passages, never account passwords or private repositories.")
    if st.button("Ask another question", key="assistant_reset"):
        st.session_state.pop("assistant_question", None)
        st.rerun()
