# Better Codebase media kit

**Both passed. One was wrong.** Two four-line checkout patches pass the same two checks. One returns a negative price for a negative quantity. Diff Diet keeps declared inputs, including cases that passed, and replays them against later patches.

[Play the films](https://nicolasyusim.github.io/better-codebase/media.html) · [Try the demo](https://nicolasyusim.github.io/better-codebase/#experiment) · [Source](https://github.com/NicolasYusim/better-codebase) · [Suggested copy](posts.md)

## Choose a cut

| Film | Format | Use |
| --- | --- | --- |
| Launch | 30 s, 1920 × 1080 | Product introduction with original stereo music |
| Vertical | 15 s, 1080 × 1920 | Portrait edit with original stereo music |
| Walkthrough | 35 s, 1440 × 900 | Recorded browser controls with English captions |
| Architecture | 15 s, 1920 × 1080 | Imports, Orbit, Trace and decision history |
| Loop | 6 s, 1280 × 720 | Silent background for a presentation |

Use the full kit for original films, captions and stills. The lighter press kit omits MP4s. Both include the PDF carousel, seven individual slide images, SVG marks, product screenshots and a separate graph poster. The media page offers smaller playback encodes. For a product introduction, point viewers to the experiment or installation instructions. Keep the full archives for writers and speakers.

The seven numbered slides tell the story in order. The gallery shows the actual portable report and a separate module atlas of the runtime. The glass panels illustrate the two guard expressions. Keep them together when cropping. Use the dark-background or light-background logo that retains contrast. Use Space Grotesk for headings and IBM Plex Mono for code. The artwork uses ink #050910, ice #8EDCFF, pass #67FFCE, gap #FFCB7A and failure #FF8877. Preserve the text labels with the status colors.

**Image description** — Two floating glass panels show `< 1` and `== 0`. A light trace reaches both guards. For −1 the first raises ValueError and the second returns −2.

**Scope** — This small example uses recorded checks. The browser does not execute a submitted patch. Acceptance only covers the declared checks. The launch film uses a separate range guard that handles −1 and 0 but returns −4 for −2. Distinguish that input from the −2 output in the slides. The six input protocols and twelve prior paired controls are synthetic runtime tests. Keep these qualifications when citing results.

## Recreate the media

Run from the release root with Node.js, Playwright and its Chromium browser, FFmpeg with libx264 and AAC, ImageMagick and the WebP tools. Choose fresh output directories. The renderer uses the bundled fonts, procedural graphics and an original score.

```sh
python3 -B scripts/build_pages.py /tmp/bc-pages
node scripts/capture_demo.cjs /tmp/bc-pages /tmp/caps
node scripts/record_demo.cjs /tmp/bc-pages /tmp/bc-clips
for job in art stills launch vertical architecture loop
do
  node scripts/render_media.cjs /tmp/bc-renders "$job"
done
node scripts/score.cjs launch 30 | ffmpeg -i /tmp/bc-renders/launch.mp4 -f s16le -ar 48000 -ac 2 -i - -c:v copy -c:a aac -b:a 160k -map_metadata -1 -fflags +bitexact -flags:a +bitexact -movflags +faststart /tmp/bc-clips/launch.mp4
```

Repeat the audio step with `vertical` and 15 seconds. Keep the loop, architecture and walkthrough silent. The architecture cut reads the report views from the sibling caps directory. Review the browser captures before copying `diff-diet.png` and `map.png` to the project screenshots. Use the map, orbit, trace, variants and atlas JPEGs for the gallery. Use the LinkedIn artwork for the link preview and compress the GitHub cover to JPEG. For the README, encode the silent loop as an animated WebP at 768 pixels wide and 10 frames per second. Check metadata, fast start, poster images and playback before shipping. Include only public fixture data.
