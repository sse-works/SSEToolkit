# SSE Toolkit

Houdiniでの映像制作を助けるツール集です。スクリプト85個とHDA 99個が入っています。
A set of Houdini tools to help with visual production work. (UI and docs are mostly in Japanese.)

- 対応バージョン: Houdini 20.5（動作確認: 20.5.613、Windows）
- それ以外のバージョンは動作を確認していません
- 必要なもの: [SideFX Labs](https://www.sidefx.com/products/sidefx-labs/)

## ツール

### ランチャー（Shift+Tab）

ネットワークエディタで `Shift+Tab` を押すと、マウスの位置に開きます。

| 操作 | 動作 |
|---|---|
| 文字入力 | 名前、説明、頭文字で検索（`ao` → Attribute Origin） |
| ↑ ↓ / Enter | 選ぶ / 実行 |
| ← → / Tab | 分類を切り替え |
| 右クリック | 「よく使う」に追加、または外す。Hotkeysの設定 |
| Esc | 閉じる |

HDAはここには並びません。HoudiniのTabメニューから使います。

#### Hotkeys

ツールを右クリックして「Hotkeysを設定…」を選び、働かせたい領域の欄でキーを押します。再起動は要りません。

- 領域: Houdini全体、ネットワークエディタ、ビューポート、パラメータ、アニメーションエディタ
- マウスがその領域の上にあるときだけ働きます。同じキーを、領域ごとに別のツールへ割り当てられます
- ほかの操作とキーが重なるときは、設定画面に表示します
- 設定済みのキーは、ツール名の右端に表示します
- 右上の「Hotkeys」ボタンで、全体の一覧を確認できます。一覧の「書き出す…」「読み込む…」で、全体を1つのjsonファイルとして別のPCへ移せます
- 同じツールのシェルフにHoudiniのHotkeyが付いていれば、それも一緒に表示し、書き出します。ここで変更すると、シェルフ側のキーは外れて新しいキーに置き換わります

設定は、Houdiniの設定フォルダの `ssetk_hotkeys.json` に保存します。「シェルフ (Houdini)」と表示されるもの以外は、Houdini標準のHotkey画面ではなく、この画面で変えてください。

#### 自分のツールを並べる

自分のパッケージの一番上に `ssetk_tools.py` を置くと、同じメニューに並びます。SSE Toolkitのファイルを変更する必要はありません。

```python
# スクリプト: (分類, アイコン名, 表示名, 説明, "モジュール.関数")
TOOLS = [
    ("Tools", "SOP_null", "My Tool", "ツールの説明", "my_module.main"),
]
```

同じ名前のツールがあるときは、SSE Toolkitのものが残ります。追加したあとは、Houdiniを起動し直してください。

### スクリプト

ランチャーに並ぶツールです。

#### 主なツール

| ツール | 内容 |
|---|---|
| Attribute's Origin | 選択したSOPのアトリビュートを一覧にし、クリックすると、それを作ったノードへ移動 |
| Node Renamer | 選択ノードの名前を、プレビューを見ながら一括変更。右上で日本語と英語を切り替えられる（今はこの画面だけ） |
| Node Swapper | 選択ノード、または同じネットワーク内の同じタイプのノードを、一覧から選んだタイプに差し替え。色も選べる |
| Element Splitter | グループやアトリビュートの値を一覧で確認し、チェックしたものをBlastで分ける。Mergeでまとめることもできる |
| Sticky Note Pad | 見た目を確認しながら、選択ノードのそばにSticky Noteを作る。`$OS` などの変数を、ノードごとの値で埋められる。すでにある付箋も直せる |
| Parms on Sticky | 初期値から変えたパラメータをSticky Noteに書き出す |
| Node Designer | 選択ノード、同じタイプ、またはすべてのノードの、色と形をクリックで変更 |
| $F Converter | $F を、オフセット、ループ、クランプの式に置き換え。連番の最初の番号を自動で調べ、適用前に結果を確認できる |
| Scene Routine | 作業を始めるときのネットワークボックス、ノード、フレーム範囲を、プリセットからまとめて用意する |
| Easy Flipbook | ビューポートのFlipbookをmp4で保存し、メモと変更パラメータを記録（[FFmpeg](https://ffmpeg.org/) が必要） |

- Attribute's Originは、Merge、Switch、Object Merge、サブネットの中からも探せます。ノードの右クリックメニュー「SSE Toolkit」からも使えます
- Node Swapperは、接続、位置、名前、コメント、フラグ、ネットワークボックスを引き継ぎます。パラメータは、オプションをオンにすると、初期値から変えた同じ名前のものだけを引き継ぎます。切れる接続や消えるものがあるときは、実行前に表示します
- Sticky Note Padは、`$OS` や `` `chs("sizex")` `` を書くと、選択ノードごとに1枚ずつ、そのノードの値を入れて作ります。「変数を入れる」から選んで入れることもできます。入るのは作った時点の値で、あとでノード名などを変えても付箋は変わりません。`$` をそのまま書くときは `\$` とします。文字の色を「自動」にすると、背景に合わせて読みやすい白か黒になります。付箋を1枚だけ選ぶと、その付箋を直せます
- Scene Routineは `/obj` に作ります。同じ題名のボックスと同じ名前のノードがあれば、作らずに残します。「今の状態を保存」で、`/obj` で選んだもの（選んでいなければ全部）を自分のプリセットにできます。ノードのパラメータと接続、付箋、ドットは保存しません。フレーム範囲の変更は、Ctrl+Zでは戻りません
- Easy Flipbookの出力先は、最初は `$HIP/../flip/` です。画面の「出力先」で変えられます（すべてのシーンで共通）。メモ、パラメータ、サムネイルは、その中の `_takes` に入ります

#### Tools

| ツール | 内容 |
|---|---|
| Travel Playbar | よく見るフレームを3つ入れておき、ボタンで移動 |
| Unlock all Hardlock | 選択ノードのHardlockを一括解除（子階層を含む） |
| Replace \ with / in Clipboard | クリップボードの \ を / に置き換え |
| Set Focus Rig | 選択したカメラのピントを合わせる目標のNullを作成 |
| Create File from Filecache | 選択したFile Cacheと同じファイルを読むFileノードを作成 |
| Batch Import Obj | フォルダの中の.objと.fbxをまとめて読み込み |
| Batch Import FBX Archive | フォルダの中の.fbxを、FBXアーカイブとしてまとめて読み込み（SideFX Labsが必要） |
| Disable All Load from disk | 今のネットワークの中の、すべてのFile CacheのLoad from DiskをOFF |

#### Network View

| ツール | 内容 |
|---|---|
| G.S.S. in Floating Window | 別ウィンドウでジオメトリスプレッドシートを開く |
| Screenshot to NetworkView | ビューポートの画像をネットワークエディタに貼り付け |
| Create Big Sticky | 大きな付箋を作成（選択したノードの上に作成される） |
| Open Network View (OBJ) | フローティングウインドウでOBJネットワークビューを開く |
| Open Network View (ROP) | フローティングウインドウでROPネットワークビューを開く |
| Select Stream | 選択ノードにつながる、上流と下流のノードをすべて選択 |
| Select Downstream | 下流のノードをすべて選択 |
| Select Upstream | 上流のノードをすべて選択 |
| Paste as Fetches | コピーしたノードをFetchとして貼り付け |
| Paste as Obj. Merges | コピーしたノードをObject Mergeとして貼り付け |
| Ref with Obj Merge | 選択ノードを参照するObject Mergeを作成 |

#### Viewport

| ツール | 内容 |
|---|---|
| Viewportshot | ビューポートのスクリーンショットを取得 |
| Select Cam from Button | ボタンからカメラを選択 |
| Select Cam from List | リストからカメラを選択 |
| Quick Display Options | パーティクル、法線、テクスチャなどの表示の設定。開いたときの値を表示し、枠ごとの「Apply」で反映。テクスチャは256〜4096のボタンでも入力できる |
| Change BG Color | ビューポートの背景の明暗を切り替え |
| Open Render View | 選択したROPノードをRender Viewでレンダリング |

#### Scene

| ツール | 内容 |
|---|---|
| Reload Scene (No Save) | シーン再読み込み（保存なし） |
| Self Backup | 保存済みのシーンを、backup_selfフォルダにコピー |
| Create RS Matte Parm Nulls | Redshiftのマット設定用のNullを作成 |
| Unlock All SSE HDA | シーンの中のすべてのSSEのHDAを、編集できる状態にする |
| Extract from Other HIP | 別のhipからノードを読み込み |
| Node Runner Copy It | 選んだ `/obj` のノードを、中身ごとPythonのコードとして保存する |
| Node Runner Paste It | 保存したノードを、今のシーンに作る。自分で保存したものだけを読み込んでください |
| Node Runner Open Pydump | Node Runnerの保存先のフォルダを開く |

#### Open Folder

| ツール | 内容 |
|---|---|
| Open Current Hip Folder | HIPフォルダを開く |
| Copy Hip Dir to Clipboard | HIPディレクトリをクリップボードにコピー |
| Open Current Cache Folder | 現在のキャッシュフォルダを開く |
| Open Folder from Nodes | 選択ノードからフォルダを開く |
| Open SSE Toolkit Folder | SSE Toolkitのフォルダを開く |
| Open SSE Toolkit json | SSE Toolkitを読み込む設定ファイル（json）を開く |
| Open Pref Folder | Prefフォルダを開く |
| Open env in Pref Folder | Prefフォルダ内のenvを開く |
| Open Home Directory | ホームディレクトリを開く |
| Create Project Folder (HIP) | HIPの1つ上の階層にプロジェクト用フォルダを作成 |
| Create Project Folder (Select) | 選択したフォルダにhoudiniフォルダ一式を作成 |

#### Info

| ツール | 内容 |
|---|---|
| Whats hip? | HIP情報を表示 |
| Who Misses Me? | 選択ノードを参照しているパラメータを表示 |
| View Parms of Selected Node | 選択ノードのパラメータを表示 |
| Calc Caching Time | キャッシュの最初と最後のファイルの更新日時の差を、コメントに書く |
| Calc Render Time | レンダー画像の最初と最後のファイルの更新日時の差を、コメントに書く |
| Parameter Diff | パラメータの違いを見るツールを開く（SideFX Labsが必要） |

#### Manip

| ツール | 内容 |
|---|---|
| Toggle Update | Auto UpdateとManualを切り替え |
| Non-Default Param | パラメータエディタを、初期値から変えたものだけの表示に切り替え |
| Quick Node Connector | 最後に選択したノードの入力へ、それより前に選択したノードを順につなぐ |
| Match Obj Position | 最初に選択したオブジェクトの位置へ、続けて選択したオブジェクトを移動 |
| Labs Reset Viewport | ビューポートの表示をリセット（SideFX Labsが必要） |
| Isolate Selection | /obj の選択オブジェクトだけを表示。もう一度実行すると元に戻る |
| Create Null | 選択したノードの下に OUT_ のNullを作成 |

#### Anim Editor

| ツール | 内容 |
|---|---|
| Scope All on AniEditor | 選択ノードのキーを打ったチャンネルを、すべてアニメーションエディタに表示 |
| Move Keys to $FSTART | 最初のキーが再生範囲の先頭に来るよう、キーをまとめてずらす |

#### Dev

| ツール | 内容 |
|---|---|
| Get Node Type | 選択ノードのノードタイプをコンソールへ表示 |
| Get Node Pos | 選択ノードの位置情報をコンソールへ表示 |
| Get Num of Nodes | 選択ノードの総数をコンソールへ表示 |
| Pick Node Color | カラーピッカーで選択ノードの色を変更 |
| Reset Node Color | ノードの色をリセット |
| Reset Node Shape | ノード形状をリセット |
| HDA to Subnet | HDAをサブネットに置き換え |
| Add Script Block | 選択ノードに、Pythonを書く欄と実行ボタンを追加 |
| Open Python Panel | Pythonパネルを開く |
| Force Cook | 選択ノードを強制的に計算し直す |

#### Install

| ツール | 内容 |
|---|---|
| Install PIP | PIP（Pythonの追加モジュールを入れる道具）が入っているか確認し、なければ入れる |
| Upgrade PIP | PIPを新しくする |
| Install Watchdog | Watchdog（フォルダの変化を見張るモジュール）を入れる |
| Install Pyperclip | pyperclip（クリップボードを操作するモジュール）を入れる |
| Py Module List | 入っているPythonモジュールとバージョンをコンソールに表示 |
| Py Module Checker | Pythonモジュールが入っているか調べる |

補足:

- Node Runnerは、ノードごとに `.py` を1つ、設定フォルダの `pydump` に保存します。保存すると、そこにある前の `.py` は消えます。Paste Itはこのファイルをコードとして実行するので、出所の分からないものは読み込まないでください
- Node Runnerは、元のシーンを変えません。SolverなどのHDAのロックは、読み込んだ先でも元と同じ状態（かかっていればかかったまま、外れていれば外れたまま）になります
- Node Runnerで移らないもの: ロックしたジオメトリのデータ、テイク（選んでいるテイクの値で保存）、ネットワークのドット（接続は残る）。このHoudiniにないHDAは飛ばし、名前を出します
- Open Current Cache Folderは、環境変数 `CACHE` のフォルダを開きます
- Calc Caching TimeとCalc Render Timeは、ファイルの更新日時から計算します。最初の1フレームにかかった時間は含みません
- HDA to Subnetは、入力が5つ以上のHDAには使えません。HDAのPythonモジュールを呼ぶボタンは、サブネットにすると動かなくなります
- Installのツールは、インターネットからダウンロードし、Houdiniの設定フォルダの `python3.11libs` に入れます。Houdini本体は変更しません

### HDA

ネットワークエディタでTabを押すと出るメニューの「Digital Assets」にあります。

| HDA | 内容 |
|---|---|
| SSE Attribute Filter by Threshold | アトリビュートの値としきい値で、残すものを決める |
| SSE Visualize Pscale by Sprite | pscaleの大きさをスプライトで表示する |
| SSE MinMax Getter | アトリビュートの最小値と最大値を調べ、値を0〜1にそろえる |
| SSE Get Xform | ほかのオブジェクトの移動と回転を取り出し、形状に適用する |

ほかに、次のHDAが入っています。

#### SOP

- SSE 3ds Max: Multi-sub from Attribute
- SSE 3ds Max: Multi-sub from Dictionary
- SSE Alembic Stuck & Stick
- SSE Alembic-Exporting Tools: Collector
- SSE Alembic-Exporting Tools: Exporter
- SSE Alembic-Exporting Tools: Keeper
- SSE Alembic-Exporting Tools: Namer
- SSE Anti-duplicate ID
- SSE Artist-friendly Timeshift
- SSE Attribute from flt to flt
- SSE Attribute Multi-Copy
- SSE Attribute Search（今の版では、Verticesの検索と、`/` を含む検索語は使えません。検索語が空のままDeleteにすると、すべて消えます）
- SSE Attribute Zero One Invert
- SSE Blast by Bound
- SSE Cache Version Manager
- SSE Cam Frustum Clipping
- SSE Carrying Case
- SSE Cell Splitter
- SSE Constant Edge Thickness
- SSE Copy to Point along Curve
- SSE Copy to Points: Easy Debris
- SSE Debris Pieces Scaler
- SSE Directional Vector Noise
- SSE Displace by Color
- SSE Displace Grid from Map
- SSE Easy Alpha
- SSE Easy Infection
- SSE Easy Lattice Deform
- SSE Easy Viz: Velocity
- SSE Extract from Particle Fluid
- SSE Fade Color by Distance
- SSE Fade Density by Distance
- SSE Fake Squash Collision
- SSE Fix Scaled Volume
- SSE Flip Cache Spliter
- SSE Flip Fluid Viz
- SSE Fluid Surfacer
- SSE Generate Motion Path
- SSE Group Unshared Edges
- SSE Interplate Points
- SSE Maps Baker: Synthesis
- SSE Merge in the Loop
- SSE Motion Curve Generator
- SSE Motion Vector Color
- SSE Multi Fit Range
- SSE Null Referencing Sets
- SSE Offset Based on Normal
- SSE Particle Fluid Viz
- SSE Particle Trail Post-Process
- SSE Point Distance Filter by Threshold
- SSE Preroll Motion Generator（試作。直線的な動きでだけ確認）
- SSE Preroll Motion Generator: Auto（試作）
- SSE Procedural Offset Animation
- SSE Push out from Geometry
- SSE Quick Cleaner
- SSE Random Color from Map
- SSE Remove Points by Distance
- SSE Renumber ID
- SSE Replace with a Point
- SSE ROP FBX Sequential Output
- SSE Rotate Point Normal
- SSE SAVE Point
- SSE Scale by NDC Centroid 2D-like
- SSE Search And Destroy Primitive
- SSE Search And Destroy Primitive Group
- SSE Sim Controller
- SSE Stuck Pivot
- SSE Switch Connection
- SSE Switch Trio
- SSE Switch with Radio Buttons
- SSE Test Curve: Spring
- SSE Test Geometry Summoner
- SSE Test Volume: Velocity Field Box
- SSE Timeshift: For-Each Packed Primitive
- SSE Track Geometry
- SSE Transform from Selected Centroid
- SSE Transform in km/h
- SSE Transform Volume from Centroid
- SSE UV Flipper
- SSE Visualize Fluid Velocity
- SSE Visualize Motion Path
- SSE Whitewater Viz
- SSE Z Depth Color

#### OBJ

- SSE Node Runner（ランチャーのNode Runnerと同じ処理を、ノードの画面から使う。`/obj` の中のノードも1つずつ保存でき、読み込むファイルを選べる）
- SSE Test Geometry: Orbital Animation

#### DOP

- SSE Easy Scalar Field
- SSE Gas Fluid Fringe Turbulence
- SSE POP Fluid Adhesion
- SSE POP Push Out From Collision

#### ROP

- SSE Execute External File
- SSE Execute Node By Node
- SSE Generate RS Rendering Batch File（Redshiftが必要。LINEへの通知は、LINE Notifyのサービス終了で使えません）
- SSE Merge RS Render Batch File
- SSE Switch Connection: ROP

#### VOP

- SSE Remove Point

## インストール

1. このフォルダを好きな場所に置きます
2. `SSEToolkit.json` を、Houdiniの設定フォルダの `packages` にコピーします
   - Windowsの例: `ドキュメント\houdini20.5\packages\`
   - `packages` フォルダがなければ作ります
3. コピーした `SSEToolkit.json` を開き、`SSETK` の値を1で置いた場所に書き換えます（区切りは `/`）
   - `SSEToolkit.json` と `otls` が直接入っているフォルダを書きます。ZIPを展開すると、`SSEToolkit-main` の中にもう1つ `SSEToolkit-main` ができることがあります。その場合は内側のほうです
   - 例: `"SSETK": "C:/tools/SSEToolkit-main"`
4. Houdiniを起動し直します

やめるときは、コピーした `SSEToolkit.json` を削除します。Hotkeysを使っていた場合は、設定フォルダの `ssetk_hotkeys.json` と `toolbar/ssetk_hotkeys.shelf` も削除します。`ssetk_favorites.json`（よく使う）、`ssetk_node_swapper.json`（Node Swapperの最近使ったもの）、`ssetk_scene_presets.json`（Scene Routineのプリセット）、`ssetk_sticky_note_pad.json`（Sticky Note Padの大きさ、色、場所）、`pydump` フォルダ（Node Runnerで保存したもの）も、あれば削除できます。

### Shift+Tabで開かないとき

Houdiniは `nodegraphhooks.py` を1つしか読みません。ほかのツールも同じファイルを使っていると、
先に見つかったほうだけが動きます。その場合は、使われているほうの `createEventHandler` の先頭に、次を足してください。

```python
from canvaseventtypes import KeyboardEvent
if (isinstance(uievent, KeyboardEvent) and uievent.eventtype == "keyhit"
        and uievent.key == "Shift+Tab"):
    from ssetk import launcher
    launcher.show()
    return None, True
```

## ライセンス

[LICENSE](LICENSE) を読んでください。要点は次のとおりです。

- 商用の仕事でも無料で使えます
- 自分や社内で使うための改変は自由です
- 改変したものの公開と配布はできません

オープンソースライセンスではありません。
この条件は、SSEが作成した部分だけのものです。SideFX Labsに由来する部分には、元のライセンスが適用されます。

## 参考にしたもの

ほかの方が公開した記事やツールを参考にしています。出典は [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) にまとめました。
SSE Toolkitについての問い合わせを、元の作者の方へ送らないでください。

## 免責

無保証です。大事なシーンで使う前に、バックアップを取ってください。
