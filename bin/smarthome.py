#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
# Copyright 2011-2014 Marcus Popp                          marcus@popp.mx
# Copyright 2016      Christian Strassburg            c.strassburg@gmx.de
# Copyright 2016-     Martin Sinn                           m.sinn@gmx.de
# Copyright 2020-     Bernd Meiners                 bernd.meiners@mail.de
#########################################################################
#  This file is part of SmartHomeNG.
#  https://github.com/smarthomeNG/smarthome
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
#  along with SmartHomeNG. If not, see <http://www.gnu.org/licenses/>.
#########################################################################


#####################################################################
# Check mimimum Python Version
#####################################################################
import sys

if sys.hexversion < 0x030B0000:
    print()
    print(
        f'Sorry your python interpreter ({sys.version_info[0]}.{sys.version_info[1]}) is too old. Please update to 3.11 or newer.'
    )
    print()
    exit(1)


#####################################################################
# prevent user root
#####################################################################
import os

if not os.name == 'nt':
    # Check only, if not running under Windows
    if os.geteuid() == 0:
        print('SmartHomeNG should not run as root')
        # exit()
    elif os.getegid() == 0:
        print('SmartHomeNG should not run as user with membership of root group')
        # exit()

#####################################################################
# Import minimum set of Python Core Modules
#####################################################################
import argparse
import locale
# locale.getpreferredencoding() gives back platforms default file encoding
# this should be UTF-8 for linux and
# for windows mostly cp1252 (which is bad for SHNG's UTF-8 files)
# https://stackoverflow.com/questions/31469707/changing-the-locale-preferred-encoding-in-python-3-in-windows


#####################################################################
# Read command line arguments
#####################################################################
# argument handling here, because pip3_command is needed before all imports are done
argparser = argparse.ArgumentParser()
arggroup = argparser.add_mutually_exclusive_group()
argparser.add_argument('-p', '--pip3_command', help='set path of pip3 command, if it is not automatically found')
arggroup.add_argument(
    '-i',
    '--interactive',
    help='open an interactive shell with tab completion, logging as configured in logging.yaml',
    action='store_true',
)
arggroup.add_argument('-l', '--logics', help='reload all logics', action='store_true')
arggroup.add_argument('-r', '--restart', help='restart SmartHomeNG', action='store_true')
arggroup.add_argument('-R', '--restart_pid0', help='restart SmartHomeNG w/o PID 0 warning', action='store_true')
arggroup.add_argument('-s', '--stop', help='stop SmartHomeNG', action='store_true')
arggroup.add_argument('-V', '--version', help='show SmartHomeNG version', action='store_true')
arggroup.add_argument(
    '--start', help='start SmartHomeNG and detach from console (default)', default=True, action='store_true'
)
arggroup.add_argument(
    '-cb',
    '--create_backup',
    help='create backup of SmartHomeNG configuration (yaml configuration only)',
    action='store_true',
)
arggroup.add_argument(
    '-cbt',
    '--create_backup_t',
    help='create backup of SmartHomeNG configuration with a timestamp in the filename',
    action='store_true',
)
arggroup.add_argument(
    '-rb',
    '--restore_backup',
    help='restore backup of configuration to SmartHomeNG installation (yaml configuration only). CAUTION: Existing configuration is overwritten!',
    action='store_true',
)
argparser.add_argument(
    '-c', '--config_dir', help='use external config dir (should contain "etc", "logics" and "items" subdirectories)'
)
argparser.add_argument(
    '-u',
    '--var_dir',
    help='use external var dir for cache, logs, pidfile, databases and other runtime data (default: <base>/var)',
)
argparser.add_argument(
    '-e',
    '--config_etc',
    help='look for all user-defined config (e.g. "items", "logics", "structs"...) below ./etc directory (default; overrides config_etc: false in smarthome.yaml). If config directories exist at SmartHomeNG base dir, they are migrated to etc/<dir>.',
    default=False,
    action='store_true',
)

arggroup.add_argument(
    '-d',
    '--debug',
    help='stay in the foreground and log at debug level to the console and var/log/smarthome-debug.log, ignoring logging.yaml completely',
    action='store_true',
)
arggroup.add_argument('-f', '--foreground', help='stay in the foreground', action='store_true')
# When running under pytest, sys.argv contains pytest's own arguments, which
# argparse would reject with sys.exit(2). Parse an empty arg list in that case
# so import-time parsing (needed to bootstrap core requirements below) stays safe.
if 'pytest' in sys.modules:
    args = argparser.parse_args([])
