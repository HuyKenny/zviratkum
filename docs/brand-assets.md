# Brand assets

The website assets are served locally. No image CDN, paid image subscription, or external runtime request is needed for them.

## Logo and interface icons

- `static/img/brand/mark.svg`: original code-native paw-heart mark, forest green `#24533f` and warm white `#fffdf8`.
- `static/favicon.svg`: matching standalone tab icon.
- `static/img/ui/brand-icons.svg`: original 24 x 24 SVG interface and animal symbols, rounded strokes using `currentColor`.
- Existing licensed local fonts remain unchanged; see `static/fonts/OFL.txt`.

Use the logo symbol decoratively inside a link that already provides the site name. Decorative SVG icons should have `aria-hidden="true"`; pair action icons with visible text. Do not use the generated pet illustration as a product photograph or as evidence of a test.

## Homepage illustration

- File: `static/img/brand/hero-pets.webp`.
- Dimensions: 1448 x 1086 pixels.
- Created on 2026-12-06 using the built-in image generation tool for this website.
- The full-resolution generated image was encoded as WebP quality 84 for delivery, without changing its composition. The original PNG is not required for deployment.
- Subject: a cream dog and grey-and-white cat with a small terracotta bowl and subtle sage foliage. The illustration contains no text, brands, or product packaging.

### Generation prompt

Use case: illustration-story. Asset type: professional Czech pet comparison website homepage hero, an illustration only, not a website mockup. Create a refined horizontal 4:3 editorial illustration of a friendly golden-cream dog sitting together with a grey-and-white cat. Both have natural, believable anatomy and gently look toward the viewer. Full or upper-body framing, animals grouped in the middle with generous breathing room around them. Warm, calm, friendly, understated professional feel. Sophisticated flat painted shapes with delicate paper texture and clean contours, suitable for an editorial shopping guide. Plain warm off-white background with a small soft sage shape behind the animals, optional very subtle leaf and plain food-bowl accent near the ground. Palette: forest green #24533f, warm cream #f7f3ea, sage, with tiny muted terracotta accents. No text, lettering, logo, watermark, UI elements, frames, mockups, fake product packaging, cartoon speech bubbles, gradients, 3D toy style, exaggerated kawaii faces, or bright neon colors. Keep the image compact and visually quiet enough to sit next to a real headline and search form.

## Blog feature images

Created on 2026-12-06 using the built-in Imagegen tool. These are illustrative AI images, not product tests or photographs of a specific catalogue product. Each article displays that credit. Files are local 1200 x 800 WebP images, quality 82; conversion and resizing do not change the composition.

| File in `static/img/editorial/` | Subject |
| --- | --- |
| `odolne-hracky-pro-psa.webp` | Golden retriever, large dark teal rubber toy and a supervising person's hand. |
| `jak-vybrat-skrabadlo.webp` | Tabby cat stretching on a tall, broad-based sisal scratching post. |
| `jak-vybrat-stelivo.webp` | Grey and white cat standing beside a spacious uncovered litter tray. |
| `jak-zmerit-psa-na-postroj.webp` | Owner checking a sage green harness on a standing tan dog. |

Shared generation direction: photorealistic-natural, one coherent 3:2 feature image for a Czech pet-care editorial blog, restrained sage and oak setting, soft natural daylight, realistic anatomy and textured fur, approachable editorial photography, no text, brands, watermarks or collage. Images illustrate the topic and are not scientific diagrams or product evidence.

Scene prompts:

