#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
#########################################################################
#  Copyright 2019-     Martin Sinn                          m.sinn@gmx.de
#########################################################################
#  This file is part of SmartHomeNG.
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

"""
This library creates a zip file with the configuration of SmartHomeNG.
"""

import glob
import logging
import zipfile
import time
import os
from datetime import datetime
from lib.shtime import Shtime
from lib.shpypi import Shpypi
from lib.constants import (
    BASE_LOG,
    BASE_LOGIC,
    BASE_LOGIC_GROUPS,
    BASE_MODULE,
    BASE_PLUGIN,
    BASE_SH,
    BASE_STRUCT,
    BASE_HOLIDAY,
    DIR_ETC,
    DIR_ITEMS,
    DIR_LOGICS,
    DIR_SCENES,
    DIR_STRUCTS,
    DIR_UF,
    DIR_PRIV_TOOLS,
    YAML_FILE,
)
from lib.configdirs import read_config_etc, user_conf_dir
from lib.vardir import get_var_dir

logger = logging.getLogger(__name__)

BACKUP_FILE_MODE = 0o640


def get_backupdate():
    year = str(datetime.today().year)
    month = str(datetime.today().month).zfill(2)
    day = str(datetime.today().day).zfill(2)
    return year + '-' + month + '-' + day


def get_backuptime():
    hour = str(datetime.now().hour).zfill(2)
    minute = str(datetime.now().minute).zfill(2)
    second = str(datetime.now().second).zfill(2)
    return hour + '-' + minute + '-' + second


def make_backup_directories(base_dir):
    """
    Create the backup-dirctory and the restore-directory, if the do not already exist

    :param base_dir:
    :return:
    """
    global backup_dir
    backup_dir = os.path.join(get_var_dir(), 'backup')
    restore_dir = os.path.join(get_var_dir(), 'restore')

    if not os.path.isdir(backup_dir):
        try:
            os.makedirs(backup_dir)
        except OSError as e:
            logger.error('Cannot create directory - No backup was created - Error {}'.format(e))
            return False

    if not os.path.isdir(restore_dir):
        try:
            os.makedirs(restore_dir)
        except OSError as e:
            logger.error('Cannot create directory - No restore was created - Error {}'.format(e))
            return False

    return True


