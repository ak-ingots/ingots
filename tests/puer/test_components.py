import asyncio
import typing as t
import unittest

from ingots.puer import Component, Project, ProjectState, Slot, Unit, create_entity
from ingots.puer.components import is_configured

# the life of the components, in order
EVENTS: list[str] = []


class Store(Component):
    """A client of a store, which the server uses: it shuts down after it."""

    SHUTDOWN_ORDER = 9

    async def get(self, key: str) -> str:
        return self._data[key]

    @t.override
    async def _configure(self) -> None:
        await asyncio.sleep(0)
        EVENTS.append(f"configure {self.full_name}")
        self._data = {"key": "value"}

    @t.override
    async def _shut_down(self) -> None:
        EVENTS.append(f"shut down {self.full_name}")


class Cache(Store):
    SHUTDOWN_ORDER = 3


class Server(Component):
    SHUTDOWN_ORDER = 1
    project: "ShopProject"

    @t.override
    async def _configure(self) -> None:
        await self.project.storage.store
        EVENTS.append("configure server")

    @t.override
    async def _shut_down(self) -> None:
        EVENTS.append("shut down server")


class Storage(Unit):
    store = Slot(Store)
    cache = Slot(Cache)


class ShopProject(Project):
    storage = Slot(Storage)
    server = Slot(Server)


class Flaky(Component):
    """Fails its first configuration and its shutdown."""

    is_broken = True

    @t.override
    async def _configure(self) -> None:
        await asyncio.sleep(0)
        if self.is_broken:
            self.is_broken = False
            raise ConnectionError("the port is taken")

    @t.override
    async def _shut_down(self) -> None:
        raise ConnectionError("the socket is gone")


class FlakyProject(ShopProject):
    flaky = Slot(Flaky)


async def wait_for(component: Component) -> None:
    await component


class ConfigureTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        EVENTS.clear()

    async def test_an_awaited_component_is_configured_and_given_back(self) -> None:
        project = ShopProject()
        store = project.storage.store
        self.assertFalse(is_configured(store))

        configured = await store
        t.assert_type(configured, Store)
        self.assertIs(configured, store)
        self.assertEqual(await store.get("key"), "value")
        self.assertTrue(is_configured(store))

    async def test_a_component_is_configured_once(self) -> None:
        project = ShopProject()
        await asyncio.gather(
            wait_for(project.storage.store), wait_for(project.storage.store)
        )
        await project.storage.store
        self.assertEqual(EVENTS, ["configure storage.store"])

    async def test_a_component_configures_with_others(self) -> None:
        project = ShopProject()
        await project.server
        self.assertEqual(EVENTS, ["configure storage.store", "configure server"])

    async def test_a_failed_configuration_is_tried_again(self) -> None:
        project = FlakyProject()
        with self.assertRaisesRegex(ConnectionError, "the port is taken"):
            await project.flaky
        self.assertFalse(is_configured(project.flaky))
        self.assertTrue(is_configured(await project.flaky))

    async def test_a_cancelled_caller_does_not_cancel_the_configuration(self) -> None:
        project = ShopProject()
        impatient = asyncio.create_task(wait_for(project.storage.store))
        await asyncio.sleep(0)
        impatient.cancel()
        await project.storage.store
        self.assertTrue(impatient.cancelled())
        self.assertEqual(EVENTS, ["configure storage.store"])

    async def test_components_waiting_for_each_other_fail_naming_the_loop(self) -> None:
        class Loop(Component):
            project: "LoopProject"

            @t.override
            async def _configure(self) -> None:
                project = self.project
                await (project.second if self is project.first else project.first)

        class LoopProject(Project):
            first = Slot(Loop)
            second = Slot(Loop)

        project = LoopProject()
        with self.assertRaisesRegex(
            RuntimeError,
            "^the components wait for each other: first → second → first$",
        ):
            async with asyncio.timeout(5):
                await project.first

    async def test_components_comparing_equal_are_two(self) -> None:
        class Equal(Component):
            project: "EqualProject"

            @t.override
            def __eq__(self, other: object) -> bool:  # it does not hash either
                return isinstance(other, Equal)

            @t.override
            async def _configure(self) -> None:
                EVENTS.append(self.name)
                if self is self.project.first:
                    await self.project.second

        class EqualProject(Project):
            first = Slot(Equal)
            second = Slot(Equal)

        project = EqualProject()
        await project.first
        self.assertEqual(EVENTS, ["first", "second"])

    def test_the_shutdown_order_is_1_to_9_5_by_default(self) -> None:
        class Default(Component):
            pass

        self.assertEqual(Default.SHUTDOWN_ORDER, 5)
        for order in (0, 10, 5.0):  # 1 and 9 are of the server and the store
            with (
                self.subTest(order=order),
                self.assertRaisesRegex(
                    TypeError, rf"Wrong.SHUTDOWN_ORDER: {order} is not 1 to 9$"
                ),
            ):

                class Wrong(Component):
                    SHUTDOWN_ORDER = order  # type: ignore[assignment]


