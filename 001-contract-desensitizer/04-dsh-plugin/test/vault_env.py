# -*- coding: utf-8 -*-
"""测试专用：把保险库密钥钉在临时目录，别写进真实用户目录。

所有会产出 mapping 的测试先 import 本模块（导入即在进程内设好环境变量），
再 import 引擎。
"""
import os
import tempfile

if not os.environ.get('DOCUMENT_REDACTOR_DATA_ROOT'):
    os.environ['DOCUMENT_REDACTOR_DATA_ROOT'] = tempfile.mkdtemp(prefix='vault-test-')
