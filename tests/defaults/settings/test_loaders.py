"""The sources of the overrides: the environment, the command line, the files."""

import asyncio
import os
import pathlib
import tempfile
import typing as t
from unittest import mock

from ingots.defaults import Project
from ingots.defaults.cli import ProjectCliArgs
from ingots.defaults.settings import SettingsUnit
from ingots.defaults.settings.loaders import (
    BaseFormat,
    BaseLoader,
    FileLoader,
    JsonFormat,
    Overrides,
)
from ingots.puer import Slot

from .settings_fixtures import AppProject, AppSettingsUnit
from tests import TestCase


class EnvLoaderTestCase(TestCase):
    def test_the_variables_with_the_prefix_are_loaded_in_any_case(self) -> None:
        class LowerProject(AppProject):
            env_configs_prefix = "test"

        environ = {"TEST_HTTP_PORT": "9090", "test_db_name": "shop", "TESTED": "1"}
        for project_cls in (AppProject, LowerProject):
            with (
                self.subTest(project_cls.env_configs_prefix),
                mock.patch.dict(os.environ, environ, clear=True),
            ):
                project = project_cls()
                self.assertEqual(
                    asyncio.run(project.settings.env_loader.load()),
                    [
                        Overrides(
                            "the environment (TEST_*)",
                            {"HTTP_PORT": "9090", "DB_NAME": "shop"},
                        )
                    ],
                )

    def test_the_prefix_of_the_defaults_is_ingot(self) -> None:
        environ = {"INGOT_HTTP_PORT": "9090", "TEST_HTTP_PORT": "1"}
        project = Project()
        with mock.patch.dict(os.environ, environ, clear=True):
            [overrides] = asyncio.run(project.settings.env_loader.load())
        self.assertEqual(overrides.data, {"HTTP_PORT": "9090"})


class CliLoaderTestCase(TestCase):
    def test_the_options_are_loaded_the_last_winning(self) -> None:
        project = AppProject()
        project.cli._cli_set_args(
            ProjectCliArgs(configs=(("HTTP_PORT", "1"), ("HTTP_PORT", "2")))
        )
        self.assertEqual(
            asyncio.run(project.settings.cli_loader.load()),
            [Overrides("the command line", {"HTTP_PORT": "2"})],
        )

    def test_nothing_is_loaded_off_the_command_line(self) -> None:
        project = AppProject()
        self.assertEqual(asyncio.run(project.settings.cli_loader.load()), [])
        self.assertEqual(asyncio.run(project.settings.file_loader.load()), [])


