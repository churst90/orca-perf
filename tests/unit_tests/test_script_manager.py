# Unit tests for script_manager.py methods.
#
# Copyright 2025 Igalia, S.L.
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

# pylint: disable=import-outside-toplevel
# pylint: disable=protected-access

"""Tests script name resolution, loading failures, and cache management."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from orca.script_manager import ScriptManager

    from .orca_test_context import OrcaTestContext


@pytest.fixture(name="manager")
def _manager(test_context: OrcaTestContext) -> ScriptManager:
    """Uses Orca's application and toolkit lists."""

    dependencies = (
        "orca.ax_object",
        "orca.ax_utilities",
        "orca.command_manager",
        "orca.document_presenter",
        "orca.focus_manager",
        "orca.gsettings_registry",
        "orca.scripts.default",
        "orca.scripts.sleepmode",
        "orca.sleep_mode_manager",
        "orca.speech_manager",
    )
    test_context.patch_modules({name: test_context.Mock() for name in dependencies})
    from orca.script_manager import ScriptManager

    return ScriptManager()


@pytest.mark.unit
class TestScriptManager:
    """Tests the script manager."""

    @pytest.mark.parametrize(
        "name, expected",
        [
            ("thunderbird", "Thunderbird"),
            ("gecko", "Gecko"),
            ("mate-notification-daemon", "notification-daemon"),
            ("test-app.py", "test-app"),
            ("soffice.bin", "soffice"),
            ("org.gnome.TestApp", "TestApp"),
            ("com.example.TestApp", "TestApp"),
        ],
    )
    def test_module_name(
        self, manager: ScriptManager, test_context: OrcaTestContext, name: str, expected: str
    ) -> None:
        """Resolves aliases, executable names, and application IDs to script names."""

        test_context.patch("orca.script_manager.AXObject.get_name", return_value=name)
        assert manager.get_module_name(test_context.Mock()) == expected

    def test_unreadable_module(self, manager: ScriptManager, test_context: OrcaTestContext) -> None:
        """An unreadable script module does not prevent fallback."""

        loader = test_context.patch("orca.script_manager.importlib")
        loader.import_module.side_effect = OSError("Permission denied")
        assert manager._new_named_script(test_context.Mock(), "test") is None

    def test_broken_constructor(
        self, manager: ScriptManager, test_context: OrcaTestContext
    ) -> None:
        """A script that fails to initialize does not prevent fallback."""

        loader = test_context.patch("orca.script_manager.importlib")
        loader.import_module.return_value.Script.side_effect = AttributeError
        assert manager._new_named_script(test_context.Mock(), "test") is None

    def test_fallback_to_default(
        self, manager: ScriptManager, test_context: OrcaTestContext
    ) -> None:
        """Reuses the default script if application script creation fails."""

        test_context.patch("orca.script_manager.AXUtilities.is_terminal", return_value=False)
        test_context.patch("orca.script_manager.AXObject.get_attribute", return_value=None)
        sleep_manager = test_context.patch("orca.script_manager.sleep_mode_manager.get_manager")
        sleep_manager.return_value.is_active_for_app.return_value = False
        test_context.patch_object(manager, "_create_script", side_effect=KeyError)
        default = test_context.Mock()
        manager._default_script = default
        assert manager.get_script(test_context.Mock()) is default

    def test_sleep_mode_script(self, manager: ScriptManager, test_context: OrcaTestContext) -> None:
        """Creates only one sleep mode script per application."""

        constructor = test_context.patch("orca.script_manager.sleepmode.Script")
        app = test_context.Mock()
        first = manager.get_or_create_sleep_mode_script(app)
        assert manager.get_or_create_sleep_mode_script(app) is first
        constructor.assert_called_once_with(app)

    def test_reclaim_scripts(self, manager: ScriptManager, test_context: OrcaTestContext) -> None:
        """Drops all scripts for closed applications and keeps those for running ones."""

        presenter = test_context.patch("orca.script_manager.document_presenter.get_presenter")
        running = test_context.Mock()
        closed = test_context.Mock()
        default_only = test_context.Mock()
        test_context.patch(
            "orca.script_manager.AXUtilities.is_application_in_desktop",
            side_effect=lambda app: app is running,
        )
        manager._app_scripts = {app: test_context.Mock() for app in (running, closed, default_only)}
        manager._toolkit_scripts[closed] = {"Qt": test_context.Mock()}
        manager._custom_scripts[closed] = {"terminal": test_context.Mock()}
        manager.get_or_create_sleep_mode_script(closed)

        manager.reclaim_scripts()

        cleared = presenter.return_value.clear_state_for_app.call_args_list
        assert {call.args[0] for call in cleared} == {closed, default_only}
        assert list(manager._app_scripts) == [running]
        assert closed not in manager._toolkit_scripts
        assert closed not in manager._custom_scripts
        assert closed not in manager._sleep_mode_scripts


