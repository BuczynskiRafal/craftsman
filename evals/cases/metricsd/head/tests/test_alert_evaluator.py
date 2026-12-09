import io
import unittest

from metricsd.alerts.evaluator import Evaluator
from metricsd.alerts.notify import Notifier, format_event
from metricsd.alerts.rules import AlertRule
from metricsd.alerts.silences import load_silences
from metricsd.query.engine import QueryEngine
from metricsd.timeutil import format_timestamp
from tests.helpers import HOUR, MINUTE, SECOND, T0, key, make_store

CPU_A = key("cpu", host="a")
CPU_B = key("cpu", host="b")


class EvaluatorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = make_store(
            {
                CPU_A: [(T0 + i * 15 * SECOND, 0.95) for i in range(40)],
                CPU_B: [(T0 + i * 15 * SECOND, 0.20) for i in range(40)],
            }
        )
        self.evaluator = Evaluator(QueryEngine(self.store))
        self.rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.9, for_ms=MINUTE, severity="page", summary="CPU high")

    def test_fires_after_for_and_only_once(self) -> None:
        self.assertEqual(self.evaluator.evaluate([self.rule], T0 + 2 * MINUTE), [])
        events = self.evaluator.evaluate([self.rule], T0 + 3 * MINUTE)
        self.assertEqual([(e.key, e.status) for e in events], [(CPU_A, "firing")])
        self.assertEqual(events[0].since, T0 + 2 * MINUTE)
        self.assertEqual(self.evaluator.evaluate([self.rule], T0 + 4 * MINUTE), [])

    def test_resolves_when_value_drops(self) -> None:
        self.evaluator.evaluate([self.rule], T0 + 2 * MINUTE)
        self.evaluator.evaluate([self.rule], T0 + 3 * MINUTE)
        self.store.extend(CPU_A, [(T0 + 10 * MINUTE + i * 15 * SECOND, 0.1) for i in range(8)])
        events = self.evaluator.evaluate([self.rule], T0 + 12 * MINUTE)
        self.assertEqual([(e.key, e.status) for e in events], [(CPU_A, "resolved")])

    def test_resolves_when_series_disappears(self) -> None:
        rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.9)
        self.assertEqual(len(self.evaluator.evaluate([rule], T0 + 2 * MINUTE)), 1)
        events = self.evaluator.evaluate([rule], T0 + HOUR)
        self.assertEqual([(e.key, e.status) for e in events], [(CPU_A, "resolved")])

    def test_silenced_events_are_marked(self) -> None:
        rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.9)
        silences = load_silences([{"matchers": '{alertname="cpu_high",host="a"}', "until": str(T0 + HOUR)}])
        events = self.evaluator.evaluate([rule], T0 + 2 * MINUTE, silences)
        self.assertTrue(events[0].silenced)
        later = Evaluator(QueryEngine(self.store)).evaluate([rule], T0 + 2 * MINUTE, silences)
        self.assertTrue(later[0].silenced)

    def test_event_labels(self) -> None:
        rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.9, severity="page")
        event = self.evaluator.evaluate([rule], T0 + 2 * MINUTE)[0]
        self.assertEqual(event.labels(), {"host": "a", "alertname": "cpu_high", "severity": "page"})


class NotifyTests(unittest.TestCase):
    def test_format_and_send(self) -> None:
        store = make_store({CPU_A: [(T0 + i * 15 * SECOND, 0.95) for i in range(8)]})
        rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.9, severity="page", summary="CPU high")
        events = Evaluator(QueryEngine(store)).evaluate([rule], T0 + 2 * MINUTE)
        line = format_event(events[0])
        self.assertEqual(
            line,
            f'FIRING [page] cpu_high cpu{{host="a"}} value=0.95 at {format_timestamp(T0 + 2 * MINUTE)}'
            f" (since {format_timestamp(T0 + 2 * MINUTE)}): CPU high",
        )
        out = io.StringIO()
        notifier = Notifier(out)
        notifier.send(events)
        self.assertEqual(out.getvalue(), line + "\n")
        self.assertEqual(notifier.sent, 1)

    def test_silenced_events_are_not_sent(self) -> None:
        store = make_store({CPU_A: [(T0 + i * 15 * SECOND, 0.95) for i in range(8)]})
        rule = AlertRule("cpu_high", "avg(cpu[1m])", ">", 0.9)
        silences = load_silences([{"matchers": '{alertname="cpu_high"}', "until": str(T0 + HOUR)}])
        events = Evaluator(QueryEngine(store)).evaluate([rule], T0 + 2 * MINUTE, silences)
        out = io.StringIO()
        notifier = Notifier(out)
        notifier.send(events)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(notifier.suppressed, 1)


if __name__ == "__main__":
    unittest.main()
