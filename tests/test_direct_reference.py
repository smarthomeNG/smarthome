#!/usr/bin/env python3
# vim: set encoding=utf-8 tabstop=4 softtabstop=4 shiftwidth=4 expandtab
"""Tests for PEP 508 direct references (lib/direct_reference.py)."""

import json
from pathlib import Path

import pytest

from lib.direct_reference import installed_distribution, is_satisfied, parse_direct_reference, unmet_references

GIT_URL = 'git+https://github.com/Org/Repo.git'


def install_fake_distribution(site: Path, name: str, direct_url: dict | None) -> None:
    """Write the metadata pip leaves behind for an installed distribution."""
    info = site / f'{name.replace("-", "_")}-1.0.dist-info'
    info.mkdir(parents=True)
    (info / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {name}\nVersion: 1.0\n', encoding='utf-8')
    if direct_url is not None:
        (info / 'direct_url.json').write_text(json.dumps(direct_url), encoding='utf-8')


def git_origin(url: str = 'https://github.com/Org/Repo.git', revision: str | None = 'v1') -> dict:
    vcs_info = {'vcs': 'git', 'commit_id': 'abc'}
    if revision is not None:
        vcs_info['requested_revision'] = revision
    return {'url': url, 'vcs_info': vcs_info}


def test_line_keeps_the_case_of_the_url_and_its_parts():
    reference = parse_direct_reference(f'Some_Pkg[extra] @ {GIT_URL}@Main#subdirectory=Sub  # why\n')

    assert reference
    assert reference.name == 'some-pkg'
    assert reference.url == f'{GIT_URL}@Main#subdirectory=Sub'
    assert reference.requirement == f'Some_Pkg[extra] @ {GIT_URL}@Main#subdirectory=Sub'
    assert (reference.vcs, reference.ref, reference.subdirectory) == ('git', 'Main', 'Sub')
    assert reference.base_url == 'https://github.com/Org/Repo.git'


def test_marker_and_archive_url():
    reference = parse_direct_reference('pkg @ https://example.org/a.tar.gz?x=1,2 ; python_version >= "3.11"')

    assert reference
    assert reference.url == 'https://example.org/a.tar.gz?x=1,2'
    assert reference.marker == 'python_version >= "3.11"'
    assert (reference.vcs, reference.ref) == (None, None)


def test_user_in_the_url_is_no_ref():
    reference = parse_direct_reference('pkg @ git+ssh://git@github.com/org/repo')

    assert reference
    assert reference.ref is None


@pytest.mark.parametrize('line', ['pkg>=1.0', 'pkg', '# pkg @ https://x/y', 'git+https://x/y.git', ''])
def test_other_lines_are_no_direct_reference(line):
    assert parse_direct_reference(line) is None


@pytest.mark.parametrize(
    'origin, expected',
    [
        (git_origin(), True),
        (git_origin(url='https://token:secret@github.com/Org/Repo.git'), True),
        (git_origin(revision='v2'), False),
        (git_origin(revision=None), False),
        (git_origin(url='https://github.com/other/repo.git'), False),
        (None, False),
    ],
)
def test_installed_package_satisfies_only_its_own_url_and_ref(tmp_path, monkeypatch, origin, expected):
    install_fake_distribution(tmp_path, 'shng-fake-pkg', origin)
    monkeypatch.syspath_prepend(str(tmp_path))
    reference = parse_direct_reference(f'Shng.Fake_Pkg @ {GIT_URL}@v1')

    assert reference
    assert reference
    distribution = installed_distribution(reference.name)

    assert distribution
    assert distribution.version == '1.0'
    assert is_satisfied(reference, distribution.origin) is expected


def test_unmet_references_of_a_requirements_file(tmp_path, monkeypatch):
    install_fake_distribution(tmp_path, 'shng-fake-pkg', git_origin())
    monkeypatch.syspath_prepend(str(tmp_path))
    requirements = tmp_path / 'requirements.txt'
    requirements.write_text(
        f'other>=1\n'
        f'shng-fake-pkg @ {GIT_URL}@v1\n'
        f'shng-absent @ {GIT_URL}@v1\n'
        f'shng-old-python @ {GIT_URL}@v1 ; python_version < "3.0"\n',
        encoding='utf-8',
    )

    assert [reference.name for reference in unmet_references(requirements)] == ['shng-absent']
    assert unmet_references(tmp_path / 'no-such-file') == []
