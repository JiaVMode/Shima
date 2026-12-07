# MCP 接入

服务名建议为 `shima-knitpaint`。当前 v0.3.0 暴露 37 个工具。

## 源码运行

按 README 创建 `.venv` 并安装本模块。客户端以 STDIO 启动：

- command：`C:\path\to\Shima\knitpaint\.venv\Scripts\python.exe`
- args：`["C:\\path\\to\\Shima\\knitpaint\\shima_server.py"]`
- env：`PYTHONUTF8=1`

将这些路径替换成实际的绝对路径。客户端会按需启动服务，无需另开常驻服务终端。

Codex 参考 `codex-mcp.example.toml`，其他支持 `mcpServers` 的客户端参考 JSON 示例。
更新代码后需要重载 MCP 服务，以更新运行中的进程和工具列表。

## 检查

```powershell
.\.venv\Scripts\python.exe .\check_connection.py
```

读取 Codex 实际注册配置进行检查：

```powershell
$shimaConfigPath = Join-Path $env:USERPROFILE '.codex\config.toml'
.\.venv\Scripts\python.exe .\check_connection.py --config $shimaConfigPath
```

`ok=true` 表示握手及必要工具发现成功。GUI 操作还需要 `desktop_accessible=true` 且原生主界面已可用。
检查不会启动、聚焦或修改原软件。它不能代替原生工作流验收。

安装 wheel 后可直接将 `shima-mcp` 配置为命令；若不在 PATH，可使用安装环境下该可执行入口的绝对路径。

## 可直接交给 Agent 的任务

- 查看 DAT 的尺寸和代码分布，输出局部网格预览。
- 读取一个格子的代码，并在新文件中画线或镜像区域。
- 复制花样区域并比较输出与原件的修改范围。
- 查看原生工程页面，在工作副本上编译和运行检查。

文件工具不依赖桌面。GUI 工具需要原软件所在的 Windows 交互式桌面及已适配版本。
已知原生启动保护错误与 3D 限制见 README。
