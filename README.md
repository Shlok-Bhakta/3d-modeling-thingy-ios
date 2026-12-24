# 3D Modeling Thingy documentation media

This directory contains screenshots and short H.264 clips used by the public
documentation site. Keep each file below 10 MiB and the directory below 50 MiB.

The Astro source lives in `docs-site`. Its `publicDir` points here, so GitHub
Pages publishes these files without copying them into the site source tree.

## Clips

`clips/` holds every demo clip on the site: a silent 1120-pixel-wide `.mp4` and a `.webp`
poster for each name in `clips/clips.json`, which also holds the text read out by
screen readers. Pages show one with `<Clip name="..." />`
(`docs-site/src/components/Clip.astro`), and `controls/video-guide.mdx` lists all of them.
`build_files/ios/tests/test_release_docs_site.py` checks that the files, the index, and
the pages agree.

The clips were recorded in December 2026 from build 14's code on iPad and iPhone
simulators. The app handled real injected touches. The teal dots replay the contact
positions, and the caption bar was added afterwards. No app code was changed for
recording.

`readme/` holds smaller animated copies of a few clips for the repository's README, because
GitHub doesn't play videos from the repository there.

When you add a clip, crop out file paths, account names, and network addresses.
