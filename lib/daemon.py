#!/usr/bin/env python3
#########################################################################
# Copyright 2016-     Christian Strassburg            c.strassburg@gmx.de
#########################################################################
#  This file is part of SmartHomeNG.
#  https://github.com/smarthomeNG/smarthome
#
#  SmartHomeNG.py is free software: you can redistribute it and/or modify
#  it under the terms of the GNU General Public License as published by
#  the Free Software Foundation, either version 3 of the License, or
#  (at your option) any later version.
#
#  SmartHomeNG.py is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#  GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License
#  along with SmartHomeNG.py. If not, see <http://www.gnu.org/licenses/>.
#########################################################################

"""
This file contains the functions needed to run SmartHomeNG as a daemon
"""

import logging
import os
import sys
import psutil
import errno
import portalocker

logger = logging.getLogger(__name__)

DAEMON_UMASK = 0o002  # files of the daemon are writable for owner and group, not for others

_restart_options: list[str] = []


def set_restart_options(options):
    """
    Set the command line options a restarted SmartHomeNG gets.

    :param options: options and their values, one list element each
    :type options: list[str]
    """
    global _restart_options
    _restart_options = list(options)


def restart_command(base_dir, action='-r'):
    """
    Return the command that restarts SmartHomeNG, to be run without a shell.

    :param base_dir: base directory of the installation
    :param action: command line option telling the new process to replace the running one
    :type base_dir: str
    :type action: str

    :return: interpreter, script and options
    :rtype: list[str]
    """
    return [sys.executable, os.path.join(base_dir, 'bin', 'smarthome.py'), *_restart_options, action]


def daemonize(pidfile, stdin='/dev/null', stdout='/dev/null', stderr=None):
    """
    This method daemonizes the sh.py process and redirects standard file descriptors.
    Files created by the daemon are not writable for other users (see DAEMON_UMASK).

    :param pidfile: Path to pidfile
    :param stdin: Path to new stdin, default value is "/dev/null"
    :param stdout: Path to new stdout, default value is "/dev/null"
    :param stderr: Path to new stderr, default value is None, but if stderr is None it is mapped to stdout
    :type pidfile: string
    :type stdin: string
    :type stdout: string
    :type stderr: string
    """
    if os.name == 'nt':
        return

    # use stdout file if stderr is none
    if not stderr:
        stderr = stdout

    # do the UNIX double-fork magic, see Stevens' "Advanced
    # Programming in the UNIX Environment" for details (ISBN 0201563177)
    try:
        pid = os.fork()
        if pid > 0:
            # exit first parent
            sys.exit(0)
    except OSError as e:
        print('fork #1 failed: %d (%s)' % (e.errno, e.strerror), file=sys.stderr)
        sys.exit(1)

    # decouple from parent environment
    os.setsid()
    os.umask(DAEMON_UMASK)

    # do second fork
    try:
        pid = os.fork()
        if pid > 0:
            # exit from second parent, print eventual PID before
            print('Daemon PID %d' % pid)
            sys.exit(0)
        else:
            write_pidfile(os.getpid(), pidfile)

    except OSError as e:
        print('fork #2 failed: %d (%s)' % (e.errno, e.strerror), file=sys.stderr)
        sys.exit(1)

    # Redirect standard file descriptors.
    si = open(stdin, 'r')
    so = open(stdout, 'a+')
    se = open(stderr, 'a+')
    os.close(sys.stdin.fileno())
    os.close(sys.stdout.fileno())
    os.close(sys.stderr.fileno())
    os.dup2(si.fileno(), sys.stdin.fileno())
    os.dup2(so.fileno(), sys.stdout.fileno())
    os.dup2(se.fileno(), sys.stderr.fileno())


def remove_pidfile(pidfile):
    """
    This method removes the pidfile.

    :param pidfile: Name of the pidfile to write to
    :type pidfile: str
    """

    if os.path.exists(pidfile):
        os.remove(pidfile)


