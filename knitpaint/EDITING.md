# 花样编辑 MCP（0.3.0）

新增六个工具，服务合计 37 个操作。以下编辑直接处理 DAT 文件，可在 KnitPaint 关闭时执行。写操作始终要求新的输出文件；它们不会自动替换工程内的图层，也不会操作软件中的画笔。

| MCP 工具 | 用途 |
|---|---|
| `render_pattern_preview` | 输出 PNG 预览，可裁剪、放大和显示格线；返回代码与配色图例 |
| `get_pattern_code` | 读取指定格子的真实代码值（0–255） |
| `draw_pattern_line` | 按代码画直线，包含两端点；支持 1–31 的奇数方形笔宽 |
| `mirror_pattern` | 左右、上下或双向镜像；支持只镜像矩形区域 |
| `copy_pattern_region` | 同一文件内或两个 DAT 之间复制区域，支持重叠复制与显式透明代码 |
| `compare_patterns` | 统计变更格数、范围、代码变化和少量坐标示例 |

**预览配色是诊断配色，并非岛精原生色板或纱线颜色。** 取色返回的 `code` 才是 DAT 中的真实值。PNG 内嵌来源哈希和配色说明。坐标从零开始，`x` 是存储列、`y` 是存储行，与预览左上角一致；不推断物理织针或编织方向。

## CLI 示例

CLI 命令与 MCP 工具对应，使用短横线名称。在本目录运行，输出目录需已存在：

```powershell
.\shima.ps1 render-pattern-preview '.\source.DAT' '.\preview.png'
.\shima.ps1 get-pattern-code '.\source.DAT' 120 100
.\shima.ps1 draw-pattern-line '.\source.DAT' '.\line.DAT' 120 100 150 120 1 --thickness 1
.\shima.ps1 mirror-pattern '.\line.DAT' '.\mirror.DAT' --axis horizontal
.\shima.ps1 copy-pattern-region '.\mirror.DAT' '.\copy.DAT' 10 10 20 20 50 50
.\shima.ps1 compare-patterns '.\source.DAT' '.\copy.DAT'
```

放大局部并加格线：

```powershell
.\shima.ps1 render-pattern-preview '.\copy.DAT' '.\detail.png' --x 10 --y 10 --width 40 --height 40 --scale 12 --show-grid
```

跨文件复制并将代码 0 作为透明格：

```powershell
.\shima.ps1 copy-pattern-region '.\source.DAT' '.\merged.DAT' 10 10 20 20 50 50 --target-pattern '.\base.DAT' --transparent-code 0
```

跨文件复制保留目标基础 DAT 的头部、尺寸和压缩包装。源区域先形成快照，因此同文件区域重叠不会逐行覆盖后续来源数据。透明代码仅在显式指定时生效。

## 行为与限制

- `axis=horizontal` 表示左右交换，`vertical` 表示上下交换，`both` 表示两者同时交换。区域外的格子不变。
- 画线采用确定的整数栅格算法，反向指定端点得到相同格子。方形笔刷越过画布边缘的部分会裁掉；两端点必须在画布内。
- 预览的最长边默认最多 2048 像素，最高可设为 4096；最近邻缩小时可能漏掉小细节。逐格检查请裁剪后放大，或使用取色工具。格线要求至少放大 4 倍，且区域不能触发缩小。
- 比较不同尺寸的 DAT 会返回 `comparable=false`，不进行自动对齐。相同尺寸时，像素差异与 `header_equal` 分别报告。
- 编辑结果保留解码后的完整 1536 字节头部；压缩 DAT 保留外层元数据并更新解压长度。每个新 DAT 都重新解码核对。
- 数值编辑不推断代码的编织语义，也不自动更新工程内关联图层；镜像也不会自动交换方向相关的针法代码。

## 本版验收

30 项测试全部通过，其中包含几何边界、奇数笔宽、镜像往返、区域外保持不变、重叠复制、跨文件透明复制、压缩元数据保留和差异统计。六个新工具均通过真实 STDIO MCP 调用；真实样本已完成文件编辑链和 PNG 预览。

本次原生导入复测未完成：自动启动入口超时，直接启动 KnitPaint 出现 `The Enigma Protector: Internal Protection Error, please contact to author!`。这不影响文件层编辑与预览，但不能将本次结果称为新编辑样本的原生导入或编织验证。0.2.0 的原生 DAT 导入、编译和检查记录保留为历史基线。

已注册服务仍指向当前源码入口。刷新/重载 `shima-knitpaint` 后，工具列表应包含 37 个操作；可用 `check_connection.py` 核对实际加载版本和工具数量。
