# -*- coding: utf-8 -*-
"""EndNote 2025 本地文献库工具包。

设计目标：
1. 纯 Python、无第三方依赖，任何脚本都可以 import endnote 调用；
2. 读写分离：只读走 sdb.eni 的 immutable 快照（EndNote 开着也能查），
   写入走"主库 .enl + sdb.eni 双写"（不互相覆盖，避免抹掉界面改动）；
3. 写入安全：EndNote 运行中默认拒绝写入；写前备份、写后自检、失败回滚；
4. 所有 CLI 都能输出 JSON，方便之后由 DSH 插件的 Host 侧直接调用。
"""

__version__ = "2.0.0"

from . import config  # noqa: F401
