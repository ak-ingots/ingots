import asyncio

from ingots.defaults.logging.context import LogContext, LogContextVar, get_log_context

from tests import TestCase

REQUEST_ID = LogContextVar[str]("test_request_id")
RUN_ID = LogContextVar[int]("test_run_id")


class LogContextTestCase(TestCase):
    def test_a_bound_value_is_in_the_context_for_the_block(self) -> None:
        with REQUEST_ID.bind("outer"):
            with REQUEST_ID.bind("inner"), RUN_ID.bind(7):
                self.assertEqual(
                    get_log_context(), {"test_request_id": "inner", "test_run_id": 7}
                )
                self.assertEqual(
                    str(get_log_context()), "test_request_id=inner test_run_id=7"
                )
            self.assertEqual(REQUEST_ID.get(), "outer")
        self.assertEqual(get_log_context(), {})

    def test_a_value_not_bound_is_the_default_or_an_error(self) -> None:
        self.assertIsNone(REQUEST_ID.get(None))
        with self.assertRaises(LookupError):
            REQUEST_ID.get()

    def test_a_task_keeps_its_own_value(self) -> None:
        async def handle(request_id: str) -> LogContext:
            with REQUEST_ID.bind(request_id):
                await asyncio.sleep(0)
                return get_log_context()

        async def handle_both() -> tuple[LogContext, LogContext]:
            return await asyncio.gather(handle("a"), handle("b"))

        self.assertEqual(
            list(asyncio.run(handle_both())),
            [{"test_request_id": "a"}, {"test_request_id": "b"}],
        )

    def test_a_name_is_declared_once(self) -> None:
        with self.assertRaisesRegex(ValueError, "'test_request_id' is declared"):
            LogContextVar[str]("test_request_id")
