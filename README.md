# 紧固件工程生产图工具包

默认一图一规格，工作单位为毫米，生产图交付为可编辑的简体中文 DWG。原图只读，在独立目录绘制和校验。只有受控工程图明确共表或用户指定时才把多规格放入同一张表。

## 从参数直接出图

AI 只读图并填写 [参数卡](references/parameters.md)。内置 [统一绘图程序](scripts/unified.py) 负责绘制、转换、原生尺寸重建、回读和 AutoCAD 图框检查。当前覆盖圆头内六角螺丝、圆线开口止环、内六角拉杆螺母、双头牙快拆杆和尺寸齐全的米制六瓣带垫螺钉。其它类型、共表和未覆盖的工序先扩充规则并测试，不能临时拼图。

使用现有 CAD 环境。以下示例中的两个环境变量分别指向已安装的 ODA 转换器和 AutoCAD Core Console 的绝对路径。也可把变量换为相应路径。工作目录需已存在，输出文件必须为新文件。

```powershell
python -I -X utf8 -B scripts/unified.py work/card.json work/part.dwg --oda "$env:ODA_FILE_CONVERTER" --console "$env:ACCORECONSOLE"
```

只交付 DWG。按 SKILL.md 的流程另取副本试改、保存重开，按原图检查校样。跨电脑比对时固定同一版程序和图框，两端分别读图提取，独立生成后再严格比对。绘图程序不访问网络或发布反馈。

## 三合利公司图框

主技能内置 1:1、2:1、3:1、4:1 四种原始空白框和 6:1 小件扩展框。每种保留原框实测范围、公司名称、矢量标志、变更和判定栏、四个空选框、材料与客户资料栏、签核栏、第三角投影符号、毫米单位和未注明公差表。标志从嵌入图像重绘，文字使用简体。旧零件内容、样例日期、预勾选和示例签名均不沿用。

完整图元和各比例范围保存在 [图框数据](references/company_frame.json)，通过现有更新器一起分发。无需访问内部共享盘。用 [图框工具](scripts/company_frame.py) 的 new_frame(2) 创建 2:1 的 ezdxf 文档，在其模型空间内按毫米实长绘图。前四个比例用各自的原框外廓尺寸，不能简单整除 1:1 的外廓。左下角为原点，图框内的标志、文字和线条均为独立对象。

生成可直接打开的空白 DWG 需要已安装的 ODA File Converter。以下示例用进程环境变量 ODA_FILE_CONVERTER 指定的转换器。也可加 --oda 并提供现有转换器绝对路径。第一项数字选 1 至 4，输出必须是新文件。转换后自动回读核对图元数量和文字位置。

```powershell
python -X utf8 -B scripts/company_frame.py 2 work/frame-2-1.dwg
```

6:1 扩展框按一倍框缩制并经 AutoCAD 实测。新图可直接调用 [分站排版](scripts/stage_layout.py)、[表格和尺寸](scripts/sheet_tools.py) 和 [原生尺寸重建](scripts/native_refresh.py)。参见 [绘图与复核步骤](references/production-practice.md)。

升级后手工检查字体、打印比例和公司标志。若当前受控图框有新版，以核实的受控版本为准。

## 目录和选择

仓库根目录为主技能 shl-production-drawings。companions 下是五个独立技能。主技能可单独使用，也可以在需要时读取对应的 SKILL.md。使用分目录便携包时，各技能并列存放。

|任务|技能|检查重点|
|---|---|---|
|客户图转生产图|shl-production-drawings|成型和成品、尺寸、公差、技术要求、AutoCAD 回读|
|维护技能|skill-creator|创建、更新、检查技能格式|
|已有图纸|cad-drawings|查图层、文字、视口、量测和版次差异|
|二维草图|cad-coder|轴、螺母、法兰、孔阵列、引线|
|尺寸复核|cad-dimension-audit|按项号检查实测值、原生偏差和固定文字覆盖|
|三维辅助|cadquery-modeling|参数模型、STEP 回读、装配干涉和网格检查|

