"""Reusable editorial cards and section furniture."""
from __future__ import annotations

import html
from urllib.parse import urlencode

import streamlit as st


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def link(page: str, **params) -> str:
    query = {"page": page, **{k: v for k, v in params.items() if v not in (None, "")}}
    return "?" + urlencode(query)


def badge(text: str, tone: str = "") -> str:
    safe_tone = tone if tone in {"accent", "success", "warning", "danger", "demo"} else ""
    return f'<span class="omni-badge {safe_tone}">{esc(text)}</span>'


def page_header(kicker: str, title: str, description: str = "") -> None:
    st.markdown(
        f"""
        <div class="omni-page-head">
          <div class="omni-kicker">{esc(kicker)}</div>
          <h1>{esc(title)}</h1>
          {'<p>' + esc(description) + '</p>' if description else ''}
        </div>
        """,
        unsafe_allow_html=True,
    )


def section_title(title: str, note: str = "") -> None:
    st.markdown(
        f'<div class="omni-section-title"><h2>{esc(title)}</h2>'
        f'<span>{esc(note)}</span></div>',
        unsafe_allow_html=True,
    )


def stat_card(label: str, value, note: str = "") -> None:
    st.markdown(
        f"""
        <div class="omni-stat">
          <div class="omni-stat-label">{esc(label)}</div>
          <div class="omni-stat-value">{esc(value)}</div>
          <div class="omni-stat-note">{esc(note)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def empty_state(title: str, message: str, icon: str = "◇", action_html: str = "") -> None:
    st.markdown(
        f"""
        <div class="omni-empty">
          <div class="omni-empty-icon">{esc(icon)}</div>
          <h3>{esc(title)}</h3>
          <p>{esc(message)}</p>
          {action_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def demo_notice(message: str = "") -> None:
    st.markdown(
        f'<div class="omni-demo-note"><b>DEMONSTRATION DATA</b> · '
        f'{esc(message or "This example is fictional and must not be cited as real research.")}</div>',
        unsafe_allow_html=True,
    )


def repository_card(repo, *, show_visibility: bool = False, excerpt: str = "") -> None:
    from core.utilities import format_date, owner_label_for_repository, truncate
    badges = [
        badge(repo.domain, "accent"),
        badge(repo.publication_status),
    ]
    if repo.is_demo:
        badges.append(badge("DEMO", "demo"))
    if show_visibility:
        badges.append(badge(repo.visibility))
    tags = "".join(
        f'<span style="font-size:.7rem;color:#8E8E96;margin-right:9px">#{esc(tag.name)}</span>'
        for tag in list(repo.tags)[:4]
    )
    description = excerpt or truncate(repo.description, 160)
    organization = f" · {esc(repo.organization.name)}" if repo.organization else ""
    st.markdown(
        f"""
        <div class="omni-card">
          <div>{''.join(badges)}</div>
          <a href="{link('repository', repo=repo.id)}" style="color:inherit;text-decoration:none">
            <div class="omni-card-title">{esc(repo.title)}</div>
          </a>
          <div class="omni-card-text">{esc(description)}</div>
          <div class="omni-meta">
            <span>◉ {esc(owner_label_for_repository(repo))}{organization}</span>
            <span>↻ {esc(format_date(repo.updated_at))}</span>
          </div>
          <div style="margin-top:10px;border-top:1px solid #29292D;padding-top:9px">{tags}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def source_excerpt(text: str, label: str = "Retrieved source text") -> None:
    st.markdown(
        f'<div class="omni-source"><div class="omni-kicker" style="font-size:.62rem">{esc(label)}</div>'
        f'{esc(text)}</div>',
        unsafe_allow_html=True,
    )


def entity_icon(label: str) -> str:
    return {
        "University": "U", "Museum": "M", "Research Institute": "R",
        "Archaeological Institution": "A", "Natural History Institution": "N",
        "Independent Research Group": "I",
    }.get(label, "O")
