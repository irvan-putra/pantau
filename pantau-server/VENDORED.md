# pantau-server — vendored copy of aw-server-rust

This directory (renamed `pantau-server/` in the fork) is a plain-file copy of the upstream repository
[ActivityWatch/aw-server-rust](https://github.com/ActivityWatch/aw-server-rust),
vendored into the pantau fork on 2026-11-28 (no longer a git submodule).
The enclosing pantau app forked from ActivityWatch/aw-android at upstream version 0.14.4b1; pantau's own version line starts at 0.1.0.

- aw-server-rust commit: `67432e664dfc89c6b5a94899995db54511b3fd0a`
- nested `pantau-webui/` (upstream [ActivityWatch/aw-webui](https://github.com/ActivityWatch/aw-webui), renamed folder) commit: `0b73e83452390bfe60bdbdbd70a888ef255024d5`

License: Mozilla Public License 2.0 (see `LICENSE` in this directory).
Copyright belongs to the ActivityWatch contributors. Local changes, if any,
are listed in the pantau commit history.

## Local changes in the pantau fork

- `pantau-webui/media/`: upstream brand assets (ActivityWatch logo PNG/SVG/ICO/ICNS,
  banners, bundled fonts, png2icns.sh) removed per ActivityWatch's forking policy
  (https://docs.activitywatch.net/en/latest/forking.html) and replaced with
  original pantau artwork (`media/logo/logo.png`, `media/logo/logo.svg`).
- `pantau-webui`: Varela Round webfont import dropped; headings use the system font stack.
