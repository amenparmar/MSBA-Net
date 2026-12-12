# MSBA-Net manuscript, journal versions

The same manuscript in two journal templates (it is submitted to one journal at a time).

| Folder | Template | PDF |
|---|---|---|
| `msba_net_ieee_access/` | IEEE Access (official template, April 2024) | `MSBA_Net_IEEE_ACCESS_preview.pdf` (11 pages) |
| `msba_net_springer_nature/` | Springer Nature journal template (`sn-jnl`, December 2024) | `MSBA_Net_SPRINGER_NATURE.pdf` (21 pages) |

All numbers in the papers come from the result files in `experiments_2026-11/`.

**Compiling**
- IEEE Access: the class needs pdfLaTeX and the template's font files (`t1-formata-*`, `t1-giovannistd-*`, `t1-times*`,
  `*.map`, `*.fd`), which are not stored here. Download the official template from
  https://ieeeaccess.ieee.org/ (Authors, LaTeX template) and copy its font files into the folder, then run pdfLaTeX and
  BibTeX on `MSBA_Net_IEEE_ACCESS.tex`. The preview PDF here was made with XeTeX and a slightly patched class, so the
  final IEEE PDF will look a little different.
- Springer Nature: run pdfLaTeX and BibTeX on `MSBA_Net_SPRINGER_NATURE.tex`.

Bibliography: `MSBA_Net_AW_cited.bib`. Figure 1 is drawn with TikZ (`fig_v3.tex`).
