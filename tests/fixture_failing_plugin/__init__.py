"""Test-only plugin that fails where its class attribute ``fail_in`` says."""

from lib.model.smartplugin import SmartPlugin


class FailingPlugin(SmartPlugin):
    """Fails in ``__init__()`` (giving up by itself or raising) or in ``run()``"""

    PLUGIN_VERSION = (
        '1.2.0'  # matches plugins/wol/plugin.yaml's declared version, avoids an unrelated version-mismatch check
    )
    fail_in = ''

    def __init__(self, sh, *args, **kwargs):
        super().__init__()
        if self.fail_in == 'init':
            self.logger.error('no host configured')
            self.logger.error('giving up')
            self._init_complete = False
        elif self.fail_in == 'init_raises':
            raise ValueError('bad port')

    def run(self):
        self.alive = True
        if self.fail_in == 'run':
            raise ConnectionError('connection refused')

    def stop(self):
        self.alive = False