class ShutDownTestCase(unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        EVENTS.clear()

    async def test_the_configured_components_shut_down_by_order(self) -> None:
        project = ShopProject()
        store = await project.storage.store
        await project.storage.cache
        await project.server
        EVENTS.clear()
        await project._do_shut_down()
        self.assertEqual(
            EVENTS,
            ["shut down server", "shut down storage.cache", "shut down storage.store"],
        )
        self.assertFalse(is_configured(store))

    async def test_a_component_never_awaited_does_not_shut_down(self) -> None:
        project = ShopProject()
        project.storage.cache
        await project.storage.store
        await project._do_shut_down()
        self.assertEqual(EVENTS, ["configure storage.store", "shut down storage.store"])

    async def test_the_components_of_one_order_shut_down_together(self) -> None:
        both = asyncio.Barrier(2)

        class Meeting(Component):
            @t.override
            async def _shut_down(self) -> None:
                await both.wait()
                EVENTS.append(self.name)

        class MeetingProject(Project):
            first = Slot(Meeting)
            second = Slot(Meeting)

        project = MeetingProject()
        await project.first
        await project.second
        async with asyncio.timeout(5):
            await project._do_shut_down()
        self.assertCountEqual(EVENTS, ["first", "second"])

    async def test_a_component_out_of_the_slots_shuts_down_too(self) -> None:
        project = ShopProject()
        await create_entity(Store, project, "spare")
        await project._do_shut_down()
        self.assertEqual(EVENTS, ["configure spare", "shut down spare"])

    async def test_a_failed_shutdown_is_logged_and_stops_no_other(self) -> None:
        project = FlakyProject()
        project.flaky.is_broken = False
        await project.flaky
        await project.storage.store
        with self.assertLogs("ingots.puer.components.lifecycle", "ERROR") as logs:
            await project._do_shut_down()
        [record] = logs.records
        self.assertEqual(
            record.getMessage(),
            "flaky failed to shut down: ConnectionError('the socket is gone')",
        )
        self.assertTrue(record.exc_info)
        self.assertEqual(EVENTS[-1], "shut down storage.store")

    async def test_a_running_configuration_is_waited_for(self) -> None:
        project = FlakyProject()
        running = asyncio.gather(
            wait_for(project.storage.store),
            wait_for(project.flaky),  # it fails meanwhile
            return_exceptions=True,
        )
        await asyncio.sleep(0)
        await project._do_shut_down()
        self.assertEqual(EVENTS, ["configure storage.store", "shut down storage.store"])
        await running

    async def test_the_project_shuts_down_once_itself_first(self) -> None:
        class ReleasingProject(ShopProject):
            @t.override
            async def _shut_down(self) -> None:
                EVENTS.append(self.state.value)
                raise RuntimeError("boom")  # the components shut down even so

        project = ReleasingProject()
        self.assertIs(project.state, ProjectState.ACTIVE)
        await project.storage.store
        with self.assertRaisesRegex(RuntimeError, "boom"):
            await project._do_shut_down()
        self.assertIs(project.state, ProjectState.SHUT_DOWN)
        await project._do_shut_down()
        self.assertEqual(
            EVENTS,
            ["configure storage.store", "shutting down", "shut down storage.store"],
        )

    async def test_no_component_is_configured_from_the_shutdown_on(self) -> None:
        class LateProject(ShopProject):
            @t.override
            async def _shut_down(self) -> None:
                await self.storage.store

        project = LateProject()
        with self.assertRaisesRegex(
            RuntimeError, "^storage.store: the project is shutting down, no component"
        ):
            await project._do_shut_down()
        with self.assertRaisesRegex(
            RuntimeError, "^storage.store: the project is shut down, no component"
        ):
            await project.storage.store
        self.assertEqual(EVENTS, [])

    async def test_a_project_forgetting_super_still_runs_its_components(self) -> None:
        class CarelessProject(ShopProject):
            def __init__(self) -> None:
                pass  # no super().__init__()

        project = CarelessProject()
        await project.storage.store
        await project._do_shut_down()
        self.assertEqual(EVENTS, ["configure storage.store", "shut down storage.store"])
