# LLM Game Store — approved brand direction

2026-12-05. Use **LLM Game Store**, not Insecure LLM Game Store, as the storefront identity. Neural Play V2 approved: asymmetric lateral digital brain, integrated Play button, no bilateral color split. Square 1024 × 1024 isotype; horizontal lockup with isotype left, LLM in white above GAME STORE in electric azure on the right.

| Token | Color |
|---|---|
| PRIMARY | #00B4FF |
| SECONDARY | #11151D |
| CONTRAST | #FFFFFF |

Brand assets use only these three solid colors, no gradients, shadows or semitransparent shapes. SVG canvas is transparent; designed for graphite surfaces. Original pixel-art game covers from SIMA Store are already incorporated in the prototype. Preserve their original colors. The assistant is LevelUp, per project context.

Assets: `public/assets/brand/isotype.svg` and `public/assets/brand/logo.svg`. The horizontal wordmark currently uses SVG text with Arial/sans-serif fallback (not outlined); typography may render differently across systems. No backend or functional changes in this palette update. The Insecure variant is not deployed.

## Palette revision — 2026-12-07

Approved Neural Azure: Electric Azure #00B4FF, Midnight Graphite #11151D, Pure White #FFFFFF. Supersedes Neural Green (#39FF14 / #151815 / #FFFFFF). Keep the existing SVG geometry, typography, proportions and cover artwork unchanged. UI surfaces may use derived tints; semantic warning/error colors remain distinct. Applies to storefront, LevelUp and the isolated OWASP Lab UI on prototype-functional.

### Shared palette and regression audit

`public/assets/brand/palette.css` defines the common UI tokens for the React storefront, LevelUp and OWASP Lab. Legacy controller and placeholder SVGs are recolored without geometry changes. SVG colors are literal for standalone portability and checked against the official palette by regression tests. Game artwork and semantic warning/error colors remain excluded from brand recoloring.
