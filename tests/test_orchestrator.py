from unittest import TestCase
from unittest.mock import Mock, call

from contracts import Listing, Notifier, Rule, Source
from orchestrator import run_once


class CycleTest(TestCase):
    def setUp(self):
        self.items = [Listing(str(i), "Sac", i) for i in range(3)]
        self.source = Mock(spec=Source)
        self.source.fetch.return_value = self.items
        self.output = Mock(spec=Notifier)

    def test_all_rules_required(self):
        first, second = Mock(spec=Rule), Mock(spec=Rule)
        first.accepts.side_effect = [False, True, True]
        second.accepts.side_effect = [False, True]
        run_once(self.source, (first, second), self.output)
        self.output.send.assert_called_once_with(self.items[2])

    def test_no_rules(self):
        run_once(self.source, (), self.output)
        self.assertEqual(self.output.send.call_args_list, [call(i) for i in self.items])
