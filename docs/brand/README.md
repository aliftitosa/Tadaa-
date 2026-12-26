# Tadaa! brand

Mascot: **Mera**, a peacock (merak). Inspired by Tari Merak from West Java, where the male peacock fans its tail to charm — the same "get ready, then reveal" moment as the app. The tail feathers are lipstick swatches.

App icon concept: **"Lima bulu"** (gestalt). Five separate feathers, alternating lime and lilac with an ink outline, plus one dot. The eye joins the pieces into a peacock fanning its tail; the middle feather and the dot also read as the "!" of Tadaa!. Background lilac in light mode, ink in dark mode (there the dot turns lilac, since ink on ink would vanish).

Contrast: lime and lilac never touch each other directly; the ink outline sits between every feather and the background.

Splash: on every launch the tail fans open, the dot pops in and three lime sparkles appear (`SplashView`, drawn by `TadaaMark`, which uses the same numbers as `icon-any.svg`). The launch screen background is the `LaunchBackground` colour asset, equal to `Color.tdSplash`.

The previous icon, "Detik Tadaa!" (Mera close-up), is in git history.

## Colors (only these three)

| Role      | Name  | Hex       |
|-----------|-------|-----------|
| Primary   | Ink   | `#141116` |
| Secondary | Lilac | `#C7B3FF` |
| Accent    | Lime  | `#D9F56B` |

## Files

| File | Use |
|------|-----|
| `icon-any.svg` | App icon source (default). PNG lives in `ios/Tadaa/Resources/Assets.xcassets/AppIcon.appiconset`. |
| `icon-dark.svg` | App icon, dark appearance (transparent; iOS adds the backdrop). |
| `icon-tinted.svg` | App icon, tinted appearance (grayscale; iOS tints by luminance). |
| `mark-mera.svg` | Mascot mark alone, transparent background. |
| `wordmark-on-dark.svg` | "Tadaa!" in lilac with lime "!", for ink backgrounds. |
| `wordmark-on-lilac.svg` | "Tadaa!" all ink, for lilac backgrounds. |

Wordmark letters are outlined from Bricolage Grotesque Condensed ExtraBold (SIL OFL), so no font is needed to use them. The "!" is a lipstick swatch.

## Rules

- Write the name as **Tadaa!** (capital T, with "!").
- Icons are full-bleed squares; iOS applies the rounded mask. Don't add corners.
- Don't add other colors. Soft shading is allowed only as lighter/darker tones of the same three colors, as in the icon.
