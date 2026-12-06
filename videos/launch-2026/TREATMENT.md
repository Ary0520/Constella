# Constella — 30 s launch film · treatment (6 Dec 2026)

Owner decisions: music + sound design only (no voice) · free-licence music · 30 s master 1920×1080 @ 60 fps,
plus 9:16 and 1:1 cutdowns · visuals: code first, AI plates only where they add something (free tools).
Supersedes `videos/constella-launch` (Nov): that one opened on "idle billions" (rejected), used a dark terminal look,
and stated things that are not true today (audited, 0.05% fee).

## The one idea
**Your words become rules, and the rules are struck into the coin.**
A single human sentence turns into a minted, rule-engraved token. That is Constella: say what your money is for;
the contracts keep it that way. Feeling (owner's brief): control and calm, quietly premium, not a trading app.

## What the benchmark does, and how we beat it
Reference ("Stride", 21 s): clean vector UI on AI-painted backgrounds, glows, a hand cursor, two-colour tagline.
It has no sound, no motion blur, no hero object, flat cards, and slide-like cuts.
We add:
1. **A hero object only we have:** the engraved coin from our landing page, rebuilt as real 3D in the render
   (metal shading, macro depth of field, light sweeps), frame-exact.
2. **One continuous camera:** every scene hands off by a match cut (the sentence → rule chips → ring → coin →
   segments → light trail → logo). No slides.
3. **Motion blur** on every fast move, springs with overshoot, nothing ever fully still (micro drift), offsets and
   overlap like After Effects parenting.
4. **Designed sound:** keystrokes, chip locks, the die-strike, glass ticks, a landing, all hand-synthesised so we
   own them; music cut to the beat, key moments on hits.
5. **Truth on screen:** the real Stella UI, the real rules, official logos (USDC, Blend, Etherfuse USTRY),
   "Live on Stellar testnet". Credibility a generic SaaS reel cannot fake.

## Look
- Palette (landing brand): paper `#FBFAFD`, lavender `#EDE9FB` → `#D9D1F7`, iris `#6A5CE0`, ink `#14121C`,
  coin metal tint `#BBB0EF`. Light, airy, one accent.
- Type: Plus Jakarta Sans (headlines, light weights, tight tracking) + Geist Mono (small labels).
- Finish: 2–3% film grain, gentle bloom on metal highlights, soft vignette, shallow depth of field on 3D.

## Storyboard — 30.0 s · 1800 frames @ 60 fps

**1 · One sentence (hook)** — 0.0–4.0 s · f 0–240
- On screen: a calm lavender-white void. A text cursor blinks. A sentence types itself in large light type:
  *"Keep a quarter ready."* (beat) *"Let the rest earn."*
- Motion: per-character type with human rhythm (micro-pauses at punctuation); caret blinks; tiny letter settle.
- Camera: slow push 100 → 104 %. Sound: room tone, soft keystrokes, a low pad fades in.

**2 · Stella listens (problem → product)** — 4.0–9.0 s · f 240–540
- On screen: Stella's orb blooms beside the sentence. Key phrases glow, lift off the line and re-form as four rule
  chips: `≥ 25% ready any day` · `US Treasuries` · `Lending ≤ 15%` · `≤ 30% per company`. The chips orbit into a ring.
- Motion: words morph into chips (scale + blur crossfade), staggered 3 frames; ring forms on a spring.
- Camera: 15° orbit following the ring. Sound: four soft chimes rising in pitch, an air whoosh.

**3 · The strike (hero)** — 9.0–15.0 s · f 540–900
- On screen: the ring descends onto a raw metal blank (3D). A fingerprint glyph glows: the signature. On the
  downbeat, the die strikes: white flash, the rules are engraved around the rim, dust particles, a light sweep
  races across the engraving; the coin turns to show the Constella mark. Line: *"Signed once. Enforced by code."*
- Motion: 2-frame camera shake on impact; slow-mo (ramp) after the strike; specular sweep.
- Camera: macro dolly-in, rack focus rim → face. Sound: metallic CHUNK + sub drop, shimmering tail.

**4 · Inside the token** — 15.0–21.0 s · f 900–1260
- On screen: the coin turns edge-on and opens into three glass segments (exploded view) with official logos:
  US dollar cash 60 % · Blend lending 15 % · Etherfuse US Treasuries 25 %. Numbers roll up. A hairline reads
  "Price check · 2 of 2 sources agree". One segment drifts out of its band; a keeper pulse eases it back in.
- Motion: segments separate with overlap; counters ~1 s ease-out; bead meters fill bead by bead.
- Camera: orbit 30° around the exploded coin. Sound: glass ticks per segment, one soft "settle" on the rebalance.

**5 · From anywhere** — 21.0–25.5 s · f 1260–1530
- On screen: a USDC token leaves a "Base" node, streaks through "Circle" as a light trail and lands in the coin;
  the fill meter rises. Line: *"Arrives in under a minute."*
- Motion: whip-follow with heavy motion blur; landing with overshoot and a ripple.
- Camera: fast pan with ease-in-out (≥ 0.8 s), settle. Sound: rising whoosh, soft landing thump.

**6 · Payoff + logo** — 25.5–30.0 s · f 1530–1800
- On screen: the coin settles face-on and breathes. Type: *"Your money."* *"Your rules."* (beat) *"Enforced."*
  The Constella mark lifts off the coin face and becomes the logo lockup. CTA: *Live on Stellar testnet ·
  constella-app-rho.vercel.app*. Fine print: *Not audited yet · not financial advice.*
- Motion: word-by-word, final word lands on the music hit; logo build; slow drift to the end.
- Camera: gentle push-in. Sound: final hit, reverb tail.

Cutdowns: everything positioned from the centre; the key element of every shot stays inside the central
1080 × 1080, titles 5 % inside every edge, so 9:16 and 1:1 re-render from the same scenes.

## Assets
| Asset | How | Cost |
|---|---|---|
| Engraved coin (hero) | three.js in the render (port of the landing coin): PBR metal, procedural engraving, HDR-like light rig | code, free |
| Rule chips, Stella orb, UI, type | React/SVG components from the real app | code, free |
| Token logos | official files already in `prototypes/landing/logos` | free |
| Atmosphere plates (macro brushed titanium, lavender silk, frosted glass light) | procedural shaders first; optional AI plates on free tools (prompts below) | free |
| Sound design | synthesised in Python (strike, chimes, ticks, whoosh, keys), we own them | free |
| Music | free-licence library (e.g. Pixabay Music), shortlist of 3 for the owner | free |

### Optional AI plate prompts (Google AI Studio image / Bing Image Creator / Ideogram, 16:9, no text)
1. "Extreme macro of brushed lavender-tinted titanium, soft studio light from the top left, very shallow depth of
   field, creamy bokeh, minimal, premium product photography, no text, no logos"
2. "Softly folded pale lavender silk, gentle diffused daylight, airy and calm, high-key, premium fashion still,
   no text"
3. "Frosted glass panels with soft violet light leaks, abstract, high-key, minimal, premium tech launch backdrop,
   no text"

## Pipeline
Remotion 4 (React) + @remotion/three (3D coin) + @remotion/motion-blur; one composition per scene inside one
camera container; shared theme (colours, fonts, easing, spring presets); fonts loaded before frame 0.
Process: styleframes (one still per scene) for owner approval → full animation → sound pass synced to the beat
grid → 16:9 master (H.264, CRF 16, yuv420p) → 9:16 and 1:1 cutdowns.

## Research log (6 Dec 2026): what top 2026 launch films do
Sources read: Stash on Wix Motion Studio "Symphony" (Aug 2026), Motionimo top-10 2026 (Yambo's Wix Studio film,
ManvsMachine Fender, Boyd Studio), Nexia and Product Hype trend notes. Apple MacBook Neo craft piece and PayScale
case study blocked (403). Most 2026 coverage is agency marketing: treat it as directional.
What repeats, and what we take:
1. A real world, not a feature list: "moments of progress". -> Our film starts and ends with one person's
   sentence; the coin is *their* money.
2. The technology stays off-screen as the hero (Wix kept the AI out of frame). -> Stella appears only as a soft
   presence that listens; we never show "AI" graphics, pipelines or code.
3. Physical materiality: chunky bevels, believable weight, grain, frosted glass (Yambo). -> The coin has mass:
   the strike has recoil, the glass segments refract, grain on every frame.
4. Sound as a first-class layer with "punchy" edits on every cut. -> Hand-built SFX on a beat grid.
5. Intentional timing and easing; type as the main character, readable on mute. -> All copy works with sound off.
6. One deliberate style break (12 fps hand-drawn callout, human cursor). -> The single hand-drawn circle
   around "25%" in scene 2, animated on 12 fps.
7. Plan vertical from the storyboard. -> Centre-safe composition already in the storyboard.