def create_backup(conf_base_dir, base_dir, filename_with_timestamp=False, before_restore=False, config_etc=False):
    """
    Create a zip file containing the configuration of SmartHomeNG. The zip file is stored in var/backup,
    readable for the owner's group and not accessible for other users (it contains keys and password hashes)

    This function can be called without an existing sh object (backup via commandline option), so it may nor
    use any references via 'sh.'

    :param conf_base_dir: basedir for configuration
                          (should be 'extern_conf_dir' to reflect --config_dir option)
    :param base_dir:      var-directory. If empty or ommited, conf_base_dir/var is used.
    :param config_etc:    True if --config_etc was given on the command line; otherwise the
                          config_etc setting of etc/smarthome.yaml decides where the user config lives

    :return:
    """

    make_backup_directories(base_dir)
    backup_dir = os.path.join(get_var_dir(), 'backup')

    backup_filename = 'shng_config_backup'
    if before_restore:
        backup_filename += '_before_restore'
    if filename_with_timestamp:
        backup_filename += '_' + get_backupdate() + '_' + get_backuptime()
    backup_filename += '.zip'

    etc_dir = os.path.join(conf_base_dir, DIR_ETC)
    conf_dir = user_conf_dir(conf_base_dir, read_config_etc(conf_base_dir, config_etc))

    items_dir = os.path.join(conf_dir, DIR_ITEMS)
    logic_dir = os.path.join(conf_dir, DIR_LOGICS)
    scenes_dir = os.path.join(conf_dir, DIR_SCENES)
    structs_dir = os.path.join(conf_dir, DIR_STRUCTS)
    uf_dir = os.path.join(conf_dir, DIR_UF)
    var_dir = get_var_dir()
    priv_tools_dir = os.path.join(conf_dir, DIR_PRIV_TOOLS)
    plugins_dir = os.path.join(base_dir, 'plugins')
    esphome_conf_dir = os.path.join(get_var_dir(), 'esphome', 'config')

    # create new zip file
    backupzip = zipfile.ZipFile(backup_dir + os.path.sep + backup_filename, mode='w', compression=zipfile.ZIP_DEFLATED)
    try:
        os.chmod(os.path.join(backup_dir, backup_filename), BACKUP_FILE_MODE)
    except OSError as e:
        logger.warning(f'Cannot restrict access to backup file {backup_filename}: {e}')

    # backup files from /etc
    backup_etc_directory(etc_dir, backupzip)

    # backup files from /items
    backup_directory(backupzip, items_dir)

    # backup files from /logic
    backup_directory(backupzip, logic_dir, '.py')
    backup_directory(backupzip, logic_dir, '.txt')

    # backup files from /scenes
    backup_directory(backupzip, scenes_dir, YAML_FILE)

    # backup files from /structs
    backup_directory(backupzip, structs_dir, YAML_FILE)

    # backup files from /functions
    backup_directory(backupzip, uf_dir, '.*')

    # backup private tools from /priv_tools
    backup_directory(backupzip, priv_tools_dir, '.*')

    # backup private plugins
    source_dir = plugins_dir
    dest_dir = 'plugins'
    for filename in sorted(os.listdir(source_dir)):
        if filename.startswith('priv_'):
            logger.debug(f'Backup private plugin: {filename}')
            backup_directory2(
                backupzip, os.path.join(source_dir, filename), '.*', dest_dir=os.path.join(dest_dir, filename)
            )

    # backup files from /var/esphome/config
    backup_directory(backupzip, esphome_conf_dir, '.yaml', 'esphome_config')
    esphome_common_dir = os.path.join(esphome_conf_dir, 'common')
    backup_directory(backupzip, esphome_common_dir, '.yaml', 'esphome_config/common')

    # backup files for infos-directory
    source_dir = var_dir
    arc_dir = 'infos'
    backup_file(backupzip, source_dir, arc_dir, 'systeminfo' + YAML_FILE)

    # create and backup list of installed pip packages to info-directory
    shpypi = Shpypi.get_instance()
    if shpypi is None:
        shpypi = Shpypi()
    dest_file = os.path.join(source_dir, 'pip_list.txt')
    shpypi.create_pip_list(dest_file)
    backup_file(backupzip, source_dir, arc_dir, 'pip_list.txt')

    zipped_files = backupzip.namelist()
    logger.info('Zipped files: {}'.format(zipped_files))
    backupzip.close()

    # Test code: List directory names of private plugins
    # z = zipfile.ZipFile(backup_dir + os.path.sep + backup_filename, 'r')
    #
    # nl = z.namelist()
    # pl = sorted(list(set( [token.split('/')[0] + '/' + token.split('/')[1] for token in nl if
    #       token.startswith('plugins/') and len(token.split('/')) == 3] )))
    # logger.notice(f"Restoring private plugins from zip-file: {pl}")
    # fl = [token for token in nl if token.startswith('plugins/')]
    # logger.notice(f"restoring files: {fl}")
    # z.extractall(path=priv_tools_dir, members=fl)
    #
    # z.close()
    # End test code

    # logger.warning("- backup_dir = {}".format(backup_dir))

    shtime = Shtime.get_instance()
    if shtime is None:
        shtime = Shtime(None)

    now = shtime.now()
    logger.info("get_backup_timestamp: now = '{}'".format(now))

    fd = open(os.path.join(backup_dir, 'last_backup'), 'w+', encoding='UTF-8')
    fd.write('%s' % now)
    fd.close()

    return os.path.join(backup_dir, backup_filename)


