"""Test-only plugins that fail at different points while they are loaded, see tests/test_plugin_failed_load.py."""

from lib.model.smartplugin import SmartPlugin


class FailingParsePlugin(SmartPlugin):
    """Binds to all items except ``item1``, for which parse_item() fails."""

    PLUGIN_VERSION = '1.2.0'

    def __init__(self, sh, *args, **kwargs):
        super().__init__()

    def parse_item(self, item):
        if item.property.path == 'item1':
            raise KeyError('no such device')
        self.add_item(item)
        return self.update_item


class RegisteringPlugin(SmartPlugin):
    """Registers a scheduler job and binds all items in ``__init__()``."""

    PLUGIN_VERSION = '1.2.0'

    def __init__(self, sh, *args, **kwargs):
        super().__init__()
        self.scheduler_add('poll', self.poll_device, cycle=60)
        for item in sh.items.return_items():
            self.add_item(item, updating=True)
            item.add_method_trigger(self.on_change)

    def on_change(self, item, caller=None, source=None, dest=None):
        """Item trigger which is not the default ``update_item``."""


class RaisingInitPlugin(RegisteringPlugin):
    """Raises at the end of ``__init__()``."""

    def __init__(self, sh, *args, **kwargs):
        super().__init__(sh)
        raise OSError('no connection')


class IncompleteInitPlugin(RegisteringPlugin):
    """Reports a failed initialization."""

    def __init__(self, sh, *args, **kwargs):
        super().__init__(sh)
        self._init_complete = False


class InvalidVersionPlugin(RegisteringPlugin):
    """Fails in the version check, after it was made available as ``sh.<section>``."""

    PLUGIN_VERSION = 1.2  # type: ignore
