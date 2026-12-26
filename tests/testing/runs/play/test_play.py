import unittest

from ingots.testing import ProjectFixture, ProjectTestCase

from . import SEEN, OtherProject, PlayProject


class PlayScenario(ProjectTestCase):
    project = ProjectFixture(PlayProject, configs={"PLAY_NAME": "scenario"})
    other = ProjectFixture(OtherProject)

    async def test_the_game_of_the_run(self) -> None:
        configs = self.project.settings.configs
        SEEN.append(
            {
                "test": "game",
                "host": configs.PLAY_HOST,
                "port": configs.PLAY_PORT,
                "name": configs.PLAY_NAME,
                "is_configure_logging": configs.IS_CONFIGURE_LOGGING,
                "host of the other": self.other.settings.configs.PLAY_HOST,
            }
        )

    async def test_the_second(self) -> None:
        SEEN.append({"test": "second"})


class SurprisingScenario(ProjectTestCase):
    """A bug known, gone when the run asks it to by ``PLAY_NAME``."""

    project = ProjectFixture(PlayProject)

    @unittest.expectedFailure
    async def test_a_known_bug(self) -> None:
        SEEN.append({"test": "known bug"})
        self.assertEqual(self.project.settings.configs.PLAY_NAME, "surprise")


class FailingScenario(ProjectTestCase):
    """Fails and errs when the run asks it to by ``PLAY_NAME``."""

    project = ProjectFixture(PlayProject)

    async def test_errs_when_asked(self) -> None:
        SEEN.append({"test": "erring"})
        if self.project.settings.configs.PLAY_NAME == "fail":
            raise RuntimeError("asked to err")

    async def test_fails_when_asked(self) -> None:
        SEEN.append({"test": "failing"})
        self.assertNotEqual(self.project.settings.configs.PLAY_NAME, "fail")
