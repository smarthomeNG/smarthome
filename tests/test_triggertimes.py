#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2019 Bernd Meiners                      Bernd.Meiners@mail.de
#########################################################################
#  This file is part of SmartHomeNG
#  https://github.com/smarthomeNG/smarthome
#  http://knx-user-forum.de/
#
#  SmartHomeNG is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  SmartHomeNG is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with SmartHomeNG If not, see <http://www.gnu.org/licenses/>.
#########################################################################

from . import common
import unittest
import logging
import datetime
import os

import dateutil.tz

from tests.mock.core import MockSmartHome

from lib.triggertimes import Crontab, Skytime

try:
    import ephem as _ephem_check

    HAS_EPHEM = True
except ImportError:
    HAS_EPHEM = False

from lib.shtime import Shtime
from lib.orb import Orb

common.register_shng_log_levels()

logger = logging.getLogger(__name__)

BERLIN_LON = 13.4050
BERLIN_LAT = 52.5200
BERLIN_ELEV = 34


def _make_sky_env(tz='Europe/Berlin'):
    """Set up a minimal Shtime + Orb('sun') environment and register it with
    Skytime, mirroring how bin/smarthome.py wires sh.shtime/sh.sun/sh.moon."""
    import lib.shtime as _m

    _m._shtime_instance = None

    class _Sh:
        _default_language = 'de'

        def get_config_file(self, basename, extension='.yaml'):
            base = os.path.join(os.path.dirname(__file__), 'resources', 'etc')
            return os.path.join(base, basename + extension)

    shtime = Shtime(_Sh())
    shtime.set_tz(tz)
    sun = Orb('sun', BERLIN_LON, BERLIN_LAT, BERLIN_ELEV)

    class _SkySh:
        def __init__(self, shtime, sun):
            self.shtime = shtime
            self.sun = sun
            self.moon = sun  # unused by these tests, just needs to exist

    Skytime.set_smarthome_reference(_SkySh(shtime, sun))
    return shtime, sun


class TestCrontabClockChange(unittest.TestCase):
    """Europe/Berlin 2026: 02:00-03:00 repeats on 25.10. and is skipped on 29.03."""

    def setUp(self):
        self.tz = dateutil.tz.gettz('Europe/Berlin')

    def _utc(self, month, day, hour, minute=0):
        return datetime.datetime(2026, month, day, hour, minute, tzinfo=dateutil.tz.tzutc())

    def _fires(self, triggertime, begin, end):
        """UTC times a crontab fires in (begin, end], recalculated after each run like the scheduler does."""
        crontab = Crontab(triggertime)
        fires = []
        now = begin
        while True:
            nxt = crontab.get_next(now.astimezone(self.tz))
            self.assertGreater(nxt.timestamp(), now.timestamp())
            if nxt.timestamp() > end.timestamp():
                return fires
            fires.append(nxt.astimezone(dateutil.tz.tzutc()))
            now = fires[-1]

    def test_interval_runs_through_repeated_hour(self):
        begin, end = self._utc(10, 24, 23, 30), self._utc(10, 25, 2, 30)
        expected = [begin + datetime.timedelta(minutes=5 * i) for i in range(1, 37)]
        self.assertEqual(self._fires('*/5 * * * *', begin, end), expected)

    def test_hourly_runs_in_both_passes(self):
        fires = self._fires('30 * * * *', self._utc(10, 24, 23), self._utc(10, 25, 3))
        self.assertEqual(
            fires,
            [self._utc(10, 24, 23, 30), self._utc(10, 25, 0, 30), self._utc(10, 25, 1, 30), self._utc(10, 25, 2, 30)],
        )

    def test_interval_within_fixed_hour_runs_in_both_passes(self):
        fires = self._fires('*/30 2 * * *', self._utc(10, 24, 23), self._utc(10, 25, 12))
        self.assertEqual(
            fires,
            [self._utc(10, 25, 0, 0), self._utc(10, 25, 0, 30), self._utc(10, 25, 1, 0), self._utc(10, 25, 1, 30)],
        )

    def test_fixed_time_in_repeated_hour_runs_once(self):
        fires = self._fires('30 2 * * *', self._utc(10, 24, 12), self._utc(10, 26, 12))
        self.assertEqual(fires, [self._utc(10, 25, 0, 30), self._utc(10, 26, 1, 30)])

    def test_fixed_time_not_repeated_when_asked_during_second_pass(self):
        # 01:10 UTC is 02:10 CET, the second pass
        nxt = Crontab('30 2 * * *').get_next(self._utc(10, 25, 1, 10).astimezone(self.tz))
        self.assertEqual(nxt.timestamp(), self._utc(10, 26, 1, 30).timestamp())

    def test_cached_result_is_not_compared_by_wall_time(self):
        crontab = Crontab('*/5 * * * *')
        first = crontab.get_next(self._utc(10, 25, 0, 52).astimezone(self.tz))
        self.assertEqual(first.timestamp(), self._utc(10, 25, 0, 55).timestamp())
        nxt = crontab.get_next(self._utc(10, 25, 1, 1).astimezone(self.tz))
        self.assertEqual(nxt.timestamp(), self._utc(10, 25, 1, 5).timestamp())

    def test_interval_runs_through_skipped_hour(self):
        begin, end = self._utc(3, 29, 0, 30), self._utc(3, 29, 1, 30)
        expected = [begin + datetime.timedelta(minutes=5 * i) for i in range(1, 13)]
        self.assertEqual(self._fires('*/5 * * * *', begin, end), expected)

    def test_fixed_time_in_skipped_hour_runs_one_hour_later(self):
        # 02:30 does not exist on 29.03.: the job runs once, at 03:30 CEST (01:30 UTC)
        fires = self._fires('30 2 * * *', self._utc(3, 28, 12), self._utc(3, 30, 12))
        self.assertEqual(fires, [self._utc(3, 29, 1, 30), self._utc(3, 30, 0, 30)])
        nxt = Crontab('30 2 * * *').get_next(self._utc(3, 29, 1, 10).astimezone(self.tz))
        self.assertEqual((nxt.hour, nxt.minute, nxt.timestamp()), (3, 30, self._utc(3, 29, 1, 30).timestamp()))

    def test_fixed_times_around_skipped_hour_run_in_order(self):
        fires = self._fires('0,45 2,3 * * *', self._utc(3, 29, 0), self._utc(3, 29, 12))
        self.assertEqual(fires, [self._utc(3, 29, 1, 0), self._utc(3, 29, 1, 45)])


