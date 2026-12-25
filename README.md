# Orca with Cody's patches

This repository used to hold **orca-perf**, a heavily modified fork of the
[Orca screen reader](https://gitlab.gnome.org/GNOME/orca). The fork is retired.
Upstream Orca caught up on most of what the fork existed for, so the `main`
branch is now plain upstream Orca with a small set of patches on top. It is
the Orca I run every day.

- **Base:** upstream Orca main (52 in development), commit `2e731f712`
  (2026-12-24).
- **On top:** ten patches, listed below, each one a single commit.
- **Last on the branch:** a regenerated help (`help_ng`) commit, needed only so
  the unit tests pass with the new commands and settings, plus this README.

For everything about Orca itself (building, dependencies, reporting bugs) see
the [upstream README](https://gitlab.gnome.org/GNOME/orca/-/blob/main/README.md).

## The patches

### 1. File pickers in Chromium-based browsers

Chromium's GTK file chooser (Chrome, Brave, Chromium, Electron apps) reports
its toolkit as "Chromium", but the file list inside it is GTK. The list cells
carry no toolkit attribute, so Orca handed them to the web script, which ate
Up and Down arrow for caret navigation. Arrowing through files did nothing
and said nothing.

Now, when an object reports no toolkit, Orca asks its nearest ancestor that
does before falling back to the application. And when the object's own toolkit
has no script while its application's does, it gets the default script, the
same one it would get inside a GTK application. The ancestor walk is cached and
bounded so it stays cheap on busy web pages.

### 2. Sentence navigation

`Orca+Left` and `Orca+Right` move by sentence during caret navigation,
alongside characters (arrows) and words (`Ctrl+arrows`). At the end of an
object they cross into the next one the same way word navigation does.

### 3 and 4. NVDA-style "role first" while arrowing

With this on, things you arrow onto announce what they are before what they
say: "link Download", "heading level 2 Summary". Commands where you asked for a specific kind of thing (heading and link
quick keys, Where Am I, Tab) still read content first, the same as NVDA's
browse mode.

- Master switch: Preferences, Speech, or the
  `speak-role-first-during-caret-navigation` key in `org.gnome.Orca.Speech`.
  **Off by default.**
- Per-role switches, one checkbox each in Preferences ("Role first: links" and
  so on), stored in the `speak-role-first-roles` key. Covered roles: links,
  headings, check boxes, push buttons, radio buttons, page tabs, edit fields,
  password fields and toggle buttons. All on by default, so turning on the
  master switch turns on all of them.
- Text fields are called "edit" and "password edit", as NVDA and JAWS say.

### 5. Text areas are "edit" too

Multi-line text widgets and read-only text areas also say "edit", so a
read-only one reads as "read only edit", as NVDA does.

### 6. Repeated symbols

A run of repeated symbols used to be spoken as a count, such as "16 dot
characters", and the word "characters" ran into whatever came next. Now the
symbol is spoken three times ("dot dot dot"), as NVDA does. The repeated
character limit setting still decides when this kicks in. Flat review and
character navigation still give you the exact count.

### 7. Synthesizer settings ring

- `Orca+Ctrl+Shift+Left` and `Right` pick rate, pitch, volume or inflection.
- `Orca+Ctrl+Shift+Up` and `Down` change the one you picked.

It sits one modifier away from the object navigator on `Orca+Ctrl+arrows`.

### 8. Start and stop wording

"Screen reader on." becomes "Orca ready." and "Screen reader off." becomes
"Quitting Orca." This one is personal taste, so it won't be sent upstream.

### 9. Hooks for remote-access extensions

These are the hooks [orca-remote](https://github.com/churst90/orca-remote)
needs to mirror your speech and braille to another machine and to send your
keys to it. They used to exist only in the old fork. Extensions get them from
the remote controller (`dbus_service.get_remote_controller()`):

- `subscribe_speech_emitted(callback)`: called with `(text, voice_type,
  language)` for everything Orca speaks. That includes typed characters,
  moving by character, key echo and every Say All chunk, with either speech
  backend (Speech Dispatcher or Spiel). Before this, only whole strings were
  reported, so the other machine never heard characters.
  [@serrebidev](https://github.com/serrebidev) found that gap and wrote the
  fix.
- `subscribe_braille_emitted(callback)`: called with `(text, cursor_cell)`
  each time the braille display is painted. Braille has to be turned on in
  Orca, but you don't need a display attached.
- `subscribe_keyboard_event(callback)`: called with `(pressed, keycode,
  keysym, modifiers, text)` for every key before Orca's own commands see it.
  Returning `True` keeps the key from Orca. To also keep it from the focused
  application, the extension needs a key grab.
- `display_braille_text`, `synthesize_key_event(keysym, pressed=...)`,
  `get_clipboard_text` and `set_clipboard_text`. `pressed` must be passed by
  name.

Each `subscribe_` has a matching `unsubscribe_`. A subscriber that raises an
error is logged and skipped, and Orca carries on.

Upstream Orca has its own extension hooks for speech and braille output
(`on_speech_output` and `on_braille_output`). By design it won't let an
extension see every keystroke, so key forwarding will always need a patch like
this one.

### 10. Keys for the notification history

Orca keeps a history of the notifications it reads, but its commands have no
keys by default, so most people never find it. This binds them, in both the
desktop and laptop layouts:

- **Orca+N** reads the most recent notification and how long ago it came in.
- **Orca+Shift+N** opens the history list, newest first. Arrow through it;
  **Clear** empties the history and **Close** keeps it.

Previous and next notification stay unbound; the list covers browsing. No
other default command uses N with the Orca key. The history is kept in memory
only, so it is empty again after Orca restarts.

## Using the patches

Build `main` like upstream Orca (see the upstream README), or apply the
patches to your distribution's Orca package. To export them as patch files:

```sh
git format-patch 2e731f712..main~2
```

That gives you `0001` to `0010`. On Gentoo, drop them in
`/etc/portage/patches/app-accessibility/orca/` and rebuild Orca.

The patches are rebased onto upstream from time to time. When that happens
this branch is force-pushed.

## Upstream

Patch 1 (the file picker fix) is meant to go upstream. The others change
Orca's defaults or wording in ways upstream may not want, so they live here.

## The old orca-perf fork

The old fork is still here, unchanged, on the
[`perf/atspi-event-cache`](https://github.com/churst90/orca-perf/tree/perf/atspi-event-cache)
branch. It is not maintained and won't get new changes. You don't need it for
[orca-remote](https://github.com/churst90/orca-remote) any more: patch 9 above
brings over the hooks orca-remote uses.

## License

Same as Orca: LGPL 2.1 or later. See [COPYING](COPYING).
