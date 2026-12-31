> **Fork note — Pantau:** this repository is a fork of [ActivityWatch/aw-android](https://github.com/ActivityWatch/aw-android), kept under this account as Pantau. The upstream license (MPL-2.0) and attribution are unchanged; see LICENSE and the upstream project for authorship. This fork and any changes beyond upstream were made with AI assistance (Instinct), and not everything here has been reviewed by Irvan. `pantau-server/` is vendored as plain files (no submodule) from [ActivityWatch/aw-server-rust](https://github.com/ActivityWatch/aw-server-rust) — see `pantau-server/VENDORED.md` for the exact upstream commits.

pantau
======

[![build](https://github.com/irvan-putra/pantau/actions/workflows/pantau-build.yml/badge.svg)](https://github.com/irvan-putra/pantau/actions/workflows/pantau-build.yml)

Personal time tracking for Android, fully on your device: pantau tracks app usage and shows it in the same web UI as the desktop version, served locally on the phone by the bundled pantau-server (Rust).

pantau is an unofficial fork of [ActivityWatch/aw-android](https://github.com/ActivityWatch/aw-android), not affiliated with or endorsed by the ActivityWatch project; all credit for the original app goes to the ActivityWatch authors. Forked at upstream version 0.14.4b1; pantau's own version line starts at 0.1.0. Signed test APKs are published on the [releases page](https://github.com/irvan-putra/pantau/releases), with install notes at [vanipy.com/pantau](https://vanipy.com/pantau/).

For other platforms, see [activitywatch.net/downloads](https://activitywatch.net/downloads/).


The roadmap is the [Pantau roadmap ideas (fork changes only)](#pantau-roadmap-ideas-fork-changes-only): one line per item, each pointing at its issue.

## Usage

Install the latest signed APK from the [GitHub releases](https://github.com/irvan-putra/pantau/releases).

## Building

To build this app you first need to build pantau-server (`./pantau-server`) and pantau-webui (`./pantau-server/pantau-webui`).

pantau-server and pantau-webui are vendored as plain files in this repository, so there are no submodules to initialize.

### Building pantau-server

> **Note**
> If you don't want to go through the hassle of getting Rust up and running, you can download prebuilt jniLibs from upstream's [CI artifacts](https://github.com/ActivityWatch/aw-server-rust/actions/workflows/build.yml) and place them in `mobile/src/main/jniLibs` manually instead of following this section.

To build pantau-server you need to have Rust nightly installed (with rustup). Then you can build it with:

```sh
export ANDROID_NDK_HOME=`pwd`/pantau-server/NDK  # The path to your NDK
pushd pantau-server && ./install-ndk.sh; popd    # This configures the NDK for use with Rust, and installs the NDK if missing
env RELEASE=false make pantau-server             # Set RELEASE=true to build in release mode (slower build, harder to debug)
```

> **Note**
> The Android NDK will be downloaded by `install-ndk.sh` to `pantau-server/NDK` if `ANDROID_NDK_HOME` not set. You can create a symlink pointing to the real location if you already have it elsewhere (such as /opt/android-ndk/ on Arch Linux).

### Building pantau-webui

To build pantau-webui you need a recent version of node/npm installed. You can then build it with `make pantau-webui`.

### Putting it all together

Once both pantau-server and pantau-webui are built, you can build the Android app as any other Android app using Android Studio.

## More info

For more info, check out the main [ActivityWatch repo](https://github.com/ActivityWatch/activitywatch).

## Roadmap

- [#1 Tracking pill](https://github.com/irvan-putra/pantau/issues/1)
- [#2 Gate the app, the server and the dashboard at 100; English-only interface](https://github.com/irvan-putra/pantau/issues/2)
- [#4 Mutation testing: cargo-mutants, the gate and the first measurement](https://github.com/irvan-putra/pantau/issues/4)
- [#5 Browser coverage: the web UI in a real browser, with a gate on the figure](https://github.com/irvan-putra/pantau/issues/5)
- [#7 the record step escapes its own argument list, so no point is written](https://github.com/irvan-putra/pantau/issues/7)
- [#8 four SFCs are counted at zero because no test ever imports them](https://github.com/irvan-putra/pantau/issues/8)
- [#10 four SFCs cannot be transformed by the web UI's own toolchain](https://github.com/irvan-putra/pantau/issues/10)

## Pantau roadmap ideas (fork changes only)

Ideas in this section are this fork's own notes, not upstream's. Nothing here is built.

- **Tracking pill (idea).** While usage tracking is enabled, pantau is continuously recording, like a screen recorder. On Android 16, show a Live Update (promoted ongoing notification): today's tracked time as the status-bar chip, with one action that opens the dashboard and one that pauses tracking. It shows only while tracking is actually on and clears when tracking stops; it is a state indicator for a session you started, never a reminder to come back. Below Android 16 it degrades to the existing ongoing notification. Background: [Continue Reading pill](https://vanipy.com/kaji/continue-reading-pill/). Nothing built. Tracked as issue #1.
- [Mutation testing: cargo-mutants, the gate and the first measurement](https://github.com/irvan-putra/pantau/issues/4)