def backup_etc_directory(etc_dir, backupzip):
    """
    Backup selective files from ../etc directory to zip file

    A list of yaml files and certificate files are backed up

    :param etc_dir:       path to source directory: ../etc directory
    :param backupzip:     ZIP file to back up to
    """
    source_dir = etc_dir
    arc_dir = 'etc'
    backup_file(backupzip, source_dir, arc_dir, BASE_HOLIDAY + YAML_FILE)
    backup_file(backupzip, source_dir, arc_dir, BASE_LOG + YAML_FILE)
    backup_file(backupzip, source_dir, arc_dir, BASE_LOGIC + YAML_FILE)
    backup_file(backupzip, source_dir, arc_dir, BASE_MODULE + YAML_FILE)
    backup_file(backupzip, source_dir, arc_dir, BASE_PLUGIN + YAML_FILE)
    backup_file(backupzip, source_dir, arc_dir, BASE_SH + YAML_FILE)
    backup_file(backupzip, source_dir, arc_dir, BASE_LOGIC_GROUPS + YAML_FILE)
    # logic groups of an installation that has not migrated them to logic_groups.yaml yet
    backup_file(backupzip, source_dir, arc_dir, 'admin' + YAML_FILE)

    backup_file(backupzip, source_dir, arc_dir, BASE_STRUCT + YAML_FILE)
    struct_files = glob.glob(os.path.join(etc_dir, BASE_STRUCT + '_*' + YAML_FILE))
    for pn in struct_files:
        fn = os.path.split(pn)[1]
        backup_file(backupzip, source_dir, arc_dir, fn)

    # backup certificate files from /etc
    backup_directory(backupzip, etc_dir, '.cer')
    backup_directory(backupzip, etc_dir, '.pem')

    backup_directory(backupzip, etc_dir, '.key')

    return


def get_lastbackuptime():
    """
    This method reads the file 'last_backup' and returns the timestamp.

    :return: last backup time
    :rtype: str
    """

    try:
        if os.path.isfile(os.path.join(backup_dir, 'last_backup')):
            fd = open(os.path.join(backup_dir, 'last_backup'), 'r', encoding='UTF-8')
            line = fd.readline()
            fd.close()
            return line
    except Exception:
        logger.warning('last_backup could not be read!')
    return ''


def backup_file(backupzip, source_dir, arc_dir, filename):
    """
    Backup one file to a zip-archive

    :param backupzip: Name of the zip-archive (full pathname)
    :param source_dir: Directory where the file to backup is located
    :param arc_dir: Name of destination directory in the zip-archive
    :param filename: Name of the file to backup
    """
    if not filename.startswith('.'):
        if os.path.isfile(os.path.join(source_dir, filename)):
            # logger.debug("Zipping file: {}".format(filename))
            backupzip.write(os.path.join(source_dir, filename), arcname=os.path.join(arc_dir, filename))
    return


def backup_directory(backupzip, source_dir, extension=YAML_FILE, dest_dir=None):
    """
    Backup all files with a certain extension from the given directory to a zip-archive

    :param backupzip: Name of the zip-archive (full pathname)
    :param source_dir: Directory where the yaml-files to backup are located
    :param extension: Extension of the files to backup (default is .yaml)
    """
    if os.path.isdir(source_dir):
        path = source_dir.split(os.path.sep)
        dir = path[len(path) - 1]
        if dest_dir is None:
            arc_dir = dir + os.path.sep
        else:
            arc_dir = dest_dir + os.path.sep
        for filename in os.listdir(source_dir):
            if filename.endswith(extension) or extension == '.*':
                backup_file(backupzip, source_dir, arc_dir, filename)


def backup_directory2(backupzip, source_dir, extension=YAML_FILE, dest_dir=None):
    """
    Backup all files with a certain extension from the given directory to a zip-archive

    :param backupzip: Name of the zip-archive (full pathname)
    :param source_dir: Directory where the yaml-files to backup are located
    :param extension: Extension of the files to backup (default is .yaml)
    """
    if os.path.isdir(source_dir):
        path = source_dir.split(os.path.sep)
        dir = path[len(path) - 1]
        if dest_dir is None:
            arc_dir = dir + os.path.sep
        else:
            arc_dir = dest_dir + os.path.sep
        for filename in os.listdir(source_dir):
            if os.path.isdir(os.path.join(source_dir, filename)) and filename != '__pycache__':
                # logger.notice(f"- directory: {source_dir}/{filename}")
                backup_directory2(
                    backupzip, os.path.join(source_dir, filename), '.*', dest_dir=os.path.join(arc_dir, filename)
                )
            elif os.path.isfile(os.path.join(source_dir, filename)) and (
                filename.endswith(extension) or extension == '.*'
            ):
                # logger.notice(f"- file: {filename}")
                backup_file(backupzip, source_dir, arc_dir, filename)
            else:
                # logger.notice(f"- ignored: {filename}")
                pass


