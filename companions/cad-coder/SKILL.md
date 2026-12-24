---
name: cad-coder
description: 用参数生成可编辑的二维 CAD 零件草图，包括轴、法兰、六角螺母、孔阵列和尺寸引线。生产图交付时接入 DWG 转换和 AutoCAD 校验。
---

## 生产图使用范围

本打包版调整了运行环境说明和技能元数据。使用已获准的 Python 环境。安装软件、依赖或修改系统设置前先说明并等待许可。只读查阅源图，在独立工作目录操作副本。涉及生产图时默认一图一规格，简体中文，交付可编辑 DWG。预览、三维模型及检查日志留在工作目录，除非用户另有要求。不得在未授权时上传或发布项目文件。


# CAD-Coder: text-guided DXF generation

按原图或已确认参数绘制。孔型、材料、工序和公差缺资料时保留待核，不能拿模板默认值代替客户要求。DXF 仅作工作副本。把图元、文字和尺寸按功能分层，交给工程图主技能转换为 DWG 并回读。只在需要内部检查时使用渲染工具，不把预览当成交付件。脚本和输出保存在独立目录，始终使用新文件名。

## Code structure (mirror CAD-Coder paper: imports / builder function / main)

```python
import math, ezdxf
import sys; sys.path.insert(0, r"<skill_dir>/scripts")
from sketch_helpers import *   # new_doc + annotation helpers

def build(d=10.0):             # free parameters with defaults
    doc = new_doc()            # R2010, DIM layer, linetypes set up
    msp = doc.modelspace()
    # geometry on layer 0, dimensions via helpers below
    return doc

if __name__ == "__main__":
    build().saveas("part.dxf")
```

## Annotation helpers (`scripts/sketch_helpers.py`)

- `new_doc()` - document with DIM layer and linetypes (CENTER, DASHED).
- `dim_linear(msp, p1, p2, offset, angle=0, text=None)` - linear dimension.
- `dim_diameter(msp, center, radius, angle=30, text=None)` / `dim_radius(...)` - circle dims.
- `dim_angular(msp, center, p1, p2, dist, text=None)` - angle arc + label (manual; do NOT use ezdxf add_angular_dim_2l, its renderer crashes with ZeroDivisionError).
- `tolerance_text(msp, insert, nominal, upper, lower)` - stacked tolerance MTEXT.
- `roughness_symbol(msp, insert, value=3.2, angle=0)` - Ra check-mark symbol.
- `chamfer_note(msp, insert, size=2.0)` - chamfer callout text.
- `leader(msp, target, text_insert, label)` - leader + text.

## Parameterized templates (`scripts/part_templates.py`)

Ready-made builders: `hex_nut(d, pitch)`, `stepped_shaft(segments=[(dia,len),...])`, `flange(d_outer, d_inner, n_bolts, d_bolt, d_pcd)`, `plate_with_holes(w, h, d_hole, edge, nx, ny)`.
Run directly: `python <skill_dir>/scripts/part_templates.py flange out.dxf`, or import and customize parameters from the user description. For other part types, write a new builder in the same style.
