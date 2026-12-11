"""Regression coverage for the global Streamlit shell layout."""
from __future__ import annotations

import re

from config.theme import GLOBAL_CSS


def test_sidebar_min_width_allows_streamlit_collapse() -> None:
    """Streamlit collapses the sidebar with max-width: 0, so it must be able to shrink."""
    sidebar_rules = re.findall(
        r'\[data-testid="stSidebar"\]\s*\{(?P<body>[^}]*)\}',
        GLOBAL_CSS,
        flags=re.DOTALL,
    )
    assert sidebar_rules, "Expected the global sidebar styling rule."

    min_widths = []
    for body in sidebar_rules:
        match = re.search(r"min-width\s*:\s*([^;]+);", body)
        if match:
            min_widths.append(match.group(1).strip())

    assert min_widths, "Sidebar styling must explicitly allow the collapsed width."
    assert all(value in {"0", "0px"} for value in min_widths), (
        "Sidebar min-width must be zero so Streamlit's collapsed max-width can take effect."
    )
