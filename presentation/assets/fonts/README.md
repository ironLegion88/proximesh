# Bundled fonts

Latin subsets in woff2, fetched from Google Fonts (fonts.googleapis.com CSS2 API, `latin` subset) on 2026-12-11.
All are under the SIL Open Font License 1.1; the licence texts come from the `google/fonts` repository. `fonts.css`
declares them, so the deck, the dashboard and the simulation viewer never load a font from the network.

| Files | Family | Used for | Licence |
|---|---|---|---|
| ibm-plex-sans-condensed-500/600/700.woff2 | IBM Plex Sans Condensed | Scheme A titles and labels | OFL-ibm-plex.txt |
| ibm-plex-sans-var.woff2 (weights 400 to 600) | IBM Plex Sans | Scheme A body text | OFL-ibm-plex.txt |
| ibm-plex-mono-400/500/600.woff2 | IBM Plex Mono | Scheme A numbers, part codes, LED labels | OFL-ibm-plex.txt |
| caveat-var.woff2 (weights 600 to 700) | Caveat | Scheme A red-pen notes | OFL-caveat.txt |
| chakra-petch-500/600/700.woff2 | Chakra Petch | Scheme B titles | OFL-chakra-petch.txt |
| b612-400/700.woff2 | B612 | Scheme B body text | OFL-b612.txt |
| b612-mono-400/700.woff2 | B612 Mono | Scheme B reference designators and numbers | OFL-b612.txt |

The three Plex families share one licence text, as do B612 and B612 Mono. Characters outside the latin subset
(arrows such as U+2192) fall back to a system font.
