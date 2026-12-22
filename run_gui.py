# -*- coding: utf-8 -*-
"""星况巡检桌面版启动入口。"""
import sys

from starcheck.gui import main, smoke_test

if __name__ == "__main__":
    if "--smoke" in sys.argv:
        smoke_test()
    else:
        main()