else:
    args = argparser.parse_args()

#####################################################################
# Import Python Core Modules
#####################################################################

import signal
import subprocess
import threading
import time
from pathlib import Path

try:
    import psutil
except ImportError:
    pass


#####################################################################
# Base
#####################################################################
BASE = os.path.sep.join(os.path.realpath(__file__).split(os.path.sep)[:-2])
sys.path.insert(0, BASE)

import lib.vardir

lib.vardir.set_var_dir(args.var_dir)
PIDFILE = lib.vardir.get_pidfile()


def persistent_options(args):
    """
    Return the command line options a restarted SmartHomeNG needs, with absolute directories.

    :param args: parsed command line arguments
    :type args: argparse.Namespace

    :return: options and their values, one list element each
    :rtype: list[str]
    """
    options = []
    if args.pip3_command:
        options += ['-p', args.pip3_command]
    if args.config_dir is not None:
        options += ['-c', os.path.abspath(args.config_dir)]
    if args.var_dir:
        options += ['-u', os.path.abspath(os.path.expanduser(args.var_dir))]
    if args.config_etc:
        options.append('-e')
    return options


# Only used for Version Check in Plugins to decide if a logger must be explicitly declared
import bin.shngversion

VERSION = bin.shngversion.get_shng_version()


#############################################################
# test if needed Python packages are installed
# - core requirements = libs
from lib.shpypi import Shpypi

shpypi = Shpypi.get_instance()
if shpypi is None:
    shpypi = Shpypi(base=BASE, version=VERSION)

core_reqs = 1  # an import neither installs packages nor restarts SmartHomeNG
if __name__ == '__main__':
    core_reqs = shpypi.test_core_requirements(logging=False, pip3_command=args.pip3_command)
if core_reqs == 0:
    print('Starting SmartHomeNG again...')
    # if started with parameter to stay in foreground, don't fork
    if args.foreground or args.interactive or args.debug:
        try:
            print('os.execv: python_bin={}, sys.argv={}'.format(sys.executable, sys.argv))
            # function call doesn't return; this process is replaced by the new one
            os.execv(sys.executable, [sys.executable] + sys.argv)
        except OSError as e:
            print('Restart command {} failed with error {}'.format(sys.executable, e))
            exit(0)

    # without lib.daemon: the packages it imports may only just have been installed
    command = [sys.executable, os.path.join(BASE, 'bin', 'smarthome.py'), *persistent_options(args), '-R']
    try:
        p = subprocess.Popen(command)
        print('Waiting for restart...')
    except (OSError, subprocess.SubprocessError) as e:
        print('Restart command {} failed with error {}'.format(command, e))
    time.sleep(15)
    exit(0)
elif core_reqs == -1:
    print('ERROR: Unable to install core requirements')
    print('Use the commandline option --pip3_command to specify the path to the command')
    print()
    exit(1)

#####################################################################
# Import SmartHomeNG Modules
#####################################################################
import lib.daemon
import lib.backup

from lib.smarthome import SmartHome

lib.daemon.set_restart_options(persistent_options(args))

#####################################################################
# Globals
#####################################################################
MODE = 'default'

#####################################################################
# Private Methods
#####################################################################


def _reload_logics():
    """
    Reload logics through the commandline with option -l
    """
    pid = lib.daemon.running_pid(PIDFILE)
    if pid:
        os.kill(pid, signal.SIGHUP)


#####################################################################
# Main
#####################################################################

