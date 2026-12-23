#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Reconnect of SmartDevicePlugin after a lost connection."""

import tempfile
import unittest

from tests.sdp_harness import load_sdp_plugin


class TestReconnect(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.rig = load_sdp_plugin(
            self._tmp.name, 'tests.fixture_sdp_plugin', 'FixtureSDP', '', params={'autoreconnect': True}
        )
        self.rig.plugin.run()
        self.reconnect_job = self.rig.plugin.get_fullname() + '_reconnect'

    def tearDown(self):
        self.rig.plugin.stop()
        self._tmp.cleanup()

    def test_lost_connection_schedules_reconnect(self):
        self.rig.connection.close()

        self.assertIsNotNone(self.rig.job(self.reconnect_job))

    def test_no_reconnect_scheduled_if_transport_reconnects_itself(self):
        self.rig.connection.SELF_RECONNECTS = True

        self.rig.connection.close()

        self.assertIsNone(self.rig.job(self.reconnect_job))

    def _job(self, name=None):
        job = self.rig.job(name or self.reconnect_job)
        assert job is not None, 'job not scheduled'
        return job

    def _device_down(self):
        """Make every further connection attempt fail and drop the connection."""
        attempts = []
        self.rig.connection._open = lambda: bool(attempts.append(1))
        self.rig.connection.close()
        return attempts

    def _run_reconnect_job(self):
        job = self._job()
        job.next = None
        job.fire()

    def _delay(self):
        shtime = self.rig.plugin.shtime
        assert shtime is not None
        return (self._job().next - shtime.now()).total_seconds()

    def test_failed_attempt_is_retried_after_retry_cycle(self):
        attempts = self._device_down()

        for _ in range(3):
            self._run_reconnect_job()
            self.assertIsNotNone(self._job().next)
            self.assertAlmostEqual(30, self._delay(), delta=2)

        self.assertEqual(3, len(attempts))

    def test_successful_attempt_ends_retries(self):
        self._device_down()
        del self.rig.connection._open

        self._run_reconnect_job()

        self.assertTrue(self.rig.connection.connected())
        self.assertIsNone(self.rig.job(self.reconnect_job))

    def test_lost_again_after_successful_reconnect(self):
        self._device_down()
        del self.rig.connection._open
        self._run_reconnect_job()

        self.rig.connection.close()

        self.assertAlmostEqual(5, self._delay(), delta=2)

    def test_disconnect_during_attempt_adds_no_second_job(self):
        self._device_down()
        job = self._job()
        during = []

        def _open():
            self.rig.plugin.on_disconnect('test')
            during.append(self.rig.job(self.reconnect_job))
            return False

        self.rig.connection._open = _open
        job.fire()

        self.assertEqual([job], during)

    def test_attempt_raising_is_retried(self):
        self._device_down()

        def _open():
            raise OSError('unreachable')

        self.rig.connection._open = _open
        job = self._job()
        job.next = None
        with self.assertRaises(OSError):
            job.fire()

        self.assertIsNotNone(self._job().next)

    def test_no_retry_after_stop_during_attempt(self):
        self._device_down()

        def _open():
            self.rig.plugin.stop()
            return True

        self.rig.connection._open = _open
        self._run_reconnect_job()

        self.assertIsNone(self.rig.job(self.reconnect_job))
        self.assertFalse(self.rig.connection.connected())

    def test_failed_first_connect_is_retried(self):
        self.rig.plugin.stop()
        self.rig.connection._open = lambda: False

        self.rig.plugin.run()

        self.assertAlmostEqual(30, self._delay(), delta=2)

    def test_initial_read_is_scheduled_again_after_reconnect(self):
        self.rig.plugin._resume_initial_read = True
        first = self._job('read_initial_values')
        first.next = None
        first.fire()

        self.rig.connection.close()
        self._run_reconnect_job()

        self.assertIsNotNone(self._job('read_initial_values').next)


if __name__ == '__main__':
    unittest.main(verbosity=2)
