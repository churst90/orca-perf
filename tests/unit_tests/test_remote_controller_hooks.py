# Orca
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

"""Remote controller subscriber hooks used by extensions such as orca-remote."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from . import test_dbus_service, test_input_event_manager

if TYPE_CHECKING:
    from .orca_test_context import OrcaTestContext


def _controller(test_context: OrcaTestContext):
    test_dbus_service.TestDBusService()._setup_dependencies(test_context)
    from orca import dbus_service

    return dbus_service.OrcaRemoteController()


@pytest.mark.unit
class TestSubscribers:
    def test_speech_emitted_reaches_subscribers_in_order(
        self, test_context: OrcaTestContext
    ) -> None:
        controller = _controller(test_context)
        calls = []
        first = lambda *args: calls.append(("first", args))  # noqa: E731
        second = lambda *args: calls.append(("second", args))  # noqa: E731
        controller.subscribe_speech_emitted(first)
        controller.subscribe_speech_emitted(second)
        controller.subscribe_speech_emitted(first)
        controller.emit_speech_emitted("hello", "", "en-US")
        assert calls == [("first", ("hello", "", "en-US")), ("second", ("hello", "", "en-US"))]

        calls.clear()
        controller.unsubscribe_speech_emitted(first)
        controller.unsubscribe_speech_emitted(first)
        controller.emit_speech_emitted("again")
        assert calls == [("second", ("again", "", ""))]

    def test_failing_subscriber_does_not_stop_others(self, test_context: OrcaTestContext) -> None:
        controller = _controller(test_context)
        received = []

        def broken(*_args):
            raise RuntimeError("boom")

        controller.subscribe_speech_emitted(broken)
        controller.subscribe_speech_emitted(lambda text, *_: received.append(text))
        controller.subscribe_braille_emitted(broken)
        controller.subscribe_braille_emitted(lambda text, cell: received.append((text, cell)))
        controller.emit_speech_emitted("spoken")
        controller.emit_braille_emitted("shown", 3)
        assert received == ["spoken", ("shown", 3)]

    def test_braille_emitted_defaults_to_no_cursor(self, test_context: OrcaTestContext) -> None:
        controller = _controller(test_context)
        received = []
        callback = lambda text, cell: received.append((text, cell))  # noqa: E731
        controller.subscribe_braille_emitted(callback)
        controller.emit_braille_emitted("line")
        controller.unsubscribe_braille_emitted(callback)
        controller.emit_braille_emitted("ignored")
        assert received == [("line", -1)]

    def test_keyboard_event_first_true_consumes(self, test_context: OrcaTestContext) -> None:
        controller = _controller(test_context)
        seen = []

        def broken(*_args):
            raise RuntimeError("boom")

        def observer(*args):
            seen.append(("observer", args))
            return False

        def consumer(*args):
            seen.append(("consumer", args))
            return True

        def never(*args):
            seen.append(("never", args))
            return True

        assert controller.emit_keyboard_event(38, 0x61, 0, "a", pressed=True) is False
        for callback in (broken, observer, consumer, never):
            controller.subscribe_keyboard_event(callback)
        assert controller.emit_keyboard_event(38, 0x61, 0, "a", pressed=True) is True
        assert [name for name, _ in seen] == ["observer", "consumer"]

        controller.unsubscribe_keyboard_event(consumer)
        seen.clear()
        assert controller.emit_keyboard_event(38, 0x61, 0, "a", pressed=False) is True
        assert [name for name, _ in seen] == ["observer", "never"]

    def test_set_clipboard_text_uses_internal(self, test_context: OrcaTestContext) -> None:
        controller = _controller(test_context)
        controller.set_clipboard_text_internal = test_context.Mock(return_value=True)
        assert controller.set_clipboard_text("copied") is True
        controller.set_clipboard_text_internal.assert_called_once_with("copied")

    def test_get_clipboard_text(self, test_context: OrcaTestContext) -> None:
        controller = _controller(test_context)
        assert controller.get_clipboard_text() == ""
        handler = test_context.Mock()
        handler.get_clipboard_text.return_value = "pasted"
        controller.set_handler(handler)
        assert controller.get_clipboard_text() == "pasted"
        handler.get_clipboard_text.side_effect = RuntimeError("no clipboard")
        assert controller.get_clipboard_text() == ""

    def test_braille_and_keys_go_through_handler(self, test_context: OrcaTestContext) -> None:
        controller = _controller(test_context)
        assert controller.display_braille_text("x") is False
        assert controller.synthesize_key_event(0x61, pressed=True) is False
        handler = test_context.Mock()
        handler.synthesize_key_event.return_value = True
        controller.set_handler(handler)
        assert controller.display_braille_text("braille", 2) is True
        handler.display_braille_text.assert_called_once_with(
            "braille", cursor_cell=2, duration_ms=0
        )
        assert controller.synthesize_key_event(0x61, pressed=False) is True
        handler.synthesize_key_event.assert_called_once_with(0x61, pressed=False)
        handler.synthesize_key_event.side_effect = RuntimeError("no keymap")
        assert controller.synthesize_key_event(0x61, pressed=True) is False


@pytest.mark.unit
class TestBridge:
    def test_braille_text_goes_to_presenter(self, test_context: OrcaTestContext) -> None:
        stubs = test_dbus_service._stub_orca_internals(test_context)
        from orca import remote_controller_bridge

        bridge = remote_controller_bridge.RemoteControllerBridge()
        bridge.display_braille_text("braille", cursor_cell=2, duration_ms=500)
        presenter = stubs["orca.braille_presenter"].get_presenter.return_value
        presenter.present_text_with_cursor.assert_called_once_with(
            "braille", cursor_cell=2, duration_ms=500
        )


@pytest.mark.unit
class TestKeyboardConsumption:
    def _manager(self, test_context: OrcaTestContext, consumed):
        helper = test_input_event_manager.TestInputEventManager()
        manager, modules = helper._setup_input_event_manager(test_context)
        controller = test_context.Mock()
        controller.emit_keyboard_event.return_value = consumed
        dbus_service = test_context.Mock()
        dbus_service.get_remote_controller.return_value = controller
        test_context.patch("orca.input_event_manager.dbus_service", new=dbus_service)
        return manager, modules, controller

    def test_consumed_press_skips_orca_processing(self, test_context: OrcaTestContext) -> None:
        manager, modules, controller = self._manager(test_context, True)
        manager._on_key_pressed(test_context.Mock(), 38, 0x61, 0, "a")
        controller.emit_keyboard_event.assert_called_once_with(38, 0x61, 0, "a", pressed=True)
        modules["orca.focus_manager"].get_manager.assert_not_called()

    def test_unconsumed_press_is_processed(self, test_context: OrcaTestContext) -> None:
        manager, modules, controller = self._manager(test_context, False)
        manager._on_key_pressed(test_context.Mock(), 38, 0x61, 0, "a")
        controller.emit_keyboard_event.assert_called_once_with(38, 0x61, 0, "a", pressed=True)
        modules["orca.focus_manager"].get_manager.assert_called()