if __name__ == '__main__':
    try:
        if locale.getlocale() == (None, None):
            locale.setlocale(locale.LC_ALL, 'C')
        else:
            locale.setlocale(locale.LC_ALL, '')
    except locale.Error:
        locale.setlocale(locale.LC_ALL, 'en_US.UTF-8')

    extern_conf_dir = BASE
    if args.config_dir is not None:
        extern_conf_dir = os.path.abspath(args.config_dir)

    lib.backup.make_backup_directories(BASE)

    if args.restart:
        time.sleep(5)
        lib.daemon.kill(PIDFILE, 30)
    elif args.restart_pid0:
        time.sleep(5)
        lib.daemon.kill(PIDFILE, 30, pid0_warning=False)
    elif args.interactive:
        # Unlike every other mode here, this branch constructs SmartHome() (hence
        # write_pidfile()) itself, inline, rather than falling through to the
        # shared check below - so it needs its own copy of that same check, or it
        # never gets the friendly early message at all, only write_pidfile()'s own
        # (correct, but less helpful) error once construction is already underway.
        if lib.daemon.check_sh_is_running(PIDFILE):
            print('SmartHomeNG already running with pid {}'.format(lib.daemon.read_pidfile(PIDFILE)))
            print("Run 'smarthome.py -s' to stop it or 'smarthome.py -r' to restart it.")
            exit(1)
        MODE = 'interactive'
        import code
        import rlcompleter  # noqa

        try:
            import readline
        except ImportError:
            print("ERROR: module 'readline' is not installed. Without this module the interactive mode can't be used")
            exit(1)
        import atexit

        # history file
        histfile = os.path.join(os.environ['HOME'], '.history.python')
        try:
            readline.read_history_file(histfile)
        except IOError:
            pass
        atexit.register(readline.write_history_file, histfile)
        readline.parse_and_bind('tab: complete')
        sh = SmartHome(MODE=MODE, extern_conf_dir=extern_conf_dir, config_etc=args.config_etc)
        _sh_thread = threading.Thread(target=sh.start)
        _sh_thread.start()

        class _ConsoleNoExit:
            """
            Shadows the console's builtin exit/quit: typing exit()/quit() is
            the natural first thing to try in any Python REPL, but this
            console doesn't own SmartHomeNG's lifecycle - the SmartHome
            instance keeps running in its own (non-daemon) thread regardless.
            Print a hint instead of letting exit()/quit() raise SystemExit.
            """

            _msg = 'This console does not stop SmartHomeNG. Use sh.stop() or press Ctrl-C to actually stop it.'

            def __call__(self, *args, **kwargs):
                print(self._msg)

            def __repr__(self):
                return self._msg

        _console_exit_shadow = {'exit': _ConsoleNoExit(), 'quit': _ConsoleNoExit()}

        shell = code.InteractiveConsole({**locals(), **_console_exit_shadow})
        console_active = True
        while sh.alive:
            if console_active:
                try:
                    shell.interact()
                except (EOFError, ValueError):
                    try:
                        sys.stdin = open('/dev/tty', 'r')
                        sys.stdout = open('/dev/tty', 'w')
                        shell = code.InteractiveConsole({**locals(), **_console_exit_shadow})
                    except OSError:
                        print(
                            'ERROR: Interactive console lost its controlling terminal; SmartHomeNG keeps running without it, press Ctrl-C to stop.'
                        )
                        console_active = False
            else:
                time.sleep(1)
        exit(0)
    elif args.logics:
        _reload_logics()
        exit(0)
    elif args.version:
        import bin.shngversion

        VERSION = bin.shngversion.get_shng_version()
        print('{}'.format(VERSION))
        exit(0)
    elif args.stop:
        lib.daemon.kill(PIDFILE, 30)
        exit(0)
    elif args.debug:
        MODE = 'debug'
    elif args.foreground:
        MODE = 'foreground'
        pass
    elif args.create_backup:
        fn = lib.backup.create_backup(extern_conf_dir, BASE, config_etc=args.config_etc)
        if fn:
            print('Backup of configuration created at: \n{}'.format(fn))
        exit(0)
    elif args.create_backup_t:
        fn = lib.backup.create_backup(extern_conf_dir, BASE, filename_with_timestamp=True, config_etc=args.config_etc)
        if fn:
            print('Backup of configuration created at: \n{}'.format(fn))
        exit(0)
    elif args.restore_backup:
        fn = lib.backup.restore_backup(extern_conf_dir, BASE, config_etc=args.config_etc)
        if fn is not None:
            print('Configuration has been restored from: \n{}'.format(fn))
            print('Restart SmartHomeNG to use the restored configuration')
        exit(0)
    # check for pid file
    if lib.daemon.check_sh_is_running(PIDFILE):
        print('SmartHomeNG already running with pid {}'.format(lib.daemon.read_pidfile(PIDFILE)))
        print("Run 'smarthome.py -s' to stop it or 'smarthome.py -r' to restart it.")
        exit(1)
    if MODE == 'debug':
        lib.daemon.write_pidfile(psutil.Process().pid, PIDFILE)
    # Starting SmartHomeNG
    sh = SmartHome(MODE=MODE, extern_conf_dir=extern_conf_dir, config_etc=args.config_etc)
    sh.start()
