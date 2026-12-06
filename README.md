# pid2html — P&ID PDF → インタラクティブ HTML（完全オフライン）

P&ID の PDF を、**1 ファイルで完結する**インタラクティブ HTML に変換するローカルツールです。
PDF・画像・解析結果・コメントを外部へ送信しません。外部 AI API も使いません。

- PDF の座標・文字配置・図形配置を維持したまま SVG 化（スキャン PDF は画像背景のハイブリッド表示）
- ズーム / パン、タグの強調表示、詳細ポップアップ、タグ一覧・検索・ジャンプ
- 付箋コメント（ホバーで内容表示）、配管メモ
- レイヤー（配管種別・信号線など）の表示切替、レジェンド表示
- オフページコネクタによるページ間移動
- OCR / シンボル認識結果の手動修正。修正は元データと分離して保存・書き出し・再読込可能

---

## 必要環境

- Python 3.10 以上（開発・確認は 3.13）
- [PyMuPDF](https://pymupdf.readthedocs.io/) 1.24–2.x

```powershell
python -m pip install -r requirements.txt
```

OCR（任意）を使う場合のみ、別途 [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) をインストールし `PATH` に通してください。
OCR は `--ocr` を指定したときだけ、ローカルの Tesseract で実行されます。

---

## クイックスタート

```powershell
# 同梱の合成デモ PDF を生成して変換（3 ページ）
python generate.py --demo

# デモを再生成し、解析データも出力
python generate.py --demo --rebuild-demo --emit-json

# 実際の PDF を変換（既定の出力: <PDF名>_interactive/index.html）
python generate.py drawing.pdf

# 出力先を指定
python generate.py drawing.pdf -o out\drawing.html
python generate.py drawing.pdf -o out\project --emit-json
```

生成された `index.html` は**そのままブラウザで開けます**。ローカル HTTP サーバーは不要です
（`file://` で動作します）。PDF を再変換せずに配布・閲覧できます。

デモ出力: `sample/demo_output/index.html`

---

## 主なオプション

| オプション | 説明 |
| --- | --- |
| `input` | 入力 PDF。`--demo` 使用時は不要 |
| `-o, --output` | 出力 HTML ファイル、または出力ディレクトリ（`index.html` を作成） |
| `--demo` | 合成デモ PDF（`sample/demo_pid.pdf`）を使用 |
| `--rebuild-demo` | デモ PDF を作り直してから変換 |
| `--title` | ドキュメントタイトルを上書き |
| `--legend FILE` | レジェンド JSON。省略時はカレントの `legend.json`、なければ組み込み定義 |
| `--legend-page 3,4` | 指定ページのテキストからレジェンド接頭辞を抽出（`legend.detected.json` を出力） |
| `--edits FILE` | 修正・コメント JSON を HTML に初期状態として埋め込む |
| `--mode auto\|vector\|hybrid` | 描画モード。既定 `auto`（スキャンページを自動判定） |
| `--dpi 150` | ハイブリッド表示の背景画像解像度 |
| `--ocr` | テキストレイヤーのないページをローカル Tesseract で OCR |
| `--ocr-language eng` | Tesseract の言語コード |
| `--password` | 暗号化 PDF のパスワード |
| `--emit-json` | `index.html` の隣に `data.json` を出力（解析結果の確認用） |
| `--quiet` | 出力パスだけを表示 |

### 描画モード

- **vector**（既定・自動判定）: PDF のベクター図形を SVG パスとして再構築し、文字を SVG テキストとして配置。
  拡大しても劣化せず、タグ・配管のヒット領域を持ちます。
- **hybrid**: ページ全体がスキャン画像、またはテキストもベクターも無い場合に自動で選択。
  ページを PNG 化した背景の上に、解析できたタグ・付箋などを重ねます。
- スキャン PDF からタグを抽出したい場合は `--ocr` を併用してください（Tesseract 必須）。

---

## 出力ファイル

```
out/project/
├── index.html            # 完全自己完結（CSS / JS / JSON / 画像をすべて内包）
├── data.json             # --emit-json 時のみ。解析データ
└── legend.detected.json  # --legend-page 指定時のみ。抽出した接頭辞
```

`index.html` は外部 URL を参照しません。画像は data URI、CSS/JS/JSON はインラインです。
CSP で `connect-src 'none'` を指定し、実行時の外部通信をブラウザ側でも禁止しています。

---

## ビューアの操作

| 操作 | 内容 |
| --- | --- |
| ドラッグ / 中ボタンドラッグ | パン |
| ホイール | カーソル位置を中心にズーム |
| タグをクリック | 強調表示（再クリックで解除） |
| タグをダブルクリック | 詳細ポップアップ（種別・レジェンド・メモ） |
| `E` | 編集モード |
| `N` | 付箋モード |
| `/` | タグ検索へフォーカス |
| `0` | 全体表示 |
| `+` / `-` | ズームイン / アウト |
| `←` / `→` | 前 / 次のページ |
| `Esc` | ポップアップ・モードを閉じる |

サイドバーではタグ一覧（全体 / このページ）、レイヤー表示切替、レジェンド、付箋一覧を操作できます。
オフページコネクタ（`TO SHEET 2` など）やポップアップ内のページリンクからページ間を移動できます。

---

## 手動修正とコメント

### 保存される場所

修正は **元の解析データとは別** に、ブラウザの `localStorage` へ `docId` 単位で保存されます。

```
キー: pid2html:edits:<docId>
```

`docId` は PDF ファイル内容の SHA-1 先頭 16 文字です。同じ PDF なら同じキーになります。

### 書き出し・読み込み

「データ」メニューから、

- **修正・コメントを書き出す** → `pid-edits-<docId>.json`
- **修正データを読み込む** → 書き出した JSON を復元（別 docId の場合は確認あり）
- **ローカル修正をリセット** → 組み込み状態（`--edits` で埋め込んだ初期状態）へ戻す

を行えます。書き出した JSON は `--edits` で HTML に埋め込めるため、配布用 HTML に修正済み状態を含められます。

```powershell
python generate.py drawing.pdf -o out\rev1 --edits pid-edits-xxxxxxxxxxxxxxxx.json
```

### 修正 JSON のスキーマ

```jsonc
{
  "version": 1,
  "docId": "de4dda24ca3c65fb",          // 任意。別 PDF への誤適用を警告
  "tags": {
    // 既存タグ ID → 上書きする項目（tag, description, memo, typeId, color ...）
    "update": {
      "tg-1-c248538f8e07": {
        "description": "高圧セパレータ",
        "memo": "次回定修で液面計を確認"
      }
    },
    // 既存タグ ID の削除
    "delete": ["tg-1-4bacbefd7e3b"],
    // 手動追加タグ
    "add": [
      {
        "id": "tg-demo-manual-1",
        "page": 1,
        "tag": "ZR-9001",
        "kind": "equipment",           // equipment | pipe
        "typeId": "unclassified",
        "typeLabel": "位置記録計",
        "typeGroup": "計装",
        "groupId": "g-7fcf9367",
        "color": "#7c3aed",
        "description": "手動追加",
        "memo": "",
        "bbox": [640, 225, 700, 237],  // PDF 座標 [x0,y0,x1,y1]
        "x": 640,
        "y": 235,
        "size": 9,
        "angle": 0,
        "textColor": "#111111"
      }
    ]
  },
  // 図面上の付箋
  "notes": [
    {
      "id": "nt-demo-1",
      "page": 1,
      "x": 610,
      "y": 255,
      "text": "次回定修で PSV-2001 を点検する",
      "color": "#f59e0b"
    }
  ],
  // 配管 ID → メモ
  "pipes": {
    "memo": {
      "pp-1-2": "保温材を確認"
    }
  },
  // レイヤー表示状態（任意）
  "preferences": {
    "hiddenPipeLayers": [],
    "hiddenTagGroups": [],
    "scope": "all"                     // all | page
  }
}
```

同梱の `sample/example_edits.json` が実例です。

```powershell
python generate.py sample\demo_pid.pdf -o sample\demo_with_edits --edits sample\example_edits.json
```

> 注: 修正 JSON の `id` は解析時に生成されるタグ ID（`data.json` の `pages[].tags[].id`）を参照します。
> PDF を再変換しても、同じ PDF・同じ解析設定なら ID は安定します。解析ロジックを変えた場合は ID が変わり得ます。

---

## レジェンド JSON

組み込みの定義（`pid2html/default_legend.json`）に、プロジェクト固有の定義をマージできます。
ユーザー定義は接頭辞（`prefix`）単位で組み込み定義を上書きします。

```jsonc
{
  "version": 1,
  "equipment": [
    {
      "prefix": "P",
      "type": "PUMP",
      "label": "ポンプ",
      "group": "機器",
      "typeId": "pump",
      "groupId": "equipment",
      "color": "#2563eb",
      "description": "遠心 / 容積式ポンプ"
    }
  ],
  "lines": [
    {
      "id": "process",
      "label": "プロセス配管",
      "color": "#111111",
      "colorTolerance": 30,
      "dash": "solid",          // solid | dashed | any
      "minWidth": 1.6,
      "maxWidth": 8,
      "description": "主要プロセスライン"
    }
  ]
}
```

- タグの接頭辞は**完全一致**で分類します（`P` が `PSV` を誤って飲み込まないように）。
- `DWG` / `DEMO` / `PID` / `ISO` などの図面管理番号系接頭辞はタグ検出から除外されます。
- `--legend-page` は PDF のテキスト行から `PREFIX  DESCRIPTION` 形式の行を推定します。
  結果は `legend.detected.json` に出力され、内容を確認・編集して `--legend` で再利用できます。
  画像だけのレジェンドは `--ocr` が必要です（推定結果は必ず目視確認してください）。

---

## オフライン・プライバシー

- 変換処理はすべてローカル。PyMuPDF 以外の外部サービスへ接続しません。
- 生成 HTML は外部 CSS / JS / フォント / 画像を読み込みません（すべてインラインまたは data URI）。
- `<meta http-equiv="Content-Security-Policy" ... connect-src 'none'; ...>` により、
  閲覧時の fetch / XHR / WebSocket 等の通信をブラウザがブロックします。
- 外部 AI API、クラウド OCR、テレメトリ、学習目的のデータ送信はありません。
- コメント・修正はブラウザ内にのみ保存され、自動送信されません。

---

## テスト

```powershell
python -m unittest discover -s tests -v
```

スモークテストでは、デモ PDF の生成 → 抽出 → タグ / 配管 / ページ参照の解析 →
自己完結 HTML の生成（外部 URL なし・CSP あり・JSON 埋め込み）までを検証します。

---

## ファイル構成

```
generate.py                 # CLI エントリポイント
pid2html/
├── cli.py                  # 引数処理・出力
├── pdf_extract.py          # PyMuPDF によるローカル抽出（テキスト / 図形 / 画像 / リンク）
├── analyze.py              # タグ・配管・レイヤー・ページ参照の解析
├── legend.py               # レジェンド定義の読込・分類・ページからの推定
├── render.py               # SVG ページ生成
├── build.py                # 自己完結 HTML の組み立て
├── demo.py                 # 合成デモ PDF の生成
├── default_legend.json     # 組み込みレジェンド
└── assets/                 # viewer.html / viewer.css / js（01_core〜04_edit）
tests/test_smoke.py         # オフライン・スモークテスト
sample/
├── demo_pid.pdf            # 合成デモ PDF（生成物）
├── example_edits.json      # 修正 JSON の実例
└── demo_output/            # デモ変換結果
```

---

## 既知の制限

- 図形の意味（バルブ種別など）の完全な自動認識は行いません。ベクター形状とレジェンドの線種・色・太さによる分類が中心です。
- スキャン PDF は画像背景表示になります。タグ抽出には `--ocr` と Tesseract が必要で、精度は元画像に依存します。
- 回転ページは表示座標に正規化しますが、極端な回転・トリミングを含む PDF では見た目を確認してください。
- タグ ID は解析結果に依存するため、解析ロジック変更後に旧修正 JSON を適用すると一部の ID が一致しない場合があります。
- デモは合成データです。実プロジェクト図面は使用していません。

---

## ライセンス / 注意

このリポジトリのデモ PDF・タグ・コメントはすべて合成データです。
実際の図面を扱う際は、組織の情報管理ルールに従ってください。
