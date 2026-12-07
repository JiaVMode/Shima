# 运行架构

KnitPaint MCP **不依赖 Windows MCP 服务或其 Python 包**。

```text
Agent / MCP 客户端
        │ STDIO MCP
        ▼
shima_server.py
        │
        ├─ shima_files.py / shima_editing.py → DAT 文件与 PNG 预览
        └─ shima_workflows.py / shima_bridge.py → Windows 原生 API → KnitPaint
```

直接运行依赖为 MCP Python SDK 和 Pillow。Windows 原生调用通过 Python 标准库 `ctypes` 访问 `user32`、`kernel32` 等系统 API；截图使用 Pillow。MCP SDK 自身会安装其传递依赖。

文件工具不需要桌面。GUI 工具需要正常安装、可用的 KnitPaint 及同一 Windows 交互式桌面。

开发期间曾使用外部桌面工具辅助调查和验收，它们不属于本模块运行时依赖。发布的 wheel 已在全新虚拟环境中安装并通过 STDIO MCP 初始化与 37 个工具发现检查，该环境没有安装 Windows MCP。