class FileLoaderTestCase(TestCase):
    @t.override
    def setUp(self) -> None:
        self.tmp = pathlib.Path(self.enterContext(tempfile.TemporaryDirectory()))

    def write(self, name: str, text: str) -> pathlib.Path:
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def load(self, *paths: pathlib.Path) -> list[Overrides]:
        project = AppProject()
        project.cli._cli_set_args(ProjectCliArgs(configs_files=paths))
        return asyncio.run(project.settings.file_loader.load())

    def test_an_ini_file_gives_the_options_of_every_section(self) -> None:
        path = self.write(
            "app.INI", "HTTP_PORT = 9090\n[db]\nDB_NAME = café\n[http]\nHTTP_BIND=[]\n"
        )
        self.assertEqual(
            self.load(path),
            [
                Overrides(
                    f"the file {str(path)!r}",
                    {"HTTP_PORT": "9090", "DB_NAME": "café", "HTTP_BIND": "[]"},
                )
            ],
        )

    def test_a_json_file_gives_its_object(self) -> None:
        path = self.write("app.json", '{"HTTP_PORT": 9090, "HTTP_BIND": ["h", 1]}')
        [overrides] = self.load(path)
        self.assertEqual(overrides.data, {"HTTP_PORT": 9090, "HTTP_BIND": ["h", 1]})

    def test_the_files_are_loaded_in_their_order(self) -> None:
        first = self.write("first.json", '{"HTTP_PORT": 1}')
        second = self.write("second.ini", "HTTP_PORT = 2")
        self.assertEqual(
            [overrides.data for overrides in self.load(second, first)],
            [{"HTTP_PORT": "2"}, {"HTTP_PORT": 1}],
        )

    def test_a_file_that_cannot_be_read_is_a_problem(self) -> None:
        for name, text, problem in [
            ("app.yaml", "HTTP_PORT: 1", "no format for '.yaml'"),
            ("broken.json", "{", "Expecting property name"),
            ("list.json", "[]", "not a JSON object but list"),
            ("broken.ini", "[db", "not an option nor a section: line 1"),
            ("twice.ini", "A = 1\nA = 2", "option 'A' in section"),
            ("gone.json", None, "No such file"),
        ]:
            with self.subTest(name):
                path = self.tmp / name
                if text is not None:
                    self.write(name, text)
                [overrides] = self.load(path)
                self.assertEqual(overrides.data, {})
                [message] = overrides.problems
                self.assertIn(f"the file {str(path)!r}: ", message)
                self.assertIn(problem, message)

    def test_a_malformed_ini_line_is_told_by_its_number_alone(self) -> None:
        path = self.write("app.ini", "A = 1\nTOKEN s3cret\nB = 2\nPIN s3cret\n")
        [overrides] = self.load(path)
        [message] = overrides.problems
        self.assertIn("lines 2, 4", message)
        self.assertNotIn("s3cret", message)

    def test_a_percent_sign_of_an_ini_value_is_a_character(self) -> None:
        path = self.write("app.ini", "TOKEN = s3%cret\nRATE = 5%%\nREF = %(TOKEN)s\n")
        [overrides] = self.load(path)
        self.assertEqual(overrides.problems, ())
        self.assertEqual(
            overrides.data, {"TOKEN": "s3%cret", "RATE": "5%%", "REF": "%(TOKEN)s"}
        )

    def test_a_format_is_added_by_a_slot(self) -> None:
        class EnvFormat(BaseFormat):
            EXTENSIONS = frozenset({".env"})

            @t.override
            def parse(self, text: str) -> dict[str, object]:
                name, _, value = text.partition("=")
                return {name: value}

        class EnvFileLoader(FileLoader):
            env_format = Slot(EnvFormat)

        class EnvSettingsUnit(AppSettingsUnit):
            file_loader = Slot(EnvFileLoader)

        class EnvProject(AppProject):
            settings = Slot(EnvSettingsUnit)

        project = EnvProject()
        paths = (self.write("a.env", "HTTP_PORT=1"), self.write("b.json", "{}"))
        project.cli._cli_set_args(ProjectCliArgs(configs_files=paths))
        first, second = asyncio.run(project.settings.file_loader.load())
        self.assertEqual((first.data, first.problems), ({"HTTP_PORT": "1"}, ()))
        self.assertEqual((second.data, second.problems), ({}, ()))

    def test_an_extension_belongs_to_one_format(self) -> None:
        class Json5Format(JsonFormat):
            EXTENSIONS = frozenset({".json5", ".json"})

        with self.assertRaisesRegex(
            TypeError,
            r"BadFileLoader: '.json' is an extension of both json_format and "
            r"json5_format$",
        ):

            class BadFileLoader(FileLoader):
                json5_format = Slot(Json5Format)


class VaultLoader(BaseLoader):
    """A source of another kind: a secrets store."""

    @t.override
    async def load(self) -> list[Overrides]:
        return [Overrides("the vault", {"HTTP_TOKEN": "from the vault"})]


class VaultSettingsUnit(AppSettingsUnit):
    LOADERS = (*AppSettingsUnit.LOADERS, "vault_loader")
    vault_loader = Slot(VaultLoader)


class LoadersTestCase(TestCase):
    def test_a_loader_of_another_kind_is_added_by_a_slot(self) -> None:
        class VaultProject(AppProject):
            settings = Slot(VaultSettingsUnit)

        project = VaultProject()
        with mock.patch.dict(os.environ, {"TEST_HTTP_TOKEN": "env"}, clear=True):
            asyncio.run(project.settings.configure())
        self.assertEqual(project.settings.configs.HTTP_TOKEN, "from the vault")

    def test_the_loaders_must_be_slots_of_loaders(self) -> None:
        for name in ("configs", "nothing"):
            with (
                self.subTest(name),
                self.assertRaisesRegex(
                    TypeError,
                    rf"BadSettingsUnit.LOADERS: {name!r} is not a slot of a loader$",
                ),
            ):

                class BadSettingsUnit(SettingsUnit):
                    LOADERS = (*SettingsUnit.LOADERS, name)

    def test_joined_settings_list_the_loaders_of_all_bases(self) -> None:
        class KeysSettingsUnit(AppSettingsUnit):
            LOADERS = (*AppSettingsUnit.LOADERS, "keys_loader")
            keys_loader = Slot(VaultLoader)

        with self.assertRaisesRegex(
            TypeError,
            r"BadSettingsUnit.LOADERS lacks 'keys_loader' of "
            r"\S*KeysSettingsUnit.LOADERS: list the loaders of all bases$",
        ):

            class BadSettingsUnit(VaultSettingsUnit, KeysSettingsUnit):
                pass

        class JoinedSettingsUnit(VaultSettingsUnit, KeysSettingsUnit):
            LOADERS = (*KeysSettingsUnit.LOADERS, "vault_loader")
