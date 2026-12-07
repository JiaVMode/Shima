# KnitPaint MCP

Windows 下的 KnitPaint 文件编辑与原生操作 MCP/CLI，当前版本 **0.3.0**，提供 **37 个工具**。
这是 Shima 仓库的 KnitPaint 模块；Design 后续独立接入。

## 功能

- DAT 尺寸、代码统计、预览和单格取色。
- 矩形编辑、画线、整图/区域镜像、重叠及跨文件复制、修改差异比较。
- 原生群组载入、页面切换、工程另存与保存。
- 原生自动控制编译、编织检查、助手结果读取和显式对话框响应。
- 已打开的 3D 查看器控制与截图；冷启动仍有已知限制。

文件工具不要求 KnitPaint 运行。GUI 工具适配 **R-18.A / 18.18.1.0 / 32 位的一个指定构建**，需要同一交互式桌面及可用的原软件。

## 安装

需要 Windows 和 Python 3.11+。从仓库根目录进入本模块：

```powershell
cd knitpaint
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe .\check_connection.py
```

也可以在自己的 Python 环境中安装发布页的 wheel：

```powershell
python -m pip install .\shima_knitpaint_mcp-0.3.0-py3-none-any.whl
shima-cli --version
```

源码安装后的 `.\shima.ps1` 优先使用 `SHIMA_PYTHON`，其次使用模块下的 `.venv`，然后查找 PATH 中的 Python。MCP 也可使用安装后的 `shima-mcp` 控制台入口。

## MCP 接入

客户端以 STDIO 启动 `shima_server.py`。参考 [Codex TOML](codex-mcp.example.toml) 或 [通用 JSON](mcp-config.example.json)，将示例路径改成自己的绝对路径。完整步骤见 [INTEGRATION.md](INTEGRATION.md)。

```json
{
  "mcpServers": {
    "shima-knitpaint": {
      "command": "C:\\path\\to\\Shima\\knitpaint\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\Shima\\knitpaint\\shima_server.py"],
      "env": {"PYTHONUTF8": "1"}
    }
  }
}
```

GUI 工具需要在应用所在的交互式桌面执行。`check_connection.py` 的 `ok` 说明 MCP 握手成功，`desktop_accessible` 单独说明桌面是否可访问。锁屏、断开的远程桌面及系统服务未验证。

## 文件编辑示例

源 DAT 由使用者自行提供，输出目录需要已存在：

```powershell
.\shima.ps1 read-pattern '.\work\source.DAT'
.\shima.ps1 render-pattern-preview '.\work\source.DAT' '.\work\preview.png'
.\shima.ps1 get-pattern-code '.\work\source.DAT' 10 10
.\shima.ps1 draw-pattern-line '.\work\source.DAT' '.\work\line.DAT' 10 10 30 30 1
.\shima.ps1 mirror-pattern '.\work\line.DAT' '.\work\mirror.DAT' --axis horizontal
.\shima.ps1 copy-pattern-region '.\work\mirror.DAT' '.\work\copy.DAT' 0 0 10 10 20 20
.\shima.ps1 compare-patterns '.\work\source.DAT' '.\work\copy.DAT'
```

编辑写入新文件，保留基础 DAT 的头部与压缩元数据，不会自动替换原生工程图层。
预览采用诊断配色，不是原生色板或纱线颜色。坐标是从零开始的存储行列，不推断物理编织方向。
完整参数及行为见 [EDITING.md](EDITING.md)，命令帮助可用 `.\shima.ps1 <命令> --help`。

## 原生工作流

建议先手动启动原软件并确认可用，然后调用 `capabilities`、`get_status` 和 `list_documents`。
使用 `clone_project` 创建工作副本，再执行 `open_project`、`save_project_as`、`compile_project` 和 `run_knit_check`。

编译遇到原生提示时返回 `needs_input`；查看文本和截图后，用 `respond_dialog` 明确选择按钮。
`output_written` 仅表示生成程序，原生编织检查是独立步骤。
返回 `running` 时继续查询状态。部分自绘控件依赖当前布局及显示器 DPI；其他软件构建未适配。

## 验证与限制

- 开发环境 30 项测试通过，六个新增文件工具均通过真实 STDIO MCP 调用。
- 公开包默认使用合成 DAT，运行 30 项测试时有 1 项真实文件测试因未提供样本而跳过。
- 原生工程、编译和检查曾在 v0.2.0 的工作副本中验证，本版本未重新完整验收。
- v0.3.0 新样本原生导入复测被本机 `The Enigma Protector` 启动保护错误阻断。
- 3D 冷启动不稳定；不声称完成整件成衣仿真或实机试织。
- 镜像不会自动交换方向相关的针法代码，数值文件编辑不等同于编织正确性。

简明记录见 [validation/release-summary.json](validation/release-summary.json)。本仓库不分发真实工程、商业样本、原软件或授权文件。

## 测试与打包

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s . -p 'test_shima_*.py' -v
.\.venv\Scripts\python.exe -m pip install build twine
.\.venv\Scripts\python.exe -m build
.\.venv\Scripts\python.exe -m twine check dist/*
```

使用自己的压缩 DAT 测试时，将 `SHIMA_TEST_SAMPLE_DIR` 指向仅含适配文件的目录。测试不执行 GUI 修改。
便携源码 ZIP 使用 `python build_release.py --final` 构建；详见仓库 [发布说明](../docs/RELEASING.md)。