def write_pidfile(pid, pidfile):
    """
    This method writes the PID to the pidfile and locks it while the process is running.

    :param pid: PID of SmartHomeNG
    :param pidfile: Name of the pidfile to write to
    :type pid: int
    :type pidfile: str
    """
    if os.name == 'nt':
        return

    # make dirs if not already present, e.g. in smarthome -d
    if not os.path.isdir(os.path.dirname(pidfile)):
        os.makedirs(os.path.dirname(pidfile))

    # 'a+', not 'w+' - the previous code truncated and overwrote the file with
    # *this* process's own PID before even attempting the lock, so a failed lock
    # attempt (another instance genuinely running) still left the file on disk
    # holding this (by-then-exited) process's PID instead of the real running
    # instance's - corrupting the very record check_sh_is_running() relies on for
    # its own next check. Locking first and writing only on success means a failed
    # attempt leaves the file exactly as it was.
    global _pidfile_handle
    _pidfile_handle = open(pidfile, 'a+')
    try:
        # LOCK_EX - acquire an exclusive lock
        # LOCK_NB - non blocking
        portalocker.lock(_pidfile_handle, portalocker.LOCK_EX | portalocker.LOCK_NB)
    # don't close _pidfile_handle or lock is gone!!!
    except portalocker.LockException:
        # LockException (AlreadyLocked's own base, see check_sh_is_running() below
        # for the same catch), not OSError - it carries no .errno/.strerror of its
        # own, unlike the OSError it wraps as __cause__; accessing those (the
        # previous code) raised an unrelated AttributeError instead of reporting the
        # actual, entirely expected "another instance is already running" condition.
        _pidfile_handle.seek(0)
        previous_pid = _pidfile_handle.read().strip() or '?'
        print(
            f'Could not lock pid file {pidfile} - SmartHomeNG is already running (pid {previous_pid}). Exiting.',
            file=sys.stderr,
        )
        sys.exit(1)

    _pidfile_handle.seek(0)
    _pidfile_handle.truncate()
    _pidfile_handle.write('%s' % pid)
    _pidfile_handle.flush()


def read_pidfile(pidfile):
    """
    This method reads the pidfile and returns the PID.

    :param pidfile: Name of the pidfile to check
    :type pidfile: str

    :return: PID of SmartHomeNG or 0 if it is not running
    :rtype: int
    """

    try:
        if os.path.isfile(pidfile):
            with open(pidfile, 'r') as fd:
                line = fd.readline()
            pid = int(line)
            return pid
    except ValueError:
        logger.warning(
            'PID could not be read, maybe a false write or a corrupt filesystem? Please check the file system ASAP!'
        )
    return 0


def check_sh_is_running(pidfile):
    """
    This method checks whether another smarthome process process is already running.

    :param pidfile: Name of the pidfile to check
    :type pidfile: str

    :return: True: if SmartHomeNG is running, False: if SmartHome is not running
    :rtype: bool
    """

    if not os.path.isfile(pidfile):
        return False

    # The lock is the authoritative check, not the pid recorded in the file's text
    # content - gating this on psutil.pid_exists(read_pidfile(pidfile)) (the
    # previous code) meant a stale/incorrect recorded pid (e.g. left behind by a
    # process that itself failed to acquire the lock and exited) short-circuited
    # straight to "not running" without ever attempting the real lock check, even
    # while a different, genuinely running instance still held it.
    fh = open(pidfile, 'r')
    try:
        # LOCK_EX - acquire an exclusive lock
        # LOCK_NB - non blocking
        portalocker.lock(fh, portalocker.LOCK_EX | portalocker.LOCK_NB)
        return False
    except portalocker.LockException:
        return True
    finally:
        fh.close()


def running_pid(pidfile):
    """
    Return the PID of the SmartHomeNG instance that holds the lock on the pidfile.

    The number in a pidfile that no process holds locked may belong to any other process, so it must not
    be signalled; such a stale file is reported.

    :param pidfile: Name of the pidfile to check
    :type pidfile: str

    :return: PID of the running SmartHomeNG, 0 if none is running or the PID cannot be read
    :rtype: int
    """
    pid = read_pidfile(pidfile)
    if check_sh_is_running(pidfile):
        return pid
    if pid:
        logger.warning(f'Stale pidfile {pidfile}: no running SmartHomeNG holds it, process {pid} is left alone')
    return 0


def kill(pidfile, waittime=15, pid0_warning=True):
    """
    Stop the SmartHomeNG instance that holds the lock on the pidfile.

    :param pidfile: Name of the pidfile identifying the process to kill
    :param waittime: Number of seconds to wait before killing the process
    :param pid0_warning: log an error if the pidfile holds no PID
    :type pidfile: str
    :type waittime: int
    :type pid0_warning: bool
    """

    if read_pidfile(pidfile) == 0 and pid0_warning:
        logger.error(
            'SmartHomeNG cannot run with a process ID of 0, probably no instance of SmartHomeNG running otherwise kill SmartHomeNG manually'
        )
        return
    pid = running_pid(pidfile)
    if pid == 0:
        return
    logger.warning('Stopping SmartHomeNG, please wait...')
    try:
        p = psutil.Process(pid)
        p.terminate()
        try:
            p.wait(timeout=waittime)
        except psutil.TimeoutExpired:
            pass
        if p.is_running():
            logger.warning('Trying to terminate SmartHomeNG timed out, killing process')
            p.kill()
            try:
                p.wait(timeout=5)
            except psutil.TimeoutExpired:
                pass
    except psutil.NoSuchProcess:
        pass
