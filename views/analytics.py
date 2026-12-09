"""Transparent network analytics with real and demonstration records separated."""
from __future__ import annotations

import streamlit as st

from components.cards import empty_state, page_header, section_title, stat_card
from components.charts import donut, horizontal_bar, line_chart, stacked_trend
from database.connection import SessionLocal
from services.analytics_service import (
    collection_growth,
    contributor_activity,
    domain_distribution,
    geographic_records,
    platform_health,
    popular_topics,
    public_stats,
    publication_trends,
    revision_activity,
)


def render(user) -> None:
    page_header(
        "Analytics",
        "What the network actually contains",
        "Every figure is calculated from the local database. Demonstration records are separated from "
        "genuine records wherever possible. Private and draft research is excluded.",
    )
    with SessionLocal() as session:
        stats = public_stats(session)
        domains = domain_distribution(session, include_demo=True)
        trends = publication_trends(session, include_demo=True)
        topics = popular_topics(session, include_demo=True)
        contributors = contributor_activity(session, include_demo=False)
        growth = collection_growth(session)
        geography = geographic_records(session)
        revisions = revision_activity(session)
        health = platform_health(session)
    demo_present = stats["demo_repositories"] > 0
    if demo_present:
        st.info("Demonstration repositories are included in the combined totals below and shown separately "
                "where the source query distinguishes them. Public researcher output counts exclude demo records.")
    cols = st.columns(4)
    with cols[0]:
        stat_card("Public repositories", stats["repositories"],
                  f"{stats['real_repositories']} genuine · {stats['demo_repositories']} demo")
    with cols[1]:
        stat_card("Public contributions", stats["contributions"], "Structured evidence records")
    with cols[2]:
        stat_card("Indexed documents", stats["documents"],
                  f"{stats['extracted_documents']} with extracted text")
    with cols[3]:
        stat_card("Museum objects", stats["museum_objects"], "Digitally documented")
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        stat_card("Researchers", stats["researchers"], "Active local accounts")
    with m2:
        stat_card("Organizations", stats["organizations"], "Joined institutions")
    with m3:
        stat_card("Topics in use", stats["topics"], "Distinct repository tags")
    with m4:
        stat_card("Failed extractions", health["failed_extractions"], "Documents needing attention")

    left, right = st.columns(2, gap="large")
    with left:
        section_title("Research domains", "Public repositories, demo separated")
        if not domains.empty:
            st.plotly_chart(donut(domains["domain"], domains["records"], height=360),
                            use_container_width=True, config={"displayModeBar": False})
            st.dataframe(domains, use_container_width=True, hide_index=True)
        else:
            empty_state("No domain data", "Publish a public repository to populate this chart.", "◔")
    with right:
        section_title("Publication activity", "By month, real vs demonstration")
        if not trends.empty:
            st.plotly_chart(stacked_trend(trends["month"], trends["real_records"], trends["demo_records"],
                                          height=360), use_container_width=True,
                            config={"displayModeBar": False})
        else:
            empty_state("No publication trend yet", "Published records with dates will appear here.", "↗")
    left, right = st.columns(2, gap="large")
    with left:
        section_title("Popular topics", "Tag use in public repositories")
        if not topics.empty:
            st.plotly_chart(horizontal_bar(topics["tag"].head(12), topics["uses"].head(12), height=380),
                            use_container_width=True, config={"displayModeBar": False})
        else:
            empty_state("No tags yet", "Published research tags will be counted here.", "#")
    with right:
        section_title("Collection growth", "Cumulative public repositories")
        if not growth.empty:
            st.plotly_chart(line_chart(growth["month"], growth["cumulative"], "Public repositories", height=380),
                            use_container_width=True, config={"displayModeBar": False})
        else:
            empty_state("No growth data", "Records will appear as repositories are published.", "◇")
    section_title("Contributor activity", "Genuine public records only")
    if not contributors.empty:
        st.dataframe(contributors, use_container_width=True, hide_index=True)
        st.caption("Demonstration accounts and demonstration contributions are excluded from this table.")
    else:
        st.caption("No genuine public contributor activity to report yet.")
    section_title("Revision activity", "Most revised public repositories")
    if not revisions.empty:
        st.dataframe(revisions, use_container_width=True, hide_index=True)
    else:
        st.caption("No revisions recorded for public repositories.")
    section_title("Geographic records", "User-supplied coordinates")
    if not geography.empty:
        st.dataframe(geography, use_container_width=True, hide_index=True)
        try:
            st.map(geography.rename(columns={"lat": "latitude", "lon": "longitude"}),
                   latitude="latitude", longitude="longitude", size=20)
        except Exception:
            st.caption("Map rendering is unavailable; coordinates are shown in the table.")
        st.caption("Coordinates are documentation supplied by researchers. They are not independently verified.")
    else:
        st.caption("No public repositories currently have coordinates.")
    with st.expander("Data-quality checks"):
        st.markdown(
            f"- Current documents without any extraction record: **{health['documents_missing_extraction']}**\n"
            f"- Extractions marked failed: **{health['failed_extractions']}**\n"
            "- Analytics exclude deleted, private and draft repositories.\n"
            "- Demonstration records are fictional and should not be interpreted as research activity."
        )