def restore_backup(conf_base_dir, base_dir, config_etc=False):
    """
    Restore configuration from a zip-archive to the SmartHomeNG instance.

    The zip-archive is read from var/restore. It has to be the only file in that directory

    This function can be called without an existing sh object (backup via commandline option), so it may nor
    use any references via 'sh.'

    :param conf_base_dir: basedir for configuration
                          (should be 'extern_conf_dir' to reflect --config_dir option)
    :param base_dir:       var-directory. If empty or ommited, conf_base_dir/var is used.
    :param config_etc:     True if --config_etc was given on the command line; otherwise the
                           config_etc setting of etc/smarthome.yaml decides where the user config lives

    :return:
    """
    logger.info('Beginning restore of configuration')

    make_backup_directories(base_dir)
    restore_dir = os.path.join(get_var_dir(), 'restore')

    archive_file = ''
    for filename in os.listdir(restore_dir):
        if filename.endswith('.zip'):
            if not filename.startswith('.'):
                if archive_file == '':
                    archive_file = filename
                else:
                    archive_file = 'MULTIPLE'
                    break

    if archive_file == '':
        logger.error('No zip file found in restore directory - No configuration data was restored')
        return
    elif archive_file == 'MULTIPLE':
        logger.error('Multiple zip files found - No configuration data was restored')
        return
    restorezip_filename = os.path.join(restore_dir, archive_file)

    # TODO: as logger has no "notice" method, for the time being log as "info""
    logger.info(f'Restoring configuration from file {restorezip_filename}')

    try:
        logger.info('Creating a backup of the current configuration before restoring configuration from zip-file')
        create_backup(conf_base_dir, base_dir, True, True, config_etc=config_etc)
        with zipfile.ZipFile(restorezip_filename, mode='r') as restorezip:
            _restore_archive(restorezip, conf_base_dir, base_dir, config_etc)
    except Exception:
        logger.exception(f'Restore from {restorezip_filename} failed')
        _set_aside(restorezip_filename, '.failed')
        return None

    logger.info('- marking zip-file as restored')
    _set_aside(restorezip_filename, '.done')

    # delete last backup timestamp
    filename = os.path.join(backup_dir, 'last_backup')
    try:
        os.remove(filename)
    except OSError:
        pass

    logger.info('Finished restore of configuration')
    return restorezip_filename


def _set_aside(filename, suffix):
    """
    Rename a zip file of the restore directory, so that the next restore does not find it.

    :param filename: full pathname of the zip file
    :param suffix: suffix telling why the file was set aside
    """
    try:
        os.replace(filename, filename + suffix)
    except OSError as e:
        logger.error(f'Cannot rename {filename}, remove it before the next restore: {e}')


def _restore_archive(restorezip, conf_base_dir, base_dir, config_etc):
    """
    Write the files of an open configuration backup to the installation.

    :param restorezip: open zip file
    :param conf_base_dir: basedir for configuration
    :param base_dir: base directory, private plugins are restored below it
    :param config_etc: True if --config_etc was given on the command line
    """
    etc_dir = os.path.join(conf_base_dir, DIR_ETC)
    conf_dir = user_conf_dir(conf_base_dir, read_config_etc(conf_base_dir, config_etc))

    items_dir = os.path.join(conf_dir, DIR_ITEMS)
    logic_dir = os.path.join(conf_dir, DIR_LOGICS)
    scenes_dir = os.path.join(conf_dir, DIR_SCENES)
    structs_dir = os.path.join(conf_dir, DIR_STRUCTS)
    uf_dir = os.path.join(conf_dir, DIR_UF)
    priv_tools_dir = os.path.join(conf_dir, DIR_PRIV_TOOLS)
    esphome_conf_dir = os.path.join(get_var_dir(), 'esphome', 'config')

    overwrite = True

    # restore files to /etc
    restore_directory(restorezip, DIR_ETC, etc_dir, overwrite)

    # restore files to /items
    restore_directory(restorezip, DIR_ITEMS, items_dir, overwrite)

    # restore files to /logic
    restore_directory(restorezip, DIR_LOGICS, logic_dir, overwrite)

    # restore files to/scenes
    restore_directory(restorezip, DIR_SCENES, scenes_dir, overwrite)

    # restore files to /structs
    restore_directory(restorezip, DIR_STRUCTS, structs_dir, overwrite)

    # restore files to /functions
    restore_directory(restorezip, DIR_UF, uf_dir, overwrite)

    # restore private tools to /priv_tools
    restore_directory(restorezip, DIR_PRIV_TOOLS, priv_tools_dir, overwrite)

    # restore private plugins (complete content of archive /plugins to shng base_dir
    nl = restorezip.namelist()
    pl = sorted(
        list(
            set(
                [
                    token.split('/')[0] + '/' + token.split('/')[1]
                    for token in nl
                    if token.startswith('plugins/') and len(token.split('/')) == 3
                ]
            )
        )
    )
    logger.debug(f'Restoring private plugins from zip-file: {pl}')
    fl = [token for token in nl if token.startswith('plugins/')]
    logger.debug(f'restoring files: {fl}')
    restorezip.extractall(path=base_dir, members=fl)

    # restore files to /var/esphome/config
    restore_directory(restorezip, 'esphome_config', esphome_conf_dir, overwrite)
    esphome_common_dir = os.path.join(esphome_conf_dir, 'common')
    restore_directory(restorezip, 'esphome_config/common', esphome_common_dir, overwrite)


