import asyncio
import gc
import typing as t
import unittest
import warnings

from ingots.defaults.operations import Caller

from .events_fixtures import AUDIT, EventsProject, FullProject, Paid
from tests import TestCase

LOGGER = "ingots.defaults.operations"
CUSTOMER: t.Final = Caller(uid="customer")
STAFF: t.Final = Caller(uid="staff", permissions=AUDIT)


def publish(project: EventsProject, amount: int, caller: Caller = CUSTOMER) -> None:
    metadata = project.operations.create_metadata(caller=caller)
    project.events.publish(project.shop.ev_paid, Paid(amount=amount), metadata)


class PublishTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    async def test_the_subscribers_run_in_the_background(self) -> None:
        project = EventsProject()
        publish(project, 5)
        self.assertEqual(project.shop.seen, [])  # the flow goes on first
        await project.events.join()
        self.assertEqual(project.shop.seen, ["receipt 5"])

    async def test_a_subscriber_fails_and_is_refused_alone(self) -> None:
        project = FullProject()
        with self.assertLogs(LOGGER, "WARNING") as logs:
            publish(project, 5, CUSTOMER)
            await project.events.join()
        self.assertEqual(project.shop.seen, ["receipt 5", "label 5"])
        skipped, failed = logs.output
        self.assertIn("<AuditOperation>: skipped", skipped)
        self.assertIn("<BrokenOperation>: failure ignored", failed)

    async def test_the_subscribers_run_for_the_caller_of_the_publisher(self) -> None:
        project = FullProject()
        publish(project, 5, STAFF)
        await project.events.join()
        self.assertIn("audit 5", project.shop.seen)

    async def test_the_shutdown_waits_for_the_subscribers_and_those_they_tell(
        self,
    ) -> None:
        project = FullProject()
        publish(project, 5)
        await project._do_shut_down()
        self.assertEqual(project.shop.seen, ["receipt 5", "label 5"])

    async def test_a_subscriber_done_is_not_kept(self) -> None:
        project = EventsProject()
        publish(project, 5)
        await project.events.join()
        await asyncio.sleep(0)
        tasks = [item for item in gc.get_objects() if isinstance(item, asyncio.Task)]
        self.assertEqual([task for task in tasks if task.done()], [])


class HoldTestCase(TestCase, unittest.IsolatedAsyncioTestCase):
    @t.override
    def setUp(self) -> None:
        self.project = EventsProject()
        self.events, self.seen = self.project.events, self.project.shop.seen

    async def test_a_hold_sends_when_it_ends(self) -> None:
        async with self.events.hold():
            publish(self.project, 5)
            await self.events.join()
            self.assertEqual(self.seen, [])
        await self.events.join()
        self.assertEqual(self.seen, ["receipt 5"])

    async def test_a_hold_sends_though_its_block_raises(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "after the change"):
            async with self.events.hold():
                publish(self.project, 5)
                raise RuntimeError("after the change")
        await self.events.join()
        self.assertEqual(self.seen, ["receipt 5"])

    async def test_a_discard_drops_what_the_scope_holds(self) -> None:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            async with self.events.hold() as held:
                publish(self.project, 5)
                held.discard()
                publish(self.project, 6)
            await self.events.join()
            gc.collect()
        self.assertEqual(self.seen, ["receipt 6"])
        # the run dropped is closed: none warns it was never awaited
        self.assertEqual([str(warning.message) for warning in caught], [])

    async def test_a_nested_hold_gives_its_events_to_the_outer(self) -> None:
        async with self.events.hold():
            async with self.events.hold():
                publish(self.project, 5)
            async with self.events.hold() as inner:
                publish(self.project, 6)
                inner.discard()
            await self.events.join()
            self.assertEqual(self.seen, [])
        await self.events.join()
        self.assertEqual(self.seen, ["receipt 5"])

    async def test_a_discard_drops_what_the_nested_scopes_gave(self) -> None:
        async with self.events.hold() as outer:
            async with self.events.hold():
                publish(self.project, 5)
            outer.discard()
        await self.events.join()
        self.assertEqual(self.seen, [])

    async def test_the_tasks_of_a_hold_publish_into_it(self) -> None:
        async with self.events.hold():
            await asyncio.create_task(self._publish_later(5))
            await self.events.join()
            self.assertEqual(self.seen, [])
        await self.events.join()
        self.assertEqual(self.seen, ["receipt 5"])

    async def test_a_task_outliving_its_hold_publishes_on_its_own(self) -> None:
        async with self.events.hold():
            task = asyncio.create_task(self._publish_later(5))
        await task
        await self.events.join()
        self.assertEqual(self.seen, ["receipt 5"])

    async def test_a_hold_of_a_task_outliving_the_outer_sends_itself(self) -> None:
        async def hold_later() -> None:
            await asyncio.sleep(0)
            async with self.events.hold():
                publish(self.project, 5)

        async with self.events.hold():
            task = asyncio.create_task(hold_later())
        await task
        await self.events.join()
        self.assertEqual(self.seen, ["receipt 5"])

    async def _publish_later(self, amount: int) -> None:
        await asyncio.sleep(0)
        publish(self.project, amount)
