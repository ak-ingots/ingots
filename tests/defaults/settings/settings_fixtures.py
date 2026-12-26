"""An addon with configs of its own, another, and an application joining them."""

import enum

from ingots.defaults import Project
from ingots.defaults.settings import SettingsUnit
from ingots.defaults.settings.configs import (
    BoolConfig,
    Configs,
    EnumConfig,
    IntConfig,
    SecureStrConfig,
    StrConfig,
    TupleConfig,
)
from ingots.puer import Slot


class Mode(enum.Enum):
    FAST = "fast"
    SAFE = "safe"


class HttpConfigs(Configs):
    HTTP_PORT = IntConfig(8080)
    HTTP_BIND = TupleConfig(("localhost", 8080))
    HTTP_TOKEN = SecureStrConfig("secret")


class HttpSettingsUnit(SettingsUnit):
    configs = Slot(HttpConfigs)


class HttpProject(Project):
    env_configs_prefix = "TEST"
    settings = Slot(HttpSettingsUnit)


class DbConfigs(Configs):
    DB_NAME = StrConfig("app")
    DB_MODE = EnumConfig(Mode.SAFE)


class DbSettingsUnit(SettingsUnit):
    configs = Slot(DbConfigs)


class DbProject(Project):
    env_configs_prefix = "TEST"
    settings = Slot(DbSettingsUnit)


class AppConfigs(HttpConfigs, DbConfigs):
    pass


class AppSettingsUnit(HttpSettingsUnit, DbSettingsUnit):
    configs = Slot(AppConfigs)


class AppProject(HttpProject, DbProject):
    settings = Slot(AppSettingsUnit)


class StrictConfigs(AppConfigs):
    IS_STRICT_CONFIGS = BoolConfig(True)


class StrictSettingsUnit(AppSettingsUnit):
    configs = Slot(StrictConfigs)


class StrictProject(AppProject):
    settings = Slot(StrictSettingsUnit)
