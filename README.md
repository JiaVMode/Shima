# Shima

岛精相关软件的 Agent 自动化与 MCP 集成仓库。按软件划分模块，统一维护代码与发布记录。

| 模块 | 状态 | 入口 |
|---|---|---|
| KnitPaint | v0.3.0，37 个 MCP 操作 | [安装与使用](knitpaint/README.md) |
| Design | 计划中，尚未实现 | [后续规划](docs/ROADMAP.md) |

## KnitPaint

支持 DAT 花样读取、预览、取色、画线、镜像、区域复制和差异比较，并提供已适配版本的原生工程、编译与检查接口。

- 平台：Windows；Python 3.11 及以上。
- GUI 适配：KnitPaint R-18.A / 18.18.1.0 / 32 位的一个已验证构建。
- 文件工具可独立运行；GUI 工具需要原软件已正常启动且位于同一交互式桌面。
- 3D 冷启动和本次原生启动保护错误仍是已知限制，详见模块说明。

```powershell
git clone https://github.com/JiaVMode/Shima.git
cd Shima\knitpaint
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe .\check_connection.py
```

MCP 客户端启动命令使用 `.venv\Scripts\python.exe`，参数为 `shima_server.py` 的绝对路径。客户端按需启动服务，无需额外开启常驻终端。

运行不依赖 Windows MCP；GUI 控制直接使用 Windows 原生 API，详见 [运行架构](docs/ARCHITECTURE.md)。

## 仓库结构

```text
Shima/
├─ knitpaint/           # KnitPaint MCP、CLI、测试和使用说明
├─ docs/                # 后续模块规划与发布说明
└─ .github/workflows/   # Windows 自动化测试与打包检查
```

后续 Design 将作为独立模块加入，不与 KnitPaint 的安装和版本号绑定。发布标签使用模块前缀，例如 `knitpaint-v0.3.0`。

本项目是独立集成，不附带原厂软件、授权文件或商业花样样本。许可证由仓库所有者另行确定。
