# 3D Modeling Thingy documentation

This Astro Starlight site documents installation, iOS-specific controls, file
access, and rendering for 3D Modeling Thingy. Public screenshots and other
large documentation assets live separately in `../docs-media`.

Install and build with Bun:

```sh
bun install --frozen-lockfile
bun run build
```

GitHub Actions is disabled for this repository, so `.github/workflows/docs-pages.yml`
does not run. Publish from a checkout of `main` instead:

```sh
./deploy-pages.sh
```

The script builds the site and pushes it to the `gh-pages` branch. GitHub Pages
serves that branch when its source is set to *Deploy from a branch*, `gh-pages`,
`/ (root)`.
