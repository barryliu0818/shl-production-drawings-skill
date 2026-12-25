# 识图参数

每个规格一份 UTF-8 JSON 对象。逐项读图，不从比例量取，不借用相似件。不接受坐标、脚本、绘图比例或自由备注。尺寸以毫米、角度以度计。无单项偏差写数字，有偏差写 [基本值,带符号下偏差,带符号上偏差]。范围写 [最小值,最大值]。一般公差另列，括号尺寸只填参考字段。划销旧值、章、客户签名均不录入。发现不明或缺失填 null 交复核，不用零代替。全部键如下。

- 公共字段 family 为 button（内六角圆头螺丝）、ring（圆线开口止环）、nut（内六角拉杆螺母）、stud（双头快拆杆）或 washer（米制六瓣带垫螺钉）。drawing 为原图图号，material 为材料代号（等同字样由程序处理），仅填半角字母、数字、点号、加减号及下划线，区分大小写。finish 只填 ZN（镀锌）、EN（化学镍）或未明确表处填 null。tensile 为抗拉强度范围，只有下限时写 [下限,null]，未列填 null。仅 tensile 和 finish 接受缺省值，其余必填项为 null 时程序停止。
- button 与 nut 均填 d 螺纹公称直径、pitch 螺距、fit 螺纹公差带、length 头下长度或螺母总长、outer 头径或螺母外径、flats 内六角对边、depth 内六角孔深。
- button 另填 head 头高、shank 光杆直径、thread 牙长、radius 最大圆角、chamfer 未注倒角值、grade 性能等级数字、hrc 硬度范围、mark 技术要求中随等级列出的代号、critical 螺纹有无星号重点标记（布尔）、clean 有无表面不得有碰伤毛刺要求（布尔）、general 一般公差逐行 [分段上界,线性正偏差,角度分值] 的数组，度换算为分。rev 版本号，part 标题栏规格代号。
- ring 另填 inner 内径、wire 线径、gap 开口夹角、general 一般线性正偏差、part 图名栏下方的零件代号、rev 末次修订序号字符串。
- nut 另填 corners 参考对角、mouth 右口直径、radius 两端外圆角上限、angle 两端口角上限、perp 对基准 A 垂直度、rz 粗糙度、coat 镀层厚度（微米）、hand 手紧 C-B 的 [下偏差,上偏差]、equivalent 材料是否相当、no_copper 是否禁用铜底、deburr 六角端面无毛刺、small_r 右端尽量小圆角（后四项为布尔）。standard 只填公差表标准代号和编号，去空格，不加等级。

- washer 与 button 的螺纹、长度、外径、深度字段相同，长度含垫片。另填 head 头高、shank 光杆直径、thread 牙长、drive 驱动代号、major 六瓣外径、valley 谷径、tip 瓣顶半径、flange 垫片外径、thick 垫厚。无 flats。仅适用已给齐尺寸的普通米制外牙，不适用自攻牙。
- stud 为两端同公称螺纹的快拆杆。除公共字段再填 d、pitch、fit、length 总长、shank 杆径、left 图面左牙长、right 图面右牙长、rev 标题栏版本、hrb 硬度范围、pull 最低拉力（kgf，不作为 tensile）、salt 中性盐雾浓度百分数、hours 最低小时数、deburr 边角光滑无毛刺布尔值、key 星号管控字段名数组（length、shank、left、right 中实际有星号的项）。blank_pd、blank_od、final_pd、final_od 依次为毛坯有效径、毛坯外径、镀后成品有效径、镀后成品外径的范围数组。material 取括号前主牌号，alt 填括号内牌号去空格。表面处理有订单选项时 finish 写 ORDER，options 按原文顺序填 PLATE（电镀）、BLACK（黑磷）、GREY（灰磷）中的适用代号数组。general 按 button 三列格式录入，分段起点另填 first。
- 允许单项偏差的字段为 left、right、inner、wire、length、outer、depth、flats、head、shank、thread、mouth、coat、major、valley、flange、thick。其它单值字段只填数值。数值最多四位小数，图号和代号最多十八字符。

## 从原图到待核稿

1. 逐页核对标题、明细、修订、划销尺寸和技术条件。一般公差与单项偏差分别提取。简体图名由几何类别决定。图号和材料代号保留原文。遇到原图另有槽、锥面、特殊螺纹、独立工序或其它卡片无法记录的条件，单独列明并暂停出图。严禁删掉特征套用近似类型。
2. 在独立目录保存参数卡。工具编排有固定入口，不使用原图文件名识别产品。重复键、无效范围、未知字段、冲突尺寸、超出版式、无法核实的项目必须回查。先核对未注公差与公司框公差表的适用范围，发生冲突时按批准的判定依据处理。
3. 用 README 的命令运行。程序依次选比例和公司框，生成端视与主视、适用的半剖和局部图，填写标题及技术要求，转换后核验尺寸定义点、偏差、字体与图框。图纸打印由 AutoCAD 完成。禁止覆盖既有输出。
4. 必须人工复核图面。核对视图方向、轮廓端点、圆角引线、对边和对角、螺距与牙长、标注实测值、偏差符号及文本净距。放大图选整数比例，原生尺寸系数取主图比例除以局部比例。参考对角单独引出，不能作为验收尺寸。示意牙形和头型、配合示意、圆角上限轮廓都不能用于定模。保留未知工序和未确认表处为待核，签核栏留空。
5. 两端独立识图时，各自保存原始卡与首稿。检查文件版次、程序版本、参数差异、原始 CAD 实体、字体和打印像素。发现遗漏先改字段约定，布局问题改程序并在不同规格回归，禁止复制对端答案。全部通过也只证明本组一致，不表示工艺已批准。

## 合成参数示例

```json
{
  "family": "ring", "drawing": "DEMO", "material": "TEST", "finish": null,
  "tensile": null, "inner": [18, 0, 0.3], "wire": [1.6, -0.04, 0.04],
  "gap": 42, "general": 0.12, "part": "MODEL", "rev": "X"
}
```

更多非生产样例见 tests/test_unified.py。只在本机保存实际参数、工艺资料、图纸和核验记录。