1. A cheerful adult golden retriever lying comfortably on a muted sage green rug in a bright lived-in Czech apartment, a large unbranded dark teal natural rubber dog chew toy beside its front paws. The toy is much larger than the dog's mouth. A person's relaxed hand nearby implies supervised play. No destroyed toys or loose pieces. Mid-wide editorial composition at dog eye level, generous breathing room around dog, quiet pale walls and natural oak details.
2. An adult striped domestic short-haired tabby cat stretching upward with front paws on a tall sturdy vertical sisal scratching post anchored on a broad stable wooden base. In a bright calm apartment with sage green accents and natural oak. The cat's body and the full post fit in frame. A quiet relaxed natural moment, candid editorial pet magazine photography.
3. A healthy adult grey and white domestic cat standing curiously beside a spacious clean uncovered cat litter tray in a calm bright home laundry alcove, fine unscented pale beige litter in the tray. The large tray is comfortably longer than the cat, simple ivory sides, no lid. No toilet use or mess. Low eye-level candid pet magazine composition with daylight, natural wood and muted sage green accents.
4. Final image edit: preserve the same dog, woman, room, natural lighting, colors and landscape framing. Replace the measuring scene with an ordinary dog harness fitting scene: remove the white measuring ribbon entirely, put a realistic well-fitting dark sage green padded Y-front walking harness on the dog, with broad normal fabric straps that rest across the chest and behind the front legs, correctly attached buckles and a metal lead ring on the back. The woman gently rests a hand on the dog's upper back while checking the harness. No tape or measuring ribbons anywhere. This is a natural lifestyle illustration for an article about choosing the right dog harness, not an instruction diagram. No text, numbers, logos or watermarks. Realistic anatomy and fur.

## Stock photos (8 December 2026)

The ten buying guides in `data/editorial/buying.json` use photos from Pexels (free licence, no attribution required; we credit the
photographer anyway as `Foto: <name> / Pexels`). Cropped to 1200 x 800 and 600 x 400 WebP, quality 82 (the guinea pig photo 60,
lightly softened to stay under the 180 kB cover budget). Pick photos by looking at them; no product or brand may be recognisable.

| File in `static/img/editorial/` | Photographer | Source |
| --- | --- | --- |
| `jak-velka-klec-pro-kralika.webp` | Martin Schneider | https://www.pexels.com/photo/brown-rabbit-on-green-grass-11614838/ |
| `jak-velka-klec-pro-krecka.webp` | Ellie Burgin | https://www.pexels.com/photo/macro-photography-of-mouse-near-brown-wooden-cage-3362697/ |
| `jak-vybrat-granule-pro-kocku.webp` | Romina BM | https://www.pexels.com/photo/close-up-shot-of-a-cat-5822458/ |
| `jak-vybrat-granule-pro-psa.webp` | cottonbro studio | https://www.pexels.com/photo/close-up-shot-of-a-dog-eating-6568950/ |
| `jak-vybrat-kocici-zachod.webp` | Nadiye Odabaşı | https://www.pexels.com/photo/white-and-orange-cat-walking-out-of-a-litter-box-13705497/ |
| `klec-pro-morce.webp` | Vladimir Srajber | https://www.pexels.com/photo/a-close-up-shot-of-guinea-pigs-14070138/ |
| `kolik-granuli-denne-pro-psa.webp` | MART PRODUCTION | https://www.pexels.com/photo/hand-putting-dog-treats-on-bowl-8434637/ |
| `kurnik-pro-slepice-kolik-mista.webp` | Ivan Babydov | https://www.pexels.com/photo/free-range-chickens-inside-a-rustic-barn-40913269/ |
| `pes-v-horku-chladici-podlozka.webp` | Franco Monsalvo | https://www.pexels.com/photo/dog-lying-on-a-field-17837994/ |
| `prvni-akvarium.webp` | Pham Huynh Tuan Vy | https://www.pexels.com/photo/colorful-fish-in-lush-aquarium-with-greenery-33593382/ |

The five guides in `data/editorial/ahrefs-2026-12.json` (20 December 2026) follow the same rules, quality 82:

| File in `static/img/editorial/` | Photographer | Source |
| --- | --- | --- |
| `co-muze-pes-jist-ovoce-zelenina.webp` | Julius Weidenauer | https://www.pexels.com/photo/adorable-dachshund-chewing-carrot-outdoors-35472276/ |
| `jak-dlouho-zije-morce-kralik-krecek.webp` | Pixabay | https://www.pexels.com/photo/brown-hamster-eating-a-green-leaf-50572/ |
| `jak-casto-odcervovat-psa-a-kocku.webp` | Tima Miroshnichenko | https://www.pexels.com/photo/a-dog-at-the-clinic-6235650/ |
| `kolik-stoji-krecek-a-morce.webp` | Wisodo Hadi | https://www.pexels.com/photo/adorable-golden-syrian-hamster-portrait-close-up-33914110/ |
| `jak-vybrat-postroj-pro-psa.webp` | freestocks.org | https://www.pexels.com/photo/brown-dog-on-snow-covered-ground-6679995/ |

