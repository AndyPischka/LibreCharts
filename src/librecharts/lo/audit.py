# pyright: reportMissingImports=false, reportMissingModuleSource=false
"""Walk a presentation and collect audit findings (M29)."""

from __future__ import annotations

from typing import Any

from librecharts.core.audit import Finding
from librecharts.core.state_io import StateError
from librecharts.lo import links, store, textlinks


def inspect(ctx: Any, doc: Any) -> tuple[Finding, ...]:
    findings: list[Finding] = []
    pages = doc.getDrawPages()
    for index in range(pages.getCount()):
        page = pages.getByIndex(index)
        for group, chart_id in store.find_charts(page):
            try:
                state = store.read_state(doc, chart_id)
            except StateError as exc:
                findings.append(Finding(index + 1, "audit_corrupt_chart", str(exc)))
                continue
            if state is None:
                findings.append(Finding(index + 1, "audit_corrupt_chart", str(group.Name)))
                continue
            if state.link is not None:
                findings.append(Finding(index + 1, "audit_linked"))
                if links.is_stale(ctx, doc, state.link):
                    findings.append(Finding(index + 1, "audit_stale_link", state.link.url))
    for target in textlinks.find(doc, claim=False):
        findings.append(Finding(target.slide, "audit_linked_text"))
        if links.is_stale(ctx, doc, target.link):
            findings.append(Finding(target.slide, "audit_stale_link", target.link.url))
    return tuple(sorted(findings, key=lambda finding: finding.slide))
