# Appendix H: ASSETS: what to provide (GLB, video, images)
All assets are OPTIONAL and lazy loaded. Missing asset => code-drawn fallback scene. Record source + licence + attribution for each in the table at the bottom.

## 1. GLB technical spec (apply to every model)
- Format: .glb (glTF 2.0 binary), single file, textures embedded.
- Size: <= 5 MB each, total <= 30 MB. Compress with `tools/optimize_assets.sh in.glb out.glb [--lowpoly]` (gltf-transform, Meshopt + WebP).
- Geometry: <= 60k triangles (hero models) / <= 20k (props). Single merged mesh per material where possible.
- Textures: <= 2048px (hero) / 1024px (props); PBR metal-rough; no 4K.
- Units/orientation: +Y up preferred. Scale and origin do not need to be exact: the loader normalises them (section 8).
- Naming: lowercase file names exactly as below. Meaningful node names (e.g. `wheel_fl`) if animation is wanted.
- Animation: optional. If present, one looping clip named `idle` or `drive`.
- No lights, cameras or ground planes baked in. No branding/logos of real companies (use generic designs).
- Licence: must allow web use. CC0 / CC-BY (keep attribution) / own work. Avoid "no derivatives" and "editorial" licences (compression is a derivative).

## 2. Required GLB set (put in `frontend/public/models/`)
| # | File | Scene it serves | Priority |
|---|---|---|---|
| 1 | `truck.glb` | Commercial truck: Daimler scene, shipments on the map, "Predict" scene | MUST |
| 2 | `container.glb` | Shipping container: lane/shipment scenes, "Blind Spot" halt | MUST |
| 3 | `ship.glb` | Container ship: port/geopolitical scene | MUST |
| 4 | `warehouse.glb` | Warehouse / dark warehouse: inventory + phantom-stock scene | MUST |
| 5 | `transformer.glb` | Power transformer: Hitachi Energy pack scene, MRO | NICE |
| 6 | `chip.glb` | PCB / semiconductor package: Bosch scene, counterfeit scene | NICE |
| 7 | `engine.glb` | Engine or gearbox: MRO and deep-tier scene | NICE |
| 8 | `india_relief.glb` | India terrain/relief or extruded India outline: opening shot | NICE (fallback: MapLibre dark map + SVG) |
Minimum viable: 1-4. Full: 1-8. More than 8 not needed.

## 3. Video / images (alternative or addition)
- Video: MP4 (H.264) + WebM, 1080p max, 6-12 s loops, <= 6 MB each, no audio. Provide a poster JPG for each (<= 200 KB).
- Wanted clips (each optional): night-time highway trucks, port cranes loading containers, warehouse aisle, factory assembly line, server-room/data-centre (Zoho scene), transformer substation.
- Images: WebP or JPG, <= 300 KB each, 1920px wide max.
- Files go in `frontend/public/video/` and `frontend/public/img/`. Name as `scene-<n>-<topic>.<ext>`.

## 4. Free sources (verify each licence before use)
Sketchfab (filter: downloadable, CC0/CC-BY), Poly Pizza, Kenney (CC0), Quaternius (CC0); Pexels / Pixabay for video and photos. Keep attribution text if CC-BY.

## 5. How the code uses assets
`frontend/public/models/assets.manifest.json` lists each asset: id, path, scene, fallback, licence. The landing page reads it at runtime; any missing file triggers the fallback automatically. Never hardcode asset paths in components. Optional field `envIntensity` (0-3; absent = lights only): adds a procedural studio environment (no network, rendered once) for models whose metals render dark, because glTF metals default to metallicFactor 1 and the viewer has no environment map. Set in pass 8 for warehouse 1, engine 1, transformer 1.8 (see docs/VERIFICATION_LOG.md pass 8).