def restore_file(restorezip, arc_dir, filename, dest_dir, overwrite=False):
    """

    :param restorezip: Name of the zip-archive (full pathname)
    :param arc_dir: Name of source directory in the zip-archive
    :param filename: Name of the file to restore
    :param dest_dir: Destinaion directory where the file should be restored to
    :param overwrite: Overwrite file in destination, if it already exists

    :return:
    """
    dest_filename = os.path.join(dest_dir, filename)
    if os.path.isfile(dest_filename) and not overwrite:
        logger.error('File {} not restored - it already exists at destination {}'.format(filename, dest_dir))
        return False

    logger.info(f'Restoring file {filename} to {dest_dir} overwrite={overwrite} from arc_dir {arc_dir}')

    # copy file (taken from zipfile's extract)
    try:
        zip_info = restorezip.getinfo(os.path.join(arc_dir, filename))
        if not zip_info.filename[-1] == '/':
            zip_info.filename = os.path.basename(zip_info.filename)
    except Exception:
        # logger.warning(f"Cannot get info for {arc_dir} file {filename} from zip")
        # don't try to restore a file stored in a subfolder from the parent folder
        return
    try:
        restorezip.extract(zip_info, path=dest_dir, pwd=None)
        # restore original timestamp
        date_time = time.mktime(zip_info.date_time + (0, 0, -1))
        os.utime(os.path.join(dest_dir, filename), (date_time, date_time))
    except PermissionError as ex:
        logger.error(f"Cannot restore '{filename}' to '{dest_dir}': {ex} ")


def restore_directory(restorezip, arc_dir, dest_dir, overwrite=False):
    """
    Restore all files from a certain archive directory to a given destination directory

    :param restorezip: Name of the zip-archive (full pathname)
    :param arc_dir: Name of source directory in the zip-archive
    :param dest_dir: Destinaion directory where the file should be restored to
    :param overwrite: Overwrite file in destination, if it already exists
    """
    logger.info(f'- Restoring directory {dest_dir}')
    for fn in restorezip.namelist():
        if fn.startswith(arc_dir + os.path.sep):
            restore_file(restorezip, arc_dir, os.path.basename(fn), dest_dir, overwrite)


def restore_directory2(restorezip, arc_dir, dest_dir, overwrite=False):
    """
    Restore all files from a certain archive directory to a given destination directory

    :param restorezip: Name of the zip-archive (full pathname)
    :param arc_dir: Name of source directory in the zip-archive
    :param dest_dir: Destinaion directory where the file should be restored to
    :param overwrite: Overwrite file in destination, if it already exists
    """
    logger.info(f'- Restoring directory {dest_dir}')
    for fn in restorezip.namelist():
        prefix = arc_dir + os.path.sep
        if fn.startswith(prefix):
            fn2 = fn[len(prefix) :]
            logger.debug(f'{arc_dir}: {os.path.basename(fn2)} - {fn}')
            restore_file(restorezip, arc_dir, os.path.basename(fn), dest_dir, overwrite)


def write_lastbackuptime(timestamp, timefile):
    """
    This method writes the PID to the pidfile and locks it while the process is running.

    :param pid: PID of SmartHomeNG
    :param pidfile: Name of the pidfile to write to
    :type pid: int
    :type pidfile: str
    """
    pass
