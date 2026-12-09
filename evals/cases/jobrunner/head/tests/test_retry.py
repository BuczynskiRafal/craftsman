import unittest

from jobrunner.errors import JobDefinitionError
from jobrunner.retry import NO_RETRY, RetryPolicy, policy_from_dict


class RetryTests(unittest.TestCase):
    def test_delays_grow_and_are_capped(self) -> None:
        policy = RetryPolicy(max_attempts=5, base_delay=1.0, factor=3.0, max_delay=10.0)
        self.assertEqual(list(policy.delays()), [1.0, 3.0, 9.0, 10.0])
        self.assertEqual(policy.delay_for(1), 1.0)
        self.assertEqual(policy.total_delay(), 23.0)

    def test_attempts_are_numbered_from_one(self) -> None:
        with self.assertRaises(ValueError):
            RetryPolicy(max_attempts=2).delay_for(0)

    def test_should_retry(self) -> None:
        policy = RetryPolicy(max_attempts=3, retry_on=(TimeoutError,))
        self.assertTrue(policy.should_retry(1, TimeoutError()))
        self.assertTrue(policy.should_retry(2, TimeoutError()))
        self.assertFalse(policy.should_retry(3, TimeoutError()))
        self.assertFalse(policy.should_retry(1, ValueError()))

    def test_no_retry(self) -> None:
        self.assertEqual(NO_RETRY.retries, 0)
        self.assertFalse(NO_RETRY.should_retry(1, RuntimeError()))

    def test_invalid(self) -> None:
        for kwargs in ({"max_attempts": 0}, {"base_delay": -1}, {"factor": 0.5}):
            with self.assertRaises(JobDefinitionError):
                RetryPolicy(**kwargs)

    def test_from_dict(self) -> None:
        default = RetryPolicy(max_attempts=2, base_delay=5)
        policy = policy_from_dict({"attempts": 4}, default)
        self.assertEqual((policy.max_attempts, policy.base_delay), (4, 5.0))
        self.assertIs(policy_from_dict(None, default), default)
        with self.assertRaises(JobDefinitionError):
            policy_from_dict({"tries": 3})
        with self.assertRaises(JobDefinitionError):
            policy_from_dict({"attempts": "many"})
        self.assertEqual(policy.to_dict()["attempts"], 4)
