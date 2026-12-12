# Orca
#
# Copyright 2026 Igalia, S.L.
# Author: Joanmarie Diggs <jdiggs@igalia.com>
#
# This library is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 2.1 of the License, or (at your option) any later version.
#
# This library is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public
# License along with this library; if not, write to the
# Free Software Foundation, Inc., Franklin Street, Fifth Floor,
# Boston MA  02110-1301 USA.

"""Bridge between the D-Bus remote controller and the rest of Orca."""

from __future__ import annotations

from typing import TYPE_CHECKING

import gi

gi.require_version("Atspi", "2.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Atspi, Gdk

from . import (  # pylint: disable=no-name-in-module
    braille_presenter,
    clipboard_manager,
    debug,
    focus_manager,
    input_event,
    input_event_manager,
    orca_platform,
    presentation_manager,
    screen_reader_manager,
    script_manager,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import TypeVar

    _T = TypeVar("_T")


class RemoteControllerBridge:
    """Handles requests from the D-Bus remote controller."""

    def run_command(
        self, method: Callable[..., _T], arguments: dict[str, object], *, is_testing: bool
    ) -> _T:
        """Runs method with the active script and a remote controller event."""

        event: input_event.RemoteControllerEvent
        if is_testing:
            event = input_event.RemoteControllerTestingEvent()
        else:
            event = input_event.RemoteControllerEvent()
        manager = script_manager.get_manager()
        script = manager.get_active_script() or manager.get_default_script()
        result = method(script=script, event=event, **arguments)
        input_event_manager.get_manager().process_remote_controller_event(event)
        return result

    def show_preferences(self) -> bool:
        """Shows the preferences for the active script. Returns False if there is no script."""

        manager = script_manager.get_manager()
        script = manager.get_active_script() or manager.get_default_script()
        if script is None:
            return False

        screen_reader_manager.get_manager().show_preferences_gui(script)
        return True

    def get_atspi_version(self) -> str:
        """Returns the version of AT-SPI2 Orca is using."""

        version = Atspi.get_version()  # pylint: disable=no-value-for-parameter
        return f"{version[0]}.{version[1]}.{version[2]}"

    def get_version(self) -> str:
        """Returns Orca's version and revision if available."""

        result = orca_platform.version
        if orca_platform.revision:
            result += f" (rev {orca_platform.revision})"
        return result

    def present_message(self, message: str) -> None:
        """Presents message in speech and braille."""

        presentation_manager.get_manager().present_message(message)

    def speak_message(self, message: str) -> None:
        """Speaks message."""

        presentation_manager.get_manager().speak_message(message)

    def display_message(self, message: str, *, persistent: bool) -> None:
        """Displays message in braille."""

        presentation_manager.get_manager().display_message(message, persistent=persistent)

    def present_pretranslated_braille(self, cells: str) -> None:
        """Displays braille cells supplied by a user extension."""

        presentation_manager.get_manager().present_pretranslated_braille(cells)

    def play_sound_file(self, path: str, *, interrupt: bool, volume: float) -> bool:
        """Plays the sound file at path."""

        return presentation_manager.get_manager().play_sound_file(
            path,
            interrupt=interrupt,
            volume=volume,
        )

    def play_tone(
        self, duration: float, frequency: int, volume: float, wave: str, *, interrupt: bool
    ) -> bool:
        """Plays a tone."""

        return presentation_manager.get_manager().play_tone(
            duration,
            frequency,
            volume=volume,
            wave=wave,
            interrupt=interrupt,
        )

    def set_clipboard_text(self, text: str) -> None:
        """Sets the clipboard contents to text."""

        clipboard_manager.get_manager().set_text(text)

    def append_clipboard_text(self, text: str, separator: str) -> None:
        """Appends text to the clipboard contents."""

        clipboard_manager.get_manager().append_text(text, separator)

    def get_clipboard_text(self) -> str:
        """Returns the clipboard contents, or "" if there are none."""

        return clipboard_manager.get_manager().get_text() or ""

    def display_braille_text(self, text: str, *, cursor_cell: int, duration_ms: int) -> None:
        """Shows text on the braille display, bypassing normal line composition."""

        braille_presenter.get_presenter().present_text_with_cursor(
            text, cursor_cell=cursor_cell, duration_ms=duration_ms
        )

    def synthesize_key_event(self, keysym: int, *, pressed: bool) -> bool:
        """Presses or releases the key that produces keysym. False if the keymap lacks it."""

        display = Gdk.Display.get_default()
        if display is None:
            msg = "REMOTE CONTROLLER BRIDGE: Cannot synthesize key event; no default display."
            debug.print_message(debug.LEVEL_WARNING, msg, timestamp=True)
            return False

        found, entries = Gdk.Keymap.get_for_display(display).get_entries_for_keyval(keysym)
        if not found or not entries:
            tokens = ["REMOTE CONTROLLER BRIDGE: Keysym", hex(keysym), "is not in the keymap."]
            debug.print_tokens(debug.LEVEL_WARNING, tokens, timestamp=True)
            return False

        synth = Atspi.KeySynthType.PRESS if pressed else Atspi.KeySynthType.RELEASE
        Atspi.generate_keyboard_event(entries[0].keycode, None, synth)
        return True

    def get_active_window(self) -> Atspi.Accessible | None:
        """Returns the active window."""

        return focus_manager.get_manager().get_active_window()

    def get_current_object(self) -> Atspi.Accessible | None:
        """Returns the current object."""

        return focus_manager.get_manager().get_locus_of_focus()

    def quit(self) -> None:
        """Quits Orca."""

        screen_reader_manager.get_manager().shutdown()


_bridge: RemoteControllerBridge = RemoteControllerBridge()


def get_bridge() -> RemoteControllerBridge:
    """Returns the Remote Controller Bridge singleton."""

    return _bridge
