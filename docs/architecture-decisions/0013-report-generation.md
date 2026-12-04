# ADR-0013: Report Generation: WeasyPrint (HTML→PDF)

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Senior Python Engineer

## Context

VoiceGuard must generate per-call audit reports in JSON, HTML, and PDF formats for compliance evidence. Requirements: templating, professional PDF output, no paid services.

## Decision

Use **WeasyPrint** for HTML→PDF conversion with **Jinja2** templates.

Flow:
1. Evaluation result → Jinja2 template → HTML
2. HTML → WeasyPrint → PDF
3. Also output JSON (raw) and HTML (viewable)

Template structure:
```
templates/
├── base.html           # Layout, styles
├── report/
│   ├── index.html      # Main report
│   ├── violations.html # Violation details
│   ├── evidence.html   # Evidence traces
│   └── invariants.html # Invariant check results
└── styles/
    ├── print.css       # @page, margins
    └── report.css      # Component styles
```

## Alternatives Considered

### Alternative 1: ReportLab
- **Pros**: Programmatic PDF, precise control
- **Cons**: No HTML/CSS, verbose code, harder to maintain

### Alternative 2: fpdf2
- **Pros**: Pure Python, simple
- **Cons**: Limited layout, no HTML/CSS

### Alternative 3: wkhtmltopdf
- **Pros**: Good HTML→PDF
- **Cons**: Qt dependency, unmaintained, binary deployment issues

### Alternative 4: Cloud PDF Services
- **Pros**: Managed
- **Cons**: **Violates constraint** - no paid cloud services

## Consequences

### Positive
- HTML/CSS templates familiar to web developers
- WeasyPrint supports modern CSS (flexbox, grid, @page)
- Pure Python (Cairo via cairo-cffi)
- Professional output with headers/footers/page numbers
- Single template source for HTML + PDF

### Negative
- Cairo dependency (system library)
- Slower than programmatic PDF (mitigated: async, cache)
- Font handling requires system fonts or bundling

### Risks
- **Risk**: WeasyPrint CSS support gaps
- **Mitigation**: Test target CSS features; fallback to ReportLab for critical reports