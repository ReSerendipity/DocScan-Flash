"""常驻服务端口文件：包一层 ``family_core.ports`` 的统一契约。

文件位置：``<data_dir>/.server_port``，内容为纯数字端口（可带换行）。
端口文件只作为发现线索，使用前必须探测 ``/api/health``，避免命中陈旧端口。
"""

from __future__ import annotations

from pathlib import Path

from family_core.ports import (
    clear_port_file,
    port_file_path,
    read_port_file,
    write_port_file,
)


def port_path(data_dir: Path) -> Path:
    return port_file_path(data_dir)


def write_port(port: int, data_dir: Path) -> Path:
    return write_port_file(port_path(data_dir), port)


def read_port(data_dir: Path) -> int | None:
    return read_port_file(port_path(data_dir))


def clear_port(data_dir: Path) -> None:
    clear_port_file(port_path(data_dir))
