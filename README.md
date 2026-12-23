# 緊固件工程生產圖技能

將客戶圖拆成分工序的可編輯 DWG 審核稿。技能包含製圖步驟、先畫後比對方法、ISO 圖面覆核、汽車品質文件追溯，以及可在本機執行的公差、建模與 DWG 回讀工具。

## 安裝

將本專案根目錄安裝到 Codex 的 skills/shl-production-drawings，確保 SKILL.md 在該層。已有本機擴充時先備份並合併，保留現場的圖框設定與案例庫。重新開啟工作階段。可在對話中這樣使用。

> 使用 $shl-production-drawings，依所附客戶原圖及空白框先畫成型和成品，封存可編輯 DWG 後才打開對應工程圖。把公差衝突列出，修訂稿另存。

通用版不含企業圖框、原圖、內控規格、授權標準全文或登入資料。請在授權環境提供適用圖框、字型與受控文件。繪製前須由人或助理讀圖和建表。內建程式只示範迴轉外形、左端六角與總長及兩端直徑，未自動處理任意掃描件、工藝餘量、局部尺寸和簽核。

## 最小可跑範例

使用 Python 3.12、ezdxf 1.4.5 與另行安裝的 ODA File Converter。Windows PowerShell 先把環境變數 ODA_FILE_CONVERTER 設為本機可信任的轉檔程式完整路徑。在專案根目錄執行下列指令，每次選用新的輸出路徑。

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/draw.py tests/example.json work/demo.dxf
python scripts/dwg.py "$env:ODA_FILE_CONVERTER" work/demo.dxf out/demo.dwg work/record.json
python scripts/limits.py 12 -0.10 +0.10 12 0 +0.15
```

- tests/example.json 是虛構件。每站 segments 由左往右，依序填軸向長度、左直徑、右直徑，單位 mm。socket_af 是左端六角對邊。示意稿須補公差、工序、完整視圖和正式圖框再評審。
- dwg.py 用暫存目錄轉成 AC1032，再回讀比較單位、圖層與實體計數、文字、線段、圓弧、外形、線性尺寸端點與量值、活動配置視口。拒絕既有檔案、鎖定圖層、模型插塊、外部底圖和未支援的尺寸。原圖含其他尺寸類型時擴充校驗器或改用 CAD 原生查核，切勿為通過檢查炸開標註。雜湊存於工作區。此比對未涵蓋每個樣式、填充邊界、字型替代或尺寸關聯。
- limits.py 依序接收兩組基本值、下偏差、上偏差。範例的內控上限超過客限 0.05。輸出 equal、inside、exceeds、disjoint 分別表示相同、包含於客限、部分超限、沒有交集。
- trace.py 讀取 [品質追溯](references/iatf-quality.md) 所列的本機 JSON。缺欄位或未確認的列會列出，空清單只代表形式檢查未發現缺口。公差原則見 [ISO 圖面查核](references/iso-gps.md)，類別清單見 [工序](references/process.md)。

請用正式核准流程決定放行。此技能不作認證、檢驗合格或客戶批准的判定。
