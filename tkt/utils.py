# Copyright 2020-2026 Jim Bosch
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice,
#    this list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

from __future__ import annotations

__all__ = ("format_dict", "read_json_file", "write_json_file")

import json
import logging
import os
from typing import Any

import json5  # used to read to allow trailling commas, never to write.


def _merge(
    target: dict[str, Any], source: dict[str, Any], base_path: str | None = None, context: str | None = None
) -> None:
    """Merge ``source`` into ``target``, combining dictionaries recursively
    when the same keys are present.

    Modifies ``target`` in-place, and entries from ``source`` take precedence.
    """
    for k, v in source.items():
        d = target.setdefault(k, v)
        path = f"{base_path}.{k}" if base_path is not None else k
        if d is not v:
            if isinstance(d, dict) and isinstance(v, dict):
                _merge(d, v, base_path=path)
            elif v != d:
                target[k] = v
                if context is not None:
                    logging.warning(f"{context} {path}={d!r} differs from tkt default of {v!r}.")
        elif context is not None:
            logging.warning(f"{context} {path}={d!r} is not set in tkt defaults.")


def format_dict[T: Any](value: T, **kwargs: Any) -> T:
    """Apply `str.format` formatting to all string vlaues in a dictionary,
    recursively.
    """
    match value:
        case str():
            return value.format(**kwargs)  # type: ignore
        case list():
            return [format_dict(item, **kwargs) for item in value]  # type: ignore
        case dict():
            return {k: format_dict(v, **kwargs) for k, v in value.items()}  # type: ignore
        case _:
            return value


def read_json_file(
    filename: str,
    *,
    target: dict[str, Any] | None = None,
    warn_on_conflict: bool = True,
    allow_empty: bool = False,
) -> dict[str, Any]:
    """Read JSON data from the file with the given name.

    Parameters
    ----------
    filename
        Name of the file to read.
    target
        If provided, merge the loaded data into this dictionary, given
        precedence to the loaded data and warning about differences.
    warn_on_conflict
        Whether to warn if a conflict is seen.
    allow_empty
        Treat a file with nothing but whitespace in it as having no data,
        for files whose contents tkt can regenerate from its own defaults.
    """
    with open(filename) as stream:
        text = stream.read()
    if not text.strip():
        if not allow_empty:
            raise ValueError(f"{filename} is empty, which is not valid JSON.")
        logging.warning(f"{filename} is empty; using tkt's defaults instead.")
        data: dict[str, Any] = {}
    else:
        data = json5.loads(text)
    if target is not None:
        _merge(target, data, context=filename if warn_on_conflict else None)
        return target
    else:
        return data


def write_json_file(data: dict[str, Any], filename: str) -> None:
    """Write JSON data to the file with the given name.

    The destination is replaced atomically, so a writer that fails or is
    killed partway through cannot leave a truncated config behind.
    """
    text = json.dumps(data, indent=2)
    tmp_filename = f"{filename}.tmp"
    with open(tmp_filename, "w") as stream:
        stream.write(text)
    os.replace(tmp_filename, filename)