## 更新和反馈

每次调用主技能时运行 `python -X utf8 -B scripts/skill_update.py auto`。有新版且无冲突时自动备份并升级，无需再次确认。断网或有冲突时保留当前版本。手动回滚后自动跳过刚撤回的版本，下一版仍自动更新。单独运行 check 只检查。反馈默认留在本机。主动执行 publish 会立即在公开仓库建立一个固定分类的 Issue，无需预览或确认。账号、时间和分类对所有人可见。比对、记录和自动升级不会发帖。查阅 [操作说明](references/maintenance.md) 了解安装布局、异常恢复和本地绘图对比。旧版用户需要先手动升级一次。

## 使用环境

将主技能文件放在独立的 shl-production-drawings 目录，确保根层有 SKILL.md。要单独调用附加技能时，可将各目录放在同级技能目录。已有同名技能时先比对，不覆盖系统自带的 skill-creator 或现场扩展。请勿把整个仓库嵌套两次。工作区保留的样例均为虚构数据。

主技能以 Python 3.12 测试，依赖见 requirements.txt。技能校验使用 PyYAML。二维工具的附加依赖见 requirements-cad.txt，三维工具独立使用自己的 requirements.txt。确认已有环境后再运行，涉及安装、更改系统设置或启动外部程序时先取得相应授权。未捆绑 AutoCAD、转换器、字体、操作系统组件或商业授权。

## 最小验证

在主技能根目录运行，选用全新的工作目录。需要本机已具备 ODA File Converter，变量 ODA_FILE_CONVERTER 指向可信程序。AutoCAD 试改需要 Windows PowerShell 5.1 和已授权的 AutoCAD。下面的脚本只对新生成的虚构试件执行。未配置 CAD 时可先运行 Python 测试。

```powershell
python -X utf8 -B -m unittest discover -s tests
python -X utf8 -B scripts/draw.py tests/autocad.json work/probe.dxf
python -X utf8 -B scripts/simplify.py work/probe.dxf work/cn.dxf
python -X utf8 -B scripts/dwg.py "$env:ODA_FILE_CONVERTER" work/cn.dxf work/model/probe.dwg work/check.json
.\scripts\autocad_check.ps1 -Source work/model/probe.dwg -Candidate work/reopened.dwg -DimensionPattern '^<>$' -ExpectedLength 32 -CellText '示例 / 初稿'
```

- 用 scripts/find_drawings.py 指定获准的原图子目录、文件名关键词及可选的 --since 年份。筛选用文件修改时间，另核对图内版本。不要把输出的候选目录或日志一起上传。
- tests/profiles.json 演示多工序轮廓、内六角、六瓣孔和螺纹。各段按轴向长度及两端直径排列。tests/autocad.json 是专供试改的简化模型。图框、工艺参数及验收值应根据实际原图、已核准内部资料和适用规范独立确认。
- scripts/limits.py 比较两组基本值、下偏差、上偏差。scripts/trace.py 检查追溯字段是否缺失。详见 [工序](references/process.md)、[尺寸排版](references/layout.md)、[公差](references/iso-gps.md)、[质量追溯](references/iatf-quality.md) 和 [AutoCAD 验收](references/autocad.md)。
- scripts/dwg.py 只校验支持的模型空间图元和线性尺寸。转换不证明文字没有碰撞或标注已关联。必须复核保存后重开结果。通用脚本不自动还原任意扫描图、判定材料或替代工程签核。

## 来源及改动

skill-creator 随附 Apache 2.0 原始许可和图标。cad-coder、cad-drawings 和 cadquery-modeling 保留各自的 MIT 许可。cad-drawings 同时保留上游第三方声明。三个 CAD 附件的技能入口移除了本机运行目录并适配交付方式。三维审核脚本分离网格时关闭自动补洞，保留破损状态供检测。三维示例仅保留生成脚本，省略预生成输出。依赖各有许可，使用时按对应条款处理。