Optional field `lightScale` (0.2-2; absent = 1): scales the ambient and the key light together for one model (the environment is not touched). Below 1 it brings a model that renders too bright or too flat back into range. No asset uses it at present: pass 10 had set the chip to 0.7 (mean luminance 106.7 to 84.5 against three 0.165's 86.3, pixel difference 3.63 to 1.15); pass 11 found the cause (three r182 adds multi-scattering energy compensation to direct lighting, which brightens untextured rough metal) and fixed it in the asset instead, which brought the chip to a pixel difference of 0.35 with the default light. Values outside the range are clamped and anything that is not a positive number means 1 (lib/look.ts); tests/look.test.ts fails when a manifest value is not a number inside the range.

## 6. Asset register (final, 2026-10-31)
CC BY 4.0 needs: author credit, licence link, source link, and a note of changes. All of that is in `assets.credits.json`, shown on `/credits` and the footer. All files were compressed with gltf-transform (Meshopt + WebP, textures <= 1024 px).

| App file | Title | Author | Licence | Edits made |
|---|---|---|---|---|
| truck.glb | DAV Container Truck - Realistic Model | jairobman | CC BY 4.0 | Logo texture replaced with generic "SCM"; trailer marking removed |
| container.glb | Truck Container Pack Low-poly ASIA | knitro_vedant (file metadata: knitro_builds) | CC BY 4.0 | Hapag-Lloyd, Evergreen, KMTC and Maersk logos painted out of all 4 textures; materials renamed (container_orange/green/blue/grey) |
| ship.glb | Container Ship Loaded | Innerscene Corp | CC0 1.0 (verified on the Innerscene page; no logos or lettering) | Lightly simplified, compressed |
| warehouse.glb | Warehouse FBX Model Free | Nicholas-3D | CC BY 4.0 | Compressed |
| transformer.glb | Transformers | rhcreations | CC BY 4.0 | Compressed |
| chip.glb | AMD Ryzen 5 7600 CPU chip (AM5 socket) | arsdever | CC BY 4.0 | AMD/Ryzen text and logo replaced with generic "NOVA / SCM / COGNICORE 7600" marking. Geometry is still a Ryzen-style package. Pass 11: lid (CPUCase) and marking plate (CPUText) base colour factors set to 0.75 / 0.80 and the marking texture's base colour lightened (v' = 255 - 0.45 * (255 - v)) so the markings stay legible under three r182 lighting (see docs/VERIFICATION_LOG.md, pass 11) |
| engine.glb | Turbine \| Turbofan Engine \| Jet Engine | blenderbirb | CC BY 4.0 | Simplified 236k -> 83k triangles, compressed |
| india-relief-interim.webp | Cinematic 3D Relief Map of India | Project owner | Own/provided (check the generating tool's terms) | Converted PNG to WebP (1536x1024, q72, 148 KB; the 2.4 MB source PNG is kept in frontend/assets-src/). Interim until a final GLB / video / 2D map |
| Inter (variable font) | Inter | Rasmus Andersson and the Inter Project Authors | SIL Open Font License 1.1 | None; self-hosted unmodified via the @fontsource-variable/inter package (replaces the Google Fonts request; listed on /credits) |

Verification status (updated 2026-12-04): all 7 GLBs verified on live source pages. On 2026-12-04 live Sketchfab pages confirmed: container = CC Attribution, author knitro_vedant (published 15 Jan 2026; GLB file metadata lists knitro_builds, so both are credited); warehouse = CC Attribution, author Nicholas-3D; chip = CC Attribution, author arsdever (published 8 Oct 2025); engine = CC Attribution, author blenderbirb (published 21 Dec 2019). Earlier confirmations: transformer = CC Attribution (rhcreations, 4 Feb 2022); truck = CC Attribution (jairobman, 2026-11); ship = CC0 1.0 (Innerscene Corp).

## 7. Open asset actions
1. ~~Re-check the live Sketchfab pages for container, warehouse, chip and engine~~ **Done 2026-12-04**: all four confirmed CC Attribution on their live Sketchfab pages (`assets.credits.json` and section 6 updated). All 7 GLB licences are now confirmed.
2. Send the final India terrain (GLB, video or 2D map); until then the interim WebP (converted from the PNG) is the opening backdrop.
3. Keep the not-affiliated / synthetic notice, `/credits`, `noindex` and the viewer demo access (see FRONTEND_SPEC "Portfolio-mode").
4. Tyre sidewall lettering on the truck and the small serial codes on containers were left as they are (illegible at scene scale).

## 8. Loader rules (the models have inconsistent scale and origin, so the code must not trust them)
Every model is normalised at load time in one helper (`lib/three/normalizeModel.ts`): compute the bounding box, centre it, put the base on y = 0, scale to a target height per scene, and read the scale from the asset manifest, not from the file. Enable Meshopt decoding (drei `useGLTF` does this by default). Load with Suspense + IntersectionObserver so nothing loads before the scene is near the viewport. Dispose geometries, materials and textures on unmount.


---

# Appendix I: Location seed data (data/seeds/locations.csv)
107 rows compiled from company pages and annual reports (October 2026). Facility existence is sourced (see `source_url`); coordinates are town/area-level seeds and must be refined by geocoding. Coverage:
- Daimler India Commercial Vehicles: Oragadam plant and HQ/R&D (+ Mercedes-Benz R&D India, Bengaluru, low confidence).
- Hitachi Energy India: Maneja, Savli, Halol (Gujarat), planned Karjan LPT factory, Chengalpattu (Chennai), Peenya, Doddaballapura, Mysuru, HQ Hebbal, R&D Whitefield, Global Technology and Innovation Center Porur.
- Bosch Limited: Adugodi, Naganathapura, Bidadi, Nashik, Jaipur, Gangaikondan, Oragadam (Chennai), Verna (Goa).
- Zoho: Estancia IT Park (Chennai HQ), Tenkasi, Renigunta, Tharuvai, Kumbakonam, Zoho Labs Nagpur, Noida, Mumbai and Delhi data centres (city-level).
- L&T: Hazira, Kattupalli shipyard, Kancheepuram, Coimbatore, Powai, Vadodara, Manapakkam, Talegaon, Pithampur, Kansbahal, Faridabad, Bengaluru.
- Valeo India: Oragadam clutch, Vallam, Pune (Lonikand/Chakan), Sanand, Gurgaon, Chennai and Bengaluru R&D.
- Flex: Sriperumbudur, Walajabad, Sri City, GBS Chennai/Pune/Coimbatore, Bengaluru services.
- Shared: 14 ports, 14 airports (OurAirports codes), 10 rail junctions, 11 illustrative industrial/material clusters.
Caveats: Daimler's Oragadam HQ vs the older Perungudi office is noted; Valeo's Pune plant appears as both Lonikand and Chakan in sources (possibly one footprint); Flex's Sri City is from a 2021 interview; Zoho's Tharuvai/Kumbakonam come from a third-party page. Re-verify these before sharing the demo widely.


## V2 assets (2026-12-19)
- `frontend/public/geo/south-asia.geojson`: simplified Natural Earth low-resolution admin-0 countries, sourced from the installed Pyogrio Natural Earth fixture. Public domain (https://www.naturalearthdata.com/about/terms-of-use/). Indicative boundaries, not an official boundary product; state boundaries not included.
- `frontend/public/img/posters/*.webp`: original schematic illustrations generated by `tools/journey_posters.py` using Pillow, not renders of third-party GLBs. Existing GLB credits remain unchanged.