class TestCrontab(unittest.TestCase):
    def test__begin(self):
        logger.warning('')
        logger.warning('=== Begin Crontab Tests:')

    def test_zz_end(self):
        logger.warning('')
        logger.warning('=== End Crontab Tests.')

    def setUp(self):
        pass

    def test_parse(self):
        c = Crontab('0 0 * *')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, [0])
        self.assertEqual(c.day_range, list(range(1, 32)))
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, list(range(1, 13)))

        c = Crontab('@yearly')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, [0])
        self.assertEqual(c.day_range, [1])
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, [1])

        c = Crontab('@annually')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, [0])
        self.assertEqual(c.day_range, [1])
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, [1])

        c = Crontab('@monthly')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, [0])
        self.assertEqual(c.day_range, [1])
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, list(range(1, 13)))

        c = Crontab('@weekly')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, [0])
        self.assertEqual(c.day_range, list(range(1, 32)))
        self.assertEqual(c.weekday_range, [0])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, list(range(1, 13)))

        c = Crontab('@daily')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, [0])
        self.assertEqual(c.day_range, list(range(1, 32)))
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, list(range(1, 13)))

        c = Crontab('@midnight')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, [0])
        self.assertEqual(c.day_range, list(range(1, 32)))
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, list(range(1, 13)))

        c = Crontab('@hourly')
        self.assertEqual(c.minute_range, [0])
        self.assertEqual(c.hour_range, list(range(0, 24)))
        self.assertEqual(c.day_range, list(range(1, 32)))
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, list(range(1, 13)))

        c = Crontab('8 * * * *')
        self.assertEqual(c.minute_range, [8])
        self.assertEqual(c.hour_range, list(range(0, 24)))
        self.assertEqual(c.day_range, list(range(1, 32)))
        self.assertEqual(c.weekday_range, [0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(c.second_range, [0])
        self.assertEqual(c.month_range, list(range(1, 13)))

        #    self.assertEqual(parse_time_parameter(now, '0 0 * * *'), datetime.datetime(year, 1, 2, 0, 0) )

    def test_minutes(self):

        # something easy
        year = 2019
        month = 1
        day = 1
        hour = 12
        minute = 0
        second = 0
        now = datetime.datetime(year, month, day, hour, minute, second)

        c = Crontab('0 0 * * *')
        self.assertEqual(c.get_next(now), datetime.datetime(year, month, day + 1, 0, 0))

        now = datetime.datetime(year, month, day, hour, minute, second)
        c = Crontab('8 * * * *')
        self.assertEqual(c.get_next(now), datetime.datetime(year, month, day, 12, 8, 0))

        year = 2019
        month = 1
        day = 1
        hour = 15
        minute = 58
        second = 50
        now = datetime.datetime(year, month, day, hour, minute, second)

        c = Crontab('*/10 */2 * * * *')
        n = c.get_next(now)
        # logger.warning(f"{now} --> {n}")
        self.assertEqual(n, datetime.datetime(year, month, day, 16, 0, 0))

        year = 2019
        month = 1
        day = 1
        hour = 15
        minute = 58
        second = 50
        now = datetime.datetime(year, month, day, hour, minute, second)

        self.assertEqual(Crontab('59 12 24 12 *').get_next(now), datetime.datetime(year, 12, 24, 12, 59))
        self.assertEqual(Crontab('59 12 24 12 6').get_next(now), datetime.datetime(2023, 12, 24, 12, 59))

        logger.warning('\ncheck crontab presets')

        logger.warning('\ncheck crontab day substitution')
        self.assertEqual(Crontab('59 12 24 12 sun').get_next(now), datetime.datetime(2023, 12, 24, 12, 59))
        logger.warning('\n--------------------')
        self.assertEqual(Crontab('59 12 24 12 mOn').get_next(now), datetime.datetime(2029, 12, 24, 12, 59))
        logger.warning('\n--------------------')
        self.assertEqual(Crontab('59 12 24 12 Mo').get_next(now), datetime.datetime(2029, 12, 24, 12, 59))
        self.assertEqual(Crontab('59 12 24 12 Fri').get_next(now), datetime.datetime(2021, 12, 24, 12, 59))

        self.assertEqual(Crontab('59 23 31 12 *').get_next(now), datetime.datetime(year, 12, 31, 23, 59))

        self.assertEqual(Crontab('11 11 29 2 *').get_next(now), datetime.datetime(2020, 2, 29, 11, 11))
        self.assertEqual(Crontab('11 11 29 2 6').get_next(now), datetime.datetime(2032, 2, 29, 11, 11))

        year = 2019
        month = 10
        day = 31
        hour = 23
        minute = 57
        second = 00
        now = datetime.datetime(year, month, day, hour, minute, second)

        logger.warning('\nmore fancy dates')
        self.assertEqual(Crontab('59 23 31 10 *').get_next(now), datetime.datetime(year, 10, 31, 23, 59))

        second = 58
        now = datetime.datetime(year, month, day, hour, minute, second)

        logger.warning('\nfurthermore fancy dates')
        self.assertEqual(Crontab('59 23 31 10 *').get_next(now), datetime.datetime(year, 10, 31, 23, 59))

        minute = 58
        second = 0
        now = datetime.datetime(year, month, day, hour, minute, second)

        logger.warning('\nfurthermore fancy dates')
        self.assertEqual(Crontab('59 59 23 31 10 *').get_next(now), datetime.datetime(year, 10, 31, 23, 59, 59))


@unittest.skipUnless(HAS_EPHEM, 'pyephem not installed')
class TestSkytimeSolsticeGuard(unittest.TestCase):
    """Regression guard: a sun-bound trigger like 'sunset+35m', re-triggered
    day after day across the summer solstice, must not skip forward by
    several weeks instead of firing the next evening. Locks in that correct
    behaviour so a future change (e.g. the planned ephem->skyfield port)
    can't silently reintroduce the jump."""

    MAX_PLAUSIBLE_GAP = datetime.timedelta(hours=30)

    def setUp(self):
        self.shtime, self.sun = _make_sky_env()

    def test_sunset_plus_offset_advances_by_about_one_day_across_solstice(self):
        sky = Skytime('sunset+35m')
        starttime = datetime.datetime(2024, 6, 1, 12, 0, 0, tzinfo=self.shtime.tzinfo())
        end = datetime.datetime(2024, 7, 30, tzinfo=self.shtime.tzinfo())
        prev = None
        while starttime < end:
            nxt = sky.get_next(starttime)
            if prev is not None:
                gap = nxt - prev
                self.assertLessEqual(
                    gap, self.MAX_PLAUSIBLE_GAP, f'gap from {prev} to {nxt} is {gap}, expected roughly 24h'
                )
            prev = nxt
            starttime = nxt + datetime.timedelta(microseconds=1)


@unittest.skipUnless(HAS_EPHEM, 'pyephem not installed')
class TestSkytimeRepeatedHour(unittest.TestCase):
    """Sky events in the hour that repeats on 25.10.2026 (Europe/Berlin)."""

    def setUp(self):
        self.shtime, _ = _make_sky_env()

    def _utc(self, hour, minute=0):
        return datetime.datetime(2026, 10, 25, hour, minute, tzinfo=dateutil.tz.tzutc())

    def _next_moonrise(self, eventtime, starttime):
        def moonrise(doff, moff, dt):
            return eventtime if dt < eventtime else eventtime + datetime.timedelta(days=1)

        Skytime.sh.moon = type('Moon', (), {'rise': staticmethod(moonrise), 'set': staticmethod(moonrise)})()
        return Skytime('moonrise').get_next(starttime.astimezone(self.shtime.tzinfo()))

    def test_event_in_second_pass_after_start_in_first_pass(self):
        # start 02:50 CEST, event 02:10 CET
        nxt = self._next_moonrise(self._utc(1, 10), self._utc(0, 50))
        self.assertEqual(nxt.timestamp(), self._utc(1, 10).timestamp())

    def test_event_in_first_pass_is_over_in_second_pass(self):
        # start 02:10 CET, event 02:50 CEST
        nxt = self._next_moonrise(self._utc(0, 50), self._utc(1, 10))
        self.assertGreater(nxt.timestamp(), self._utc(1, 10).timestamp())


if __name__ == '__main__':
    unittest.main(verbosity=2)
