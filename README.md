# Volleyball Court Overlay Tool (Windows / macOS)

他の分析アプリを動かしながら、画面最前面にコート区画線を固定表示する個人用ツールです。

- 9分割
- 6分割
- スロット（1m x 9本）
- スロット時は各縦境界の中央から、上方向の垂直ガイド線（破線）を表示

※ 四隅は「コート全体（18m x 9m）」を指定します。  
`9分割` は両コート分で **18区画（3 x 6）**、`6分割` は **12区画（3 x 4）** を描画します。

## 初心者向け: いちばん簡単な開き方

### macOS

1. Finderで受け取った `CourtGridOverlay.app` をダブルクリック
2. `Court Grid Overlay Controller` が表示されたらOK

補足:

- 配布用の完成版は `dist/CourtGridOverlay.app`（ビルド後）です。

### Windows

1. 受け取った `CourtGridOverlay-win.zip` を解凍
2. 中の `CourtGridOverlay.exe` をダブルクリック
3. `Court Grid Overlay Controller` が表示されたらOK

## セットアップ

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 起動

```bash
python overlay_court_app.py
```

## 配布用ビルド（教育用にアプリだけ渡す）

### macOSで .app を作る

```bash
cd "/Users/itominami/Documents/New project"
./scripts/build_mac_app.sh
./scripts/package_mac_zip.sh
```

- 完成物: `dist/CourtGridOverlay.app`
- 配布用ZIP: `dist/CourtGridOverlay-mac.zip`

### Windowsで .exe を作る（Windows PC上で実行）

```bat
cd "C:\\path\\to\\New project"
scripts\\build_windows_exe.bat
scripts\\package_windows_zip.bat
```

- 完成物: `dist\\CourtGridOverlay.exe`
- 配布用ZIP: `dist\\CourtGridOverlay-win.zip`

### Windows PCが手元になくても作る（GitHub Actions）

1. このリポジトリをGitHubへpush
2. GitHubの `Actions` で `Build Windows Portable App` を実行
3. 完了後に `CourtGridOverlay-win` アーティファクトをダウンロード
4. `CourtGridOverlay-win.zip` を後輩へ配布（後輩は解凍して `CourtGridOverlay.exe` を実行）

## 使い方

1. `オーバーレイ開始` を押す
2. 全画面オーバーレイ上で、コート全体の四隅を **4点クリック（順番は自由）**
3. 4点確定後、線を固定表示したまま背後アプリを操作可能（クリック透過）
4. 終了時は `止める`
5. `透過度(%)` を1つ設定すると、全モードに一括反映
6. 再設定時は `再設定` を押すと編集モード、調整後に `設定を反映` を押して確定

## フルスクリーン分析ソフトで使うコツ

- 分析ソフトを表示している画面上にマウスを置いた状態で `オーバーレイ開始/再設定` を押すと、その画面に全画面オーバーレイを表示します。
- 再設定は `再設定` で編集モードに入り、4点ドラッグ調整後に `設定を反映` で確定します。
- Windowsでは、分析ソフトが「排他的フルスクリーン」だと重ね表示できない場合があります。`最大化` または `ボーダーレス全画面` を使ってください。
- Data Volleyを管理者権限で起動している場合は、`CourtGridOverlay.exe` も管理者権限で起動してください。
- macOS の「緑ボタンの完全フルスクリーン」へ重ねる場合は、`pip install -r requirements.txt` で `pyobjc` を入れてから再起動してください。

## すぐ安定で使う（mac推奨）

- コントローラーの `安定モード（mac推奨）` をONにする（初期ON）
- 分析ソフトは「完全フルスクリーン」ではなく、通常ウィンドウを最大化して使う
- この状態で `オーバーレイ開始/再設定` を押す

## 操作ボタン

- `止める`: オーバーレイ表示を終了
- `操作優先: ON/OFF`: OFFで再設定、ONで下の分析ソフトを操作（グリッド固定）

ショートカット:

- `Ctrl+N`: 開始/再設定
- `Ctrl+T`: 操作優先ON/OFF
- `Esc`: 停止
