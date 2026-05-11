"""具体数据源实现集中目录。

每个子模块实现一个 ``Fetcher`` 子类。本 ``__init__.py`` 故意保持空，
以避免与 ``src.data.fetcher`` 之间形成循环 import：

- ``src.data.fetcher`` 末尾 re-export ``AKShareFetcher``，外部用法不变
- 直接进入子模块（如 ``from src.data.fetchers.tushare import TushareFetcher``）
  也可以，由各子模块自负责 import ``Fetcher`` 基类
"""