@pytest.mark.unit
class TestToolkitInheritance:
    """Tests choosing scripts for objects which do not report their toolkit."""

    @staticmethod
    def _tree(test_context: OrcaTestContext, toolkits: dict[str, str]) -> dict[str, object]:
        """Builds app > window > list > cell(s), patching AXObject to walk it."""

        names = ["app", "window", "list", "cell", "sibling"]
        nodes = {name: test_context.Mock(name=name) for name in names}
        parents = {
            "window": "app",
            "list": "window",
            "cell": "list",
            "sibling": "list",
        }
        by_id = {id(node): name for name, node in nodes.items()}
        get_parent = test_context.patch(
            "orca.script_manager.AXObject.get_parent",
            side_effect=lambda obj: nodes.get(parents.get(by_id[id(obj)], "")),
        )
        test_context.patch(
            "orca.script_manager.AXObject.get_attribute",
            side_effect=lambda obj, _attr: toolkits.get(by_id[id(obj)], ""),
        )
        test_context.patch(
            "orca.script_manager.AXUtilities.is_application",
            side_effect=lambda obj: obj is nodes["app"],
        )
        nodes["get_parent"] = get_parent
        return nodes

    def test_inherits_from_nearest_ancestor(
        self, manager: ScriptManager, test_context: OrcaTestContext
    ) -> None:
        """A silent object takes the toolkit of its nearest ancestor which reports one."""

        nodes = self._tree(test_context, {"app": "Chromium", "window": "GTK", "list": "GTK"})
        assert manager._reported_toolkit(nodes["cell"]) == "GTK"

    def test_walk_is_memoized(self, manager: ScriptManager, test_context: OrcaTestContext) -> None:
        """Siblings reuse the answer found for their shared ancestors."""

        nodes = self._tree(test_context, {"app": "Chromium", "window": "GTK"})
        assert manager._reported_toolkit(nodes["cell"]) == "GTK"
        get_parent = nodes["get_parent"]
        get_parent.reset_mock()
        assert manager._reported_toolkit(nodes["sibling"]) == "GTK"
        assert get_parent.call_count == 1

    def test_silent_ancestry(self, manager: ScriptManager, test_context: OrcaTestContext) -> None:
        """An object whose ancestry reports nothing still reports nothing."""

        nodes = self._tree(test_context, {"app": "Chromium"})
        assert manager._reported_toolkit(nodes["cell"]) == ""
        assert not manager._toolkit_for_object(nodes["cell"])

    def test_depth_cap_is_not_cached(
        self, manager: ScriptManager, test_context: OrcaTestContext
    ) -> None:
        """Stopping at the depth cap does not record an answer."""

        nodes = self._tree(test_context, {"window": "GTK"})
        test_context.patch_object(manager, "_MAX_TOOLKIT_ANCESTOR_DEPTH", new=1)
        assert manager._reported_toolkit(nodes["cell"]) == ""
        assert manager._toolkit_by_ancestor == {}

    def _script_for(
        self,
        manager: ScriptManager,
        test_context: OrcaTestContext,
        app_toolkit: str,
    ) -> tuple[object, object, object]:
        """Returns (chosen, app script, default script) for the cell of a GTK list."""

        nodes = self._tree(test_context, {"window": "GTK", "list": "GTK"})
        test_context.patch("orca.script_manager.AXUtilities.is_terminal", return_value=False)
        test_context.patch("orca.script_manager.AXUtilities.is_frame", return_value=False)
        test_context.patch("orca.script_manager.AXUtilities.is_status_bar", return_value=False)
        test_context.patch(
            "orca.script_manager.AXUtilities.get_application_toolkit_name",
            return_value=app_toolkit,
        )
        sleep_manager = test_context.patch("orca.script_manager.sleep_mode_manager.get_manager")
        sleep_manager.return_value.is_active_for_app.return_value = False
        app_script = test_context.Mock(name="app_script")
        generic = test_context.Mock(name="default_script")
        test_context.patch_object(manager, "_create_script", return_value=app_script)
        test_context.patch_object(manager, "get_default_script", return_value=generic)
        chosen = manager.get_script(nodes["app"], nodes["cell"])
        return chosen, app_script, generic

    def test_gtk_dialog_in_chromium(
        self, manager: ScriptManager, test_context: OrcaTestContext
    ) -> None:
        """GTK widgets hosted by a Chromium application get the default script."""

        chosen, _app_script, generic = self._script_for(manager, test_context, "Chromium")
        assert chosen is generic

    def test_gtk_application(self, manager: ScriptManager, test_context: OrcaTestContext) -> None:
        """GTK widgets in a GTK application keep the application script."""

        chosen, app_script, _generic = self._script_for(manager, test_context, "GTK")
        assert chosen is app_script
