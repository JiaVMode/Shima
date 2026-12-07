# 发布

模块版本写在对应目录的 `pyproject.toml` 与 `shima_api.py`，发布标签带模块前缀。
KnitPaint 当前标签为 `knitpaint-v0.3.0`。

从仓库根目录构建：

```powershell
python -m pip install build twine
python -m build knitpaint --outdir release-assets
python -m twine check release-assets/*
cd knitpaint
python build_release.py --final
```

发布资产包括 wheel、源码包、便携源码 ZIP 和 SHA-256 清单。验证摘要中的 `verified` 仅指其明确写出的范围。
包中不包含真实工程、商业样本、原软件、桌面截图或机器配置。

测试：

```powershell
cd knitpaint
python -m unittest discover -s . -p 'test_shima_*.py' -v
```

公开测试默认使用合成 DAT。可通过 `SHIMA_TEST_SAMPLE_DIR` 指定自己的压缩 DAT 目录来启用额外的真实文件往返测试；这些文件不会上传或打包。
